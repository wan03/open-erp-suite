"""Build the e-CF values of a move (spec R22-R38, R104-R114, R131-R145,
Appendix A.3, A.5, A.8).

The result is a nested dict that `xmltools.build_document` turns into XML in the
order of the type's XSD; elements that the type's XSD does not have are dropped
there (R23). This module also runs the checks that must refuse posting.
"""

from collections import defaultdict
from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero, float_repr, float_round

from ..const import (
    CREDIT_NOTE_ITBIS_DAYS,
    DGII_CURRENCY_CODES,
    ITBIS_RATES,
    MAX_LINES,
    MODIFIED_NCF_RE,
    NOTE_TYPES,
    PURCHASE_TYPES,
    RFCE_THRESHOLD,
    SUPPORTED_ADDITIONAL_TAX_CODES,
)
from . import xmltools as xt

FORCED_INDICATOR = {"43": "4", "44": "4", "47": "4", "46": "3"}
NO_ADDITIONAL_TAX_TYPES = ("41", "43", "46", "47")
# R107, R114, R118.2: types whose XSD has no DescuentosORecargos and no line
# discount or surcharge; notes on them follow the same rule.
NO_ADJUSTMENT_TYPES = ("43", "47")
NO_LINE_SURCHARGE_TYPES = ("43", "47")
NO_LINE_DISCOUNT_TYPES = ("43", "47")
MAX_ADJUSTMENT_ENTRIES = 20  # R108, Appendix A.6
# R132.3: DGII's own word for an advance (our design).
DEDUCTION_DESCRIPTION = "Anticipo"
WITHHOLDING_KINDS = ("itbis", "isr")
# R38, R145: the item element that carries each withholding kind.
WITHHOLDING_ELEMENTS = {"itbis": "MontoITBISRetenido", "isr": "MontoISRRetenido"}
# R113: billing indicators in words, as printed.
INDICATOR_WORDS = {
    "1": "ITBIS 18 %",
    "2": "ITBIS 16 %",
    "3": "ITBIS 0 %",
    "4": "Exento",
}
# B-series prefixes (pre-electronic NCF) -> matching e-CF type (R99).
B_SERIES_TYPES = {
    "01": "31",
    "02": "32",
    "03": "33",
    "04": "34",
    "11": "41",
    "13": "43",
    "14": "44",
    "15": "45",
    "16": "46",
    "17": "47",
}


def referenced_type(ncf):
    """R115: e-CF type of a referenced document number: an e-NCF's characters
    2-3; a series-B NCF's characters 2-3 and a legacy 19-character NCF's
    characters 10-11, mapped to the matching e-CF type."""
    if not ncf:
        return None
    if ncf.startswith("E") and len(ncf) == 13:
        return ncf[1:3]
    if ncf.startswith("B") and len(ncf) == 11:
        return B_SERIES_TYPES.get(ncf[1:3])
    if ncf[:1] in ("A", "P") and len(ncf) == 19:
        return B_SERIES_TYPES.get(ncf[9:11])
    return None


class EcfBuilder:
    """Collect the values of one e-CF for `move`."""

    def __init__(self, move, type_code, encf, expiry_date=None, reference=None):
        self.move = move
        self.env = move.env
        self.company = move.company_id
        self.type = type_code
        self.encf = encf
        self.expiry_date = expiry_date
        self.reference = reference or {}
        self.errors = []
        # Messages for the invoice's chatter once the e-CF is issued (issue #159).
        self.notes = []
        self.company_currency = self.company.currency_id
        self.currency = move.currency_id
        self.foreign = self.currency != self.company_currency
        self.rate = (move.invoice_currency_rate or 1.0) if self.foreign else 1.0
        self.items = []
        self.line_info = []
        self.adjustments = []  # R108: the DescuentoORecargo entries
        # R131.2: the values of each down-payment deduction other than 0.00.
        self.deductions = []
        # R139, R142: how the deductions are written ("discount" or "advance").
        self.deduction_mode = move._l10n_do_ecf_deduction_mode()
        self.advance = 0.0  # R140.4: MontoAvancePago
        self.rounding = 0.0
        self.rounding_currency = 0.0

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------

    def build(self):
        self._check_currency()
        self._build_items()
        totals = self._build_totals()
        values = {
            "Encabezado": {
                "Version": "1.0",
                "IdDoc": self._id_doc(totals),
                "Emisor": self._issuer(),
                "Comprador": self._buyer(totals),
                "Totales": totals,
                "OtraMoneda": self._other_currency(totals),
            },
            "DetallesItems": {"Item": self.items},
            "DescuentosORecargos": self._adjustment_values(),
            "InformacionReferencia": self._reference(),
            "FechaHoraFirma": "01-01-2000 00:00:00",
        }
        self._check_tolerances(totals)
        if self.errors:
            raise UserError(
                self.env._(
                    "The e-CF cannot be issued:\n%s",
                    "\n".join(f"- {e}" for e in self.errors),
                )
            )
        return values

    # ------------------------------------------------------------------
    # Amount helpers
    # ------------------------------------------------------------------

    def to_dop(self, amount_currency):
        if not self.foreign:
            return amount_currency
        return amount_currency / self.rate if self.rate else 0.0

    def round(self, amount):
        return float_round(amount, precision_digits=2)

    def _check_currency(self):
        """R34: DGII's currency list and the three-integer-digit exchange rate."""
        if not self.foreign:
            return
        if self.currency.name not in DGII_CURRENCY_CODES:
            self.errors.append(
                self.env._(
                    "The currency %s is not in DGII's currency list.",
                    self.currency.name,
                )
            )
        if self.rate and 1.0 / self.rate >= 1000:
            self.errors.append(
                self.env._(
                    "The exchange rate must be below 1,000 DOP per unit of currency."
                )
            )

    # ------------------------------------------------------------------
    # Lines (R29, R30, R33, R37, R38)
    # ------------------------------------------------------------------

    def _product_lines(self):
        return self.move.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )

    def _collect_cash_rounding(self):
        """Cash rounding (issue #11 §5; our design, see the PR's open question).

        Odoo books it as a line with display_type 'rounding'. With the
        'biggest_tax' strategy that line belongs to the biggest tax, and Odoo's
        tax details (used for TotalITBISn) already include it. With
        'add_invoice_line' it is a line of its own; DGII's format has no element
        for it and forbids negative items, so it is not an Item: its amount is
        added to MontoTotal (and MontoTotalOtraMoneda), so that MontoTotal is what
        Odoo books and the buyer pays. DGII's header tolerance (one peso per item,
        R32) absorbs it in DGII's recomputation."""
        sign = self.move.direction_sign
        for line in self.move.line_ids.filtered(
            lambda line: line.display_type == "rounding"
            and not line.tax_repartition_line_id
        ):
            self.rounding += line.balance * sign
            self.rounding_currency += line.amount_currency * sign
        self.rounding = self.round(self.rounding)
        self.rounding_currency = self.round(self.rounding_currency)

    def _tax_details_by_line(self):
        base_lines, _tax_lines = self.move._get_rounded_base_and_tax_lines()
        details = {}
        for base_line in base_lines:
            record = base_line.get("record")
            if record is not None and record._name == "account.move.line":
                details[record] = base_line["tax_details"]["taxes_data"]
        return details

    def _classify_taxes(self, line):
        taxes = line.tax_ids.flatten_taxes_hierarchy()
        withholding = taxes.filtered("l10n_do_ecf_withholding_kind")
        additional = (taxes - withholding).filtered("l10n_do_ecf_additional_tax_code")
        itbis = (taxes - withholding - additional).filtered(
            "l10n_do_ecf_billing_indicator"
        )
        unknown = taxes - withholding - additional - itbis
        for tax in unknown:
            self.errors.append(
                self.env._(
                    "Line %(line)s: the tax %(tax)s has no e-CF classification "
                    "(billing indicator, additional-tax code or withholding).",
                    line=line.name or "",
                    tax=tax.name,
                )
            )
        return itbis, additional, withholding

    def _indicator(self, line, itbis):
        if len(itbis) > 1:
            self.errors.append(
                self.env._("Line %s carries two ITBIS taxes.", xt.first_line(line.name))
            )
        indicator = itbis[:1].l10n_do_ecf_billing_indicator or "4"
        forced = FORCED_INDICATOR.get(self.type)
        base = self._purchase_base()
        if not forced and base in FORCED_INDICATOR:
            # R118.2: a note on a 43 or 47 carries only exempt lines.
            forced = FORCED_INDICATOR[base]
            if indicator != forced:
                self.errors.append(
                    self.env._(
                        "Line %(line)s: a note on a type %(base)s document requires "
                        "billing indicator 4 (exempt), as the document it modifies.",
                        line=xt.first_line(line.name),
                        base=base,
                    )
                )
            return indicator
        if forced and indicator != forced:
            self.errors.append(
                self.env._(
                    "Line %(line)s: type %(type)s requires billing indicator "
                    "%(forced)s "
                    "(%(meaning)s).",
                    line=xt.first_line(line.name),
                    type=self.type,
                    forced=forced,
                    meaning=self.env._("exempt")
                    if forced == "4"
                    else self.env._("ITBIS 0%"),
                )
            )
        return indicator

    def _unit_price(self, line, taxes):
        price_unit = line.price_unit
        if any(tax.price_include for tax in taxes):
            gross = (
                line.price_unit * line.quantity * (1 - (line.discount or 0.0) / 100.0)
            )
            if gross:
                price_unit = price_unit * line.price_subtotal / gross
        return self.to_dop(price_unit)

    def _line_tax_amounts(self, taxes_data):
        """Per-tax amounts of one line: (DOP, document currency)."""
        amounts = defaultdict(float)
        amounts_currency = defaultdict(float)
        for tax_data in taxes_data or []:
            amounts[tax_data["tax"]] += abs(tax_data["tax_amount"])
            amounts_currency[tax_data["tax"]] += abs(tax_data["tax_amount_currency"])
        return amounts, amounts_currency

    def _build_items(self):
        product_lines = self._product_lines()
        # R131: a negative down-payment line is a deduction and one of 0.00 is
        # ignored; neither is an item. A positive one is an item.
        roles = {line: line._l10n_do_ecf_down_payment_role() for line in product_lines}
        deduction_lines = product_lines.filtered(
            lambda line: roles[line] == "deduction"
        )
        ignored = product_lines.filtered(lambda line: roles[line] == "ignored")
        # R29, R104: global adjustment lines are not items and are not numbered.
        adjustment_lines = (product_lines - deduction_lines - ignored).filtered(
            lambda line: line._l10n_do_ecf_adjustment_kind()
        )
        lines = product_lines - adjustment_lines - deduction_lines - ignored
        self.down_payment_items = any(roles[line] == "item" for line in lines)
        if not lines:
            self.errors.append(self.env._("An e-CF needs at least one product line."))
        if len(lines) > MAX_LINES:
            self.errors.append(self.env._("An e-CF cannot have more than 1,000 lines."))
        details = self._tax_details_by_line()
        for index, line in enumerate(lines, start=1):
            self.items.append(self._item(index, line, details.get(line)))
        self._collect_cash_rounding()
        self._build_adjustments(adjustment_lines, deduction_lines, details)
        self._spread_withholdings()

    def _item(self, index, line, taxes_data):
        precision = self.currency.rounding
        if float_compare(line.price_subtotal, 0.0, precision_rounding=precision) < 0:
            if self.down_payment_items and self.move.move_type in (
                "out_refund",
                "in_refund",
            ):
                # R136: Community's credit note for down payments larger than
                # what is left to invoice.
                self.errors.append(
                    self.env._(
                        "Line %s has a negative amount. This credit note deducts "
                        "order lines from down payments: credit the deposit invoice "
                        "instead, with a credit note made from it (R117), and invoice "
                        "the order again.",
                        xt.first_line(line.name),
                    )
                )
            else:
                self.errors.append(
                    self.env._(
                        "Line %s has a negative amount. A discount must use a "
                        "discount product (a product whose e-CF adjustment is a "
                        "global discount), a line discount, or a credit note.",
                        xt.first_line(line.name),
                    )
                )
        quantity = float_round(line.quantity, precision_digits=2)
        if quantity <= 0:
            self.errors.append(
                self.env._(
                    "Line %s needs a quantity above zero.", xt.first_line(line.name)
                )
            )
        itbis, additional, withholding = self._classify_taxes(line)
        indicator = self._indicator(line, itbis)
        tax_amounts, tax_amounts_currency = self._line_tax_amounts(taxes_data)
        amount = abs(line.balance) if self.foreign else line.price_subtotal
        amount_currency = line.price_subtotal
        if self._text_correction():
            amount = amount_currency = 0.0
        price = float_round(self._unit_price(line, line.tax_ids), precision_digits=4)
        discount_pct = float_round(line.discount or 0.0, precision_digits=2)
        # R114: a negative line discount is a line surcharge.
        surcharge_pct = -discount_pct if discount_pct < 0 else 0.0
        discount_pct = max(discount_pct, 0.0)
        rule = self._rule_type()
        adjusted = discount_pct or surcharge_pct
        if adjusted and self._purchase_base() in NO_LINE_DISCOUNT_TYPES:
            # R118.2: the XSDs of 43 and 47 have neither.
            self.errors.append(
                self.env._(
                    "Line %(line)s: a note on a type %(base)s document cannot carry "
                    "a line discount or surcharge (the modified document's type has "
                    "none).",
                    line=xt.first_line(line.name),
                    base=rule,
                )
            )
        elif discount_pct and rule in NO_LINE_DISCOUNT_TYPES:
            self.errors.append(
                self.env._(
                    "Line %(line)s: type %(type)s does not allow a line discount.",
                    line=xt.first_line(line.name),
                    type=rule,
                )
            )
        elif surcharge_pct and rule in NO_LINE_SURCHARGE_TYPES:
            self.errors.append(
                self.env._(
                    "Line %(line)s: type %(type)s does not allow a line surcharge "
                    "(negative discount).",
                    line=xt.first_line(line.name),
                    type=self.type,
                )
            )
        discount = (
            self.round(price * quantity * discount_pct / 100.0) if discount_pct else 0.0
        )
        surcharge = (
            self.round(price * quantity * surcharge_pct / 100.0)
            if surcharge_pct
            else 0.0
        )
        name = xt.clean_text(xt.first_line(line.product_id.name), 80) or xt.clean_text(
            xt.first_line(line.name), 80
        )
        if not name:
            self.errors.append(self.env._("Line %s needs a product or a label.", index))
        description = xt.clean_text(line.name, 1000)
        # R29, R118.2: always a service on type 47 and on notes on a 47.
        is_service = rule == "47" or (line.product_id.type == "service")
        if (
            not is_service
            and not line.product_id
            and self.company.l10n_do_ecf_deposit_line_kind == "order"
            and line._l10n_do_ecf_is_down_payment()
        ):
            # R144.2: a deposit line without product follows its order.
            is_service = line._l10n_do_ecf_order_is_services()
        item = {
            "NumeroLinea": str(index),
            "IndicadorFacturacion": indicator,
            "Retencion": self._withholding(line, withholding, tax_amounts, is_service),
            "NombreItem": name,
            "IndicadorBienoServicio": "2" if is_service else "1",
            "DescripcionItem": description
            if description and description != name
            else None,
            "CantidadItem": xt.fmt_quantity(quantity),
            "UnidadMedida": str(line.product_uom_id.l10n_do_ecf_unit_code)
            if line.product_uom_id.l10n_do_ecf_unit_code
            else None,
            "PrecioUnitarioItem": xt.fmt_price(price),
            "MontoItem": xt.fmt_amount(amount),
        }
        if discount:
            item["DescuentoMonto"] = xt.fmt_amount(discount)
            item["TablaSubDescuento"] = {
                "SubDescuento": [
                    {
                        "TipoSubDescuento": "%",
                        "SubDescuentoPorcentaje": xt.fmt_percent(discount_pct),
                        "MontoSubDescuento": xt.fmt_amount(discount),
                    }
                ]
            }
        if surcharge:
            item["RecargoMonto"] = xt.fmt_amount(surcharge)
            item["TablaSubRecargo"] = {
                "SubRecargo": [
                    {
                        "TipoSubRecargo": "%",
                        "SubRecargoPorcentaje": xt.fmt_percent(surcharge_pct),
                        "MontoSubRecargo": xt.fmt_amount(surcharge),
                    }
                ]
            }
        codes = self._line_additional_codes(line, additional)
        if codes:
            item["TablaImpuestoAdicional"] = {
                "ImpuestoAdicional": [{"TipoImpuesto": code} for code in codes]
            }
        if self.foreign:
            item["OtraMonedaDetalle"] = {
                "PrecioOtraMoneda": xt.fmt_price(
                    self._unit_price(line, line.tax_ids) * self.rate
                ),
                "DescuentoOtraMoneda": xt.fmt_amount(
                    line.price_unit * line.quantity * discount_pct / 100.0
                )
                if discount_pct
                else None,
                "RecargoOtraMoneda": xt.fmt_amount(
                    self._unit_price(line, line.tax_ids)
                    * self.rate
                    * line.quantity
                    * surcharge_pct
                    / 100.0
                )
                if surcharge_pct
                else None,
                "MontoItemOtraMoneda": xt.fmt_amount(amount_currency),
            }
        self.line_info.append(
            {
                "line": line,
                "indicator": indicator,
                "amount": self.round(amount),
                "price": price,
                "quantity": quantity,
                "discount": discount,
                "surcharge": surcharge,
                "codes": frozenset(codes),
                "itbis": sum(tax_amounts[tax] for tax in itbis),
                "itbis_currency": sum(tax_amounts_currency[tax] for tax in itbis),
                "additional": {tax: tax_amounts[tax] for tax in additional},
                "withheld": sum(tax_amounts[tax] for tax in withholding),
                # R145: the withheld amount per kind, and the item to lower.
                "withheld_kinds": {
                    kind: self.round(
                        sum(
                            tax_amounts[tax]
                            for tax in withholding
                            if tax.l10n_do_ecf_withholding_kind == kind
                        )
                    )
                    for kind in withholding.mapped("l10n_do_ecf_withholding_kind")
                },
                "item": item,
                "number": index,
                "amount_currency": amount_currency,
            }
        )
        return item

    # ------------------------------------------------------------------
    # Global adjustments (R104-R110)
    # ------------------------------------------------------------------

    def _adjustment_line(self, line, taxes_data, item_indicators, deduction=False):
        """R104-R106, and R131.2, R133, R141.3 and R145 for a down-payment
        deduction (`deduction`): the values of one adjustment line, or None
        when it is refused or ignored (errors are collected)."""
        name = xt.first_line(line.name) or line.product_id.display_name or ""
        if deduction:
            kind = "discount"  # R132.2; the product's kind is ignored (R131)
        else:
            kind = line._l10n_do_ecf_adjustment_kind()
            marker = line._l10n_do_ecf_computation_key().startswith("global_discount")
            if marker and line.product_id.l10n_do_ecf_adjustment_kind == "surcharge":
                self.errors.append(
                    self.env._(
                        "Line %s carries the global-discount marker of the sales "
                        "order but its product is an e-CF surcharge.",
                        name,
                    )
                )
                return None
        subtotal = line.price_subtotal
        if self.currency.is_zero(subtotal):
            return None  # R105: ignored
        if self._text_correction():
            if deduction:
                message = self.env._(
                    "Line %s: on a credit note that only corrects text (code 2) "
                    "every down-payment deduction must be 0.00.",
                    name,
                )
            else:
                message = self.env._(
                    "Line %s: on a credit note that only corrects text (code 2) "
                    "every global discount or surcharge must be 0.00.",
                    name,
                )
            self.errors.append(message)
            return None
        if self._rule_type() in NO_ADJUSTMENT_TYPES:
            # R107, R118.2, R133: notes on 43 and 47 follow their base type.
            if deduction:
                message = self.env._(
                    "Down-payment deductions are not allowed on type %(type)s or on "
                    "notes on it (line %(line)s).",
                    type=self._rule_type(),
                    line=name,
                )
            else:
                message = self.env._(
                    "Global discounts and surcharges are not allowed on type "
                    "%(type)s or on notes on it (line %(line)s).",
                    type=self._rule_type(),
                    line=name,
                )
            self.errors.append(message)
            return None
        if not deduction and (kind == "discount") != (subtotal < 0):
            self.errors.append(
                self.env._(
                    "Line %s: a global discount must have a negative amount and a "
                    "global surcharge a positive one.",
                    name,
                )
            )
            return None
        itbis, additional, withholding = self._classify_taxes(line)
        indicator = self._indicator(line, itbis)
        codes = self._line_additional_codes(line, additional)
        problems = []
        if indicator == "0":
            problems.append(self.env._("it is not billable (billing indicator 0)"))
        elif indicator not in item_indicators:
            problems.append(
                self.env._(
                    "no item has its billing indicator (%s)",
                    INDICATOR_WORDS.get(indicator, indicator),
                )
            )
        # R106.4; R133 and R145: a deduction's withholding may be spread.
        spread = deduction and self._spreads_withholdings()
        if withholding and not spread:
            problems.append(self.env._("it carries a withholding tax"))
        for problem in problems:
            if deduction:
                message = self.env._(
                    "Line %(line)s cannot be deducted as a down payment: %(problem)s.",
                    line=name,
                    problem=problem,
                )
            else:
                message = self.env._(
                    "Line %(line)s cannot be a global discount or surcharge: "
                    "%(problem)s.",
                    line=name,
                    problem=problem,
                )
            self.errors.append(message)
        if problems:
            return None
        sign = -1.0 if kind == "discount" else 1.0
        tax_amounts, tax_amounts_currency = self._line_tax_amounts(taxes_data)
        values = {
            "line": line,
            "kind": kind,
            "deduction": deduction,
            "indicator": indicator,
            "codes": codes,
            "amount": abs(line.balance) if self.foreign else abs(subtotal),
            "amount_currency": abs(subtotal),
            "itbis": sign * sum(tax_amounts[tax] for tax in itbis),
            "itbis_currency": sign * sum(tax_amounts_currency[tax] for tax in itbis),
            "additional": {tax: sign * tax_amounts[tax] for tax in additional},
        }
        if deduction:
            # R140.4: untaxed balance plus ITBIS and additional taxes, in DOP;
            # never the withholdings.
            values["advance"] = abs(line.balance) + sum(
                tax_amounts[tax] for tax in itbis | additional
            )
            # R145.2: W, per withholding kind.
            values["withheld_kinds"] = {
                kind: self.round(
                    sum(
                        tax_amounts[tax]
                        for tax in withholding
                        if tax.l10n_do_ecf_withholding_kind == kind
                    )
                )
                for kind in withholding.mapped("l10n_do_ecf_withholding_kind")
            }
        return values

    def _spreads_withholdings(self):
        """R145: the company spreads a deduction's withholding over the items."""
        return self.company.l10n_do_ecf_deduction_withholding == "spread"

    def _build_adjustments(self, lines, deduction_lines, details):
        """R105-R108, R132: group the adjustment lines and, under the deduction
        mode `discount`, the down-payment deductions, and make one entry per
        adjustment and billing indicator. Under `advance` the deductions are
        checked but give no entry (R140.2); they make MontoAvancePago."""
        item_indicators = {info["indicator"] for info in self.line_info}
        groups = {}
        candidates = [(line, False) for line in lines]
        candidates += [(line, True) for line in deduction_lines]
        candidates.sort(key=lambda candidate: (candidate[0].sequence, candidate[0].id))
        for line, deduction in candidates:
            values = self._adjustment_line(
                line, details.get(line), item_indicators, deduction
            )
            if values is None:
                continue
            key = line._l10n_do_ecf_computation_key()
            if deduction:
                self.deductions.append(values)
                if self.deduction_mode == "advance":
                    continue
                # R132.1: one down payment, never with a global discount.
                if not key.startswith("down_payment"):
                    key = ("deduction", line.id)
            elif not key.startswith("global_discount"):
                key = ("line", line.id)
            groups.setdefault(key, []).append(values)
        for group in groups.values():
            by_indicator = {}
            for values in group:
                by_indicator.setdefault(values["indicator"], []).append(values)
            for indicator in sorted(by_indicator):
                parts = by_indicator[indicator]
                additional = defaultdict(float)
                for part in parts:
                    for tax, amount in part["additional"].items():
                        additional[tax] += amount
                self.adjustments.append(
                    {
                        "line": parts[0]["line"],
                        "lines": self.move.env["account.move.line"].union(
                            *(p["line"] for p in parts)
                        ),
                        "kind": parts[0]["kind"],
                        "deduction": parts[0]["deduction"],
                        "indicator": indicator,
                        "amount": self.round(sum(p["amount"] for p in parts)),
                        "amount_currency": self.round(
                            sum(p["amount_currency"] for p in parts)
                        ),
                        "itbis": sum(p["itbis"] for p in parts),
                        "itbis_currency": sum(p["itbis_currency"] for p in parts),
                        "additional": dict(additional),
                    }
                )
        if len(self.adjustments) > MAX_ADJUSTMENT_ENTRIES:
            self.errors.append(
                self.env._(
                    "An e-CF carries at most 20 global discounts and surcharges; "
                    "this one would carry %s.",
                    len(self.adjustments),
                )
            )
        if self.deduction_mode == "advance":
            self.advance = self.round(sum(d["advance"] for d in self.deductions))

    @property
    def recorded_mode(self):
        """R142: what the e-CF document records: the deduction mode when the
        move has a deduction other than 0.00, else False."""
        return self.deduction_mode if self.deductions else False

    def _spread_withholdings(self):
        """R145.2: share each deduction's withheld amount W of each kind over
        the items of its billing indicator that carry a withholding of that
        kind, in proportion to MontoItem; the receiving item with the largest
        MontoItem (lowest NumeroLinea on a tie) takes W minus the others'
        shares. Each item's withheld amount is lowered by its shares."""
        if not self._spreads_withholdings():
            return
        lowered = defaultdict(float)
        for deduction in self.deductions:
            name = xt.first_line(deduction["line"].name)
            for kind, withheld in deduction["withheld_kinds"].items():
                receiving = [
                    info
                    for info in self.line_info
                    if info["indicator"] == deduction["indicator"]
                    and kind in info["withheld_kinds"]
                ]
                if not receiving:
                    self.errors.append(
                        self.env._(
                            "Line %(line)s: no item with %(indicator)s carries an "
                            "%(kind)s withholding, so the withholding of this "
                            "down-payment deduction cannot be spread over the items.",
                            line=name,
                            indicator=INDICATOR_WORDS.get(
                                deduction["indicator"], deduction["indicator"]
                            ),
                            kind="ITBIS" if kind == "itbis" else "ISR",
                        )
                    )
                    continue
                base = sum(info["amount"] for info in receiving)
                largest = max(
                    receiving, key=lambda info: (info["amount"], -info["number"])
                )
                shares = {
                    info["number"]: self.round(withheld * info["amount"] / base)
                    if base
                    else 0.0
                    for info in receiving
                    if info is not largest
                }
                shares[largest["number"]] = self.round(withheld - sum(shares.values()))
                for info in receiving:
                    lowered[info["number"], kind] += shares[info["number"]]
        below = []
        for info in self.line_info:
            for kind in WITHHOLDING_KINDS:
                share = self.round(lowered.get((info["number"], kind), 0.0))
                if not share:
                    continue
                amount = self.round(info["withheld_kinds"][kind] - share)
                if amount < 0:
                    below.append(xt.first_line(info["line"].name))
                    continue
                info["withheld_kinds"][kind] = amount
                info["withheld"] -= share
                block = info["item"].get("Retencion")
                element = WITHHOLDING_ELEMENTS[kind]
                if block and element in block:
                    block[element] = xt.fmt_amount(amount)
        if below:
            self.errors.append(
                self.env._(
                    "The withholdings of the down-payment deductions are larger than "
                    "the amount withheld on these items, whose withholding would "
                    "fall below 0.00: %s.",
                    ", ".join(dict.fromkeys(below)),
                )
            )

    @staticmethod
    def _sign(entry):
        return -1.0 if entry["kind"] == "discount" else 1.0

    def _adjustment_percentage(self, entry):
        """R108, Q28: the percentage when the items of the entry's indicator
        carry different sets of additional-tax codes, else None."""
        items = [i for i in self.line_info if i["indicator"] == entry["indicator"]]
        if len({info["codes"] for info in items}) < 2:
            return None
        base = sum(info["amount"] for info in items)
        value = float_round(
            100.0 * entry["amount"] / base if base else 0.0, precision_digits=2
        )
        if value <= 0.0 or value > 999.99:
            self.errors.append(
                self.env._(
                    "Line %(line)s: as a percentage of its items the global "
                    "discount or surcharge is %(value)s %%, outside DGII's range "
                    "(0.01 to 999.99).",
                    line=xt.first_line(entry["line"].name),
                    value=float_repr(value, 2),
                )
            )
        return value

    def _adjustment_values(self):
        """R108, R111: DescuentosORecargos, or None without entries."""
        entries = []
        for number, entry in enumerate(self.adjustments, start=1):
            percentage = self._adjustment_percentage(entry)
            entries.append(
                {
                    "NumeroLinea": str(number),
                    "TipoAjuste": "D" if entry["kind"] == "discount" else "R",
                    "DescripcionDescuentooRecargo": self._entry_description(entry),
                    "TipoValor": "%" if percentage is not None else "$",
                    "ValorDescuentooRecargo": float_repr(percentage, 2)
                    if percentage
                    else None,
                    "MontoDescuentooRecargo": xt.fmt_amount(entry["amount"]),
                    "MontoDescuentooRecargoOtraMoneda": xt.fmt_amount(
                        entry["amount_currency"]
                    )
                    if self.foreign
                    else None,
                    "IndicadorFacturacionDescuentooRecargo": entry["indicator"],
                }
            )
        return {"DescuentoORecargo": entries} if entries else None

    def _entry_description(self, entry):
        """R108, R132.3: the first line of the label of the entry's first line;
        for a deduction, "Anticipo" and the NCF of its deposit invoice when R134
        finds exactly one that has an NCF, or "Anticipo" when the label is
        empty."""
        label = xt.clean_text(xt.first_line(entry["line"].name), 45)
        if not entry.get("deduction"):
            return label
        deposits = self.move._l10n_do_ecf_deposit_invoices(entry["lines"])
        if len(deposits) == 1:
            ncf = deposits.l10n_do_ecf_encf or deposits.name or ""
            if MODIFIED_NCF_RE.match(ncf):
                return xt.clean_text(f"{DEDUCTION_DESCRIPTION} {ncf}", 45)
        return label or DEDUCTION_DESCRIPTION

    def _text_correction(self):
        return self.type == "34" and self.reference.get("code") == "2"

    def _line_additional_codes(self, line, additional):
        codes = []
        for tax in additional:
            code = tax.l10n_do_ecf_additional_tax_code
            if code not in SUPPORTED_ADDITIONAL_TAX_CODES:
                self.errors.append(
                    self.env._(
                        "The tax %(tax)s uses additional-tax code %(code)s; ISC on "
                        "alcohol and tobacco is not supported.",
                        tax=tax.name,
                        code=code,
                    )
                )
            elif self.type in NO_ADDITIONAL_TAX_TYPES or self._purchase_base():
                # R37, R118.2: nor do notes on 41, 43 and 47.
                self.errors.append(
                    self.env._(
                        "Type %(type)s does not allow additional taxes (%(tax)s).",
                        type=self._rule_type(),
                        tax=tax.name,
                    )
                )
            if code not in codes:
                codes.append(code)
        if len(codes) > 2:
            self.errors.append(
                self.env._(
                    "Line %s carries more than two additional taxes.",
                    xt.first_line(line.name),
                )
            )
        return codes

    def _withholding(self, line, withholding, tax_amounts, is_service):
        """R38: the Retencion block."""
        itbis_withheld = sum(
            tax_amounts[tax]
            for tax in withholding
            if tax.l10n_do_ecf_withholding_kind == "itbis"
        )
        isr_withheld = sum(
            tax_amounts[tax]
            for tax in withholding
            if tax.l10n_do_ecf_withholding_kind == "isr"
        )
        itbis_withheld = self.round(itbis_withheld)
        isr_withheld = self.round(isr_withheld)
        # R38, R118.3: notes on 41 and 47 follow the rule of their base type.
        rule = self._rule_type() if self.type in NOTE_TYPES else self.type
        if rule in ("41", "47"):
            block = {"IndicadorAgenteRetencionoPercepcion": "1"}
            if rule == "41":
                block["MontoITBISRetenido"] = xt.fmt_amount(itbis_withheld)
                if isr_withheld and is_service:
                    block["MontoISRRetenido"] = xt.fmt_amount(isr_withheld)
            elif self.type in NOTE_TYPES:
                has_isr = any(
                    tax.l10n_do_ecf_withholding_kind == "isr" for tax in withholding
                )
                if not has_isr and not self._text_correction():
                    self.errors.append(
                        self.env._(
                            "Line %(line)s: a note on a type 47 document needs an ISR "
                            "withholding tax on every line, as the payment abroad it "
                            "modifies.",
                            line=xt.first_line(line.name),
                        )
                    )
                block["MontoISRRetenido"] = xt.fmt_amount(isr_withheld)
            else:
                # TODO: 0.00 when no ISR is withheld (question 8 on issue #6).
                block["MontoISRRetenido"] = xt.fmt_amount(isr_withheld)
        elif withholding and self.type in ("31", "33", "34"):
            # R38: the amount of each withholding kind the line carries.
            kinds = set(withholding.mapped("l10n_do_ecf_withholding_kind"))
            block = {"IndicadorAgenteRetencionoPercepcion": "1"}
            if "itbis" in kinds:
                block["MontoITBISRetenido"] = xt.fmt_amount(itbis_withheld)
            if "isr" in kinds:
                block["MontoISRRetenido"] = xt.fmt_amount(isr_withheld)
        else:
            return None
        return block

    # ------------------------------------------------------------------
    # Totals (R31, R37, R38)
    # ------------------------------------------------------------------

    def _build_totals(self):
        by_indicator = defaultdict(float)
        itbis_by_indicator = defaultdict(float)
        additional = {}
        # R109: items, minus the discounts, plus the surcharges of each
        # indicator; ITBIS and additional taxes are the move's own amounts.
        for info in self.line_info + self.adjustments:
            sign = self._sign(info) if "kind" in info else 1.0
            by_indicator[info["indicator"]] += sign * info["amount"]
            itbis_by_indicator[info["indicator"]] += info["itbis"]
            for tax, amount in info["additional"].items():
                code = tax.l10n_do_ecf_additional_tax_code
                entry = additional.setdefault(code, {"rate": tax.amount, "amount": 0.0})
                entry["amount"] += amount
        for indicator in ("1", "2", "3", "4"):
            if self.adjustments and self.round(by_indicator.get(indicator, 0.0)) < 0:
                deductions = [
                    entry["line"]
                    for entry in self.adjustments
                    if entry["deduction"] and entry["indicator"] == indicator
                ]
                if deductions:
                    # R133: our design for the way forward.
                    self.errors.append(
                        self.env._(
                            "Line %(line)s: the down payment is larger than the "
                            "remaining items with %(indicator)s. Credit the deposit "
                            "invoice with a credit note instead.",
                            line=", ".join(
                                xt.first_line(line.name) for line in deductions
                            ),
                            indicator=INDICATOR_WORDS[indicator],
                        )
                    )
                else:
                    self.errors.append(
                        self.env._(
                            "The global discounts bring the total of %s below zero.",
                            INDICATOR_WORDS[indicator],
                        )
                    )
        totals = {}
        taxed_total = 0.0
        for indicator in ("1", "2", "3"):
            if indicator in by_indicator:
                taxed = self.round(by_indicator[indicator])
                taxed_total += taxed
                totals[f"MontoGravadoI{indicator}"] = xt.fmt_amount(taxed)
                totals[f"ITBIS{indicator}"] = str(ITBIS_RATES[indicator])
                totals[f"TotalITBIS{indicator}"] = xt.fmt_amount(
                    itbis_by_indicator[indicator]
                )
        total_itbis = self.round(sum(itbis_by_indicator[i] for i in ("1", "2", "3")))
        exempt = self.round(by_indicator.get("4", 0.0))
        additional_total = self.round(sum(e["amount"] for e in additional.values()))
        if any(i in by_indicator for i in ("1", "2", "3")):
            totals["MontoGravadoTotal"] = xt.fmt_amount(taxed_total)
            totals["TotalITBIS"] = xt.fmt_amount(total_itbis)
        if "4" in by_indicator:
            totals["MontoExento"] = xt.fmt_amount(exempt)
        if additional:
            totals["MontoImpuestoAdicional"] = xt.fmt_amount(additional_total)
            totals["ImpuestosAdicionales"] = {
                "ImpuestoAdicional": [
                    {
                        "TipoImpuesto": code,
                        "TasaImpuestoAdicional": xt.fmt_percent(entry["rate"]),
                        "OtrosImpuestosAdicionales": xt.fmt_amount(entry["amount"]),
                    }
                    for code, entry in sorted(additional.items())
                ]
            }
        self.components_total = self.round(
            taxed_total + exempt + total_itbis + additional_total
        )
        total = self.round(self.components_total + self.rounding)
        totals["MontoTotal"] = xt.fmt_amount(total)
        if "0" in by_indicator:
            totals["MontoNoFacturable"] = xt.fmt_amount(by_indicator["0"])
        # R38, R145: the sums of the items' withheld amounts, as written.
        blocks = [item["Retencion"] for item in self.items if item.get("Retencion")]
        itbis_values = [
            float(b["MontoITBISRetenido"]) for b in blocks if "MontoITBISRetenido" in b
        ]
        isr_values = [
            float(b["MontoISRRetenido"]) for b in blocks if "MontoISRRetenido" in b
        ]
        if itbis_values:
            totals["TotalITBISRetenido"] = xt.fmt_amount(sum(itbis_values))
        if isr_values:
            totals["TotalISRRetencion"] = xt.fmt_amount(sum(isr_values))
        if self.advance:
            # R140.4, R140.5: written only when MontoAvancePago is above 0.00.
            totals["MontoAvancePago"] = xt.fmt_amount(self.advance)
            totals["ValorPagar"] = xt.fmt_amount(total - self.advance)
            if self.round(total - self.advance) < 0:
                self.errors.append(
                    self.env._(
                        "The down payments (%(advance)s) are larger than what is left "
                        "to invoice (MontoTotal %(total)s). Credit the deposit "
                        "invoice with a credit note instead.",
                        advance=xt.fmt_amount(self.advance),
                        total=xt.fmt_amount(total),
                    )
                )
        self.total = total
        self.additional = additional
        self.by_indicator = by_indicator
        self.itbis_by_indicator = itbis_by_indicator
        return totals

    def _other_currency(self, totals):
        """R34: OtraMoneda, from the document-currency amounts of the lines;
        additional taxes are computed in DOP and converted (Appendix A.5)."""
        if not self.foreign:
            return None
        rate = self.rate
        taxed = defaultdict(float)
        itbis = defaultdict(float)
        for info in self.line_info + self.adjustments:
            sign = self._sign(info) if "kind" in info else 1.0
            taxed[info["indicator"]] += sign * info["amount_currency"]
            itbis[info["indicator"]] += info["itbis_currency"]
        values = {
            "TipoMoneda": DGII_CURRENCY_CODES.get(self.currency.name),
            "TipoCambio": xt.fmt_rate(1.0 / rate) if rate else None,
        }
        taxed_total = itbis_total = 0.0
        for indicator in ("1", "2", "3"):
            if f"MontoGravadoI{indicator}" in totals:
                taxed_total += self.round(taxed[indicator])
                itbis_total += self.round(itbis[indicator])
                values[f"MontoGravado{indicator}OtraMoneda"] = xt.fmt_amount(
                    taxed[indicator]
                )
                values[f"TotalITBIS{indicator}OtraMoneda"] = xt.fmt_amount(
                    itbis[indicator]
                )
        if "MontoGravadoTotal" in totals:
            values["MontoGravadoTotalOtraMoneda"] = xt.fmt_amount(taxed_total)
            values["TotalITBISOtraMoneda"] = xt.fmt_amount(itbis_total)
        exempt = self.round(taxed["4"]) if "MontoExento" in totals else 0.0
        if "MontoExento" in totals:
            values["MontoExentoOtraMoneda"] = xt.fmt_amount(exempt)
        additional_total = 0.0
        if self.additional:
            groups = []
            for code, entry in sorted(self.additional.items()):
                amount = self.round(entry["amount"] * rate)
                additional_total += amount
                groups.append(
                    {
                        "TipoImpuestoOtraMoneda": code,
                        "TasaImpuestoAdicionalOtraMoneda": xt.fmt_percent(
                            entry["rate"]
                        ),
                        "OtrosImpuestosAdicionalesOtraMoneda": xt.fmt_amount(amount),
                    }
                )
            values["MontoImpuestoAdicionalOtraMoneda"] = xt.fmt_amount(additional_total)
            values["ImpuestosAdicionalesOtraMoneda"] = {
                "ImpuestoAdicionalOtraMoneda": groups
            }
        values["MontoTotalOtraMoneda"] = xt.fmt_amount(
            taxed_total
            + exempt
            + itbis_total
            + additional_total
            + self.rounding_currency
        )
        return values

    def _expected_total(self):
        """The move's total in DOP, as MontoTotal must carry it (R31, R34): Odoo's
        total plus the withholdings, which MontoTotal does not subtract (R38), minus
        the non-billable lines, which go to MontoNoFacturable instead, plus
        MontoAvancePago under the deduction mode `advance` (R140.3)."""
        # R140.3: under `advance` MontoTotal is the whole order's.
        total = abs(self.move.amount_total_signed) + self.advance
        for info in self.line_info:
            total += info["withheld"]
            if info["indicator"] == "0":
                total -= info["amount"] + info["itbis"]
        return self.round(total)

    def _check_tolerances(self, totals):
        """R32: recompute DGII's checks and refuse what DGII would only accept
        conditionally."""
        for info in self.line_info:
            expected = (
                info["price"] * info["quantity"] - info["discount"] + info["surcharge"]
            )
            if self._text_correction():
                continue
            if abs(expected - info["amount"]) > 1.0:
                self.errors.append(
                    self.env._(
                        "Line %(line)s: %(amount)s differs by more than 1.00 from "
                        "quantity x unit price - discount + surcharge.",
                        line=xt.first_line(info["line"].name),
                        amount=xt.fmt_amount(info["amount"]),
                    )
                )
        tolerance = max(len(self.line_info), 1)
        if abs(self.total - self.components_total) > tolerance:
            self.errors.append(
                self.env._(
                    "MontoTotal %(total)s differs from the sum of its parts "
                    "%(parts)s by more than the tolerance.",
                    total=xt.fmt_amount(self.total),
                    parts=xt.fmt_amount(self.components_total),
                )
            )
        # Issue #11 §5: the signed total must be the move's own total in DOP.
        expected = self._expected_total()
        if not self._text_correction() and abs(self.total - expected) > tolerance:
            self.errors.append(
                self.env._(
                    "MontoTotal %(total)s differs from the move's total in DOP "
                    "%(expected)s by more than DGII's tolerance (%(tolerance)s).",
                    total=xt.fmt_amount(self.total),
                    expected=xt.fmt_amount(expected),
                    tolerance=xt.fmt_amount(tolerance),
                )
            )
        for indicator in ("1", "2"):
            taxed = totals.get(f"MontoGravadoI{indicator}")
            if taxed is None:
                continue
            expected = float(taxed) * ITBIS_RATES[indicator] / 100.0
            actual = float(totals[f"TotalITBIS{indicator}"])
            if abs(expected - actual) > tolerance:
                self.errors.append(
                    self.env._(
                        "TotalITBIS%(n)s %(actual)s differs from DGII's computation "
                        "%(expected)s by more than the tolerance.",
                        n=indicator,
                        actual=xt.fmt_amount(actual),
                        expected=xt.fmt_amount(expected),
                    )
                )
        if not self._text_correction():
            self._check_additional_taxes(tolerance)

    def _check_additional_taxes(self, tolerance):
        """R110: each additional-tax code's header amount against its rate x the
        MontoItem of the items carrying it, adjusted by their share (in
        proportion to MontoItem) of the global adjustments of their indicator."""
        base = defaultdict(float)
        net = defaultdict(float)
        for info in self.line_info:
            base[info["indicator"]] += info["amount"]
        for entry in self.adjustments:
            net[entry["indicator"]] += self._sign(entry) * entry["amount"]
        for code, values in sorted(self.additional.items()):
            taxed = 0.0
            for info in self.line_info:
                if code not in info["codes"]:
                    continue
                indicator = info["indicator"]
                share = (
                    net[indicator] * info["amount"] / base[indicator]
                    if base[indicator]
                    else 0.0
                )
                taxed += info["amount"] + share
            expected = taxed * values["rate"] / 100.0
            if abs(expected - values["amount"]) > tolerance:
                self.errors.append(
                    self.env._(
                        "Additional tax %(code)s: %(actual)s differs from DGII's "
                        "computation %(expected)s by more than the tolerance; give "
                        "the global discount or surcharge the same taxes as the "
                        "items it applies to.",
                        code=code,
                        actual=xt.fmt_amount(values["amount"]),
                        expected=xt.fmt_amount(expected),
                    )
                )

    # ------------------------------------------------------------------
    # Header sections
    # ------------------------------------------------------------------

    def _payment(self):
        """R35: TipoPago, FechaLimitePago and TerminoPago."""
        move = self.move
        if float_is_zero(self.total, precision_digits=2):
            return {"TipoPago": "3"}
        due = move.invoice_date_due
        if not due or due <= move.invoice_date:
            return {"TipoPago": "1"}
        return {
            "TipoPago": "2",
            "FechaLimitePago": xt.fmt_date(due),
            "TerminoPago": xt.clean_pattern_text(move.invoice_payment_term_id.name, 15),
        }

    def _id_doc(self, totals):
        move = self.move
        id_doc = {
            "TipoeCF": self.type,
            "eNCF": self.encf,
            "FechaVencimientoSecuencia": xt.fmt_date(self.expiry_date)
            if self.type not in ("32", "34")
            else None,
            "IndicadorMontoGravado": "0"
            if any(i in self.by_indicator for i in ("1", "2", "3"))
            else None,
            "TipoIngresos": move.l10n_do_ecf_income_type or "01",
        }
        if self.type == "34":
            id_doc["IndicadorNotaCredito"] = self._credit_note_indicator()
        id_doc.update(self._payment())
        return id_doc

    def _credit_note_indicator(self):
        """R36: 1 when the note is dated more than 30 days after the credited
        document, else 0."""
        origin_date = self.reference.get("date")
        note_date = self.move.invoice_date
        if (
            origin_date
            and note_date
            and note_date - origin_date > timedelta(days=CREDIT_NOTE_ITBIS_DAYS)
        ):
            return "1"
        return "0"

    def _issuer(self):
        """R28: Emisor."""
        company = self.company
        partner = company.partner_id
        street = ", ".join(p for p in (company.street, company.street2) if p)
        phone = xt.clean_phone(company.phone)
        if (
            self.move.invoice_date
            and company.l10n_do_ecf_start_date
            and (self.move.invoice_date < company.l10n_do_ecf_start_date)
        ):
            self.errors.append(
                self.env._(
                    "The issue date %(date)s is before the date the company became an "
                    "electronic issuer (%(start)s).",
                    date=self.move.invoice_date,
                    start=company.l10n_do_ecf_start_date,
                )
            )
        # R118.4: types 41, 43 and 47 have no seller code, nor do notes on them.
        seller = (
            None
            if self._purchase_base()
            else xt.clean_text(self.move.invoice_user_id.login, 60)
        )
        return {
            "RNCEmisor": company._l10n_do_ecf_rnc(),
            "RazonSocialEmisor": xt.clean_text(company.name, 150),
            "NombreComercial": xt.clean_text(company.l10n_do_ecf_trade_name, 150),
            "Sucursal": xt.clean_text(company.l10n_do_ecf_branch, 20),
            "DireccionEmisor": xt.clean_text(street, 100),
            "Municipio": company.l10n_do_ecf_municipality_code or None,
            "Provincia": company.state_id.l10n_do_ecf_dgii_code or None,
            "TablaTelefonoEmisor": {"TelefonoEmisor": [phone]} if phone else None,
            "CorreoEmisor": xt.clean_email(company.email or partner.email, self.type),
            "WebSite": xt.clean_text(company.website, 50),
            "ActividadEconomica": xt.clean_text(
                company.l10n_do_ecf_economic_activity, 100
            ),
            "CodigoVendedor": seller,
            "FechaEmision": xt.fmt_date(self.move.invoice_date),
        }

    def _buyer_identity(self):
        partner = self.move.commercial_partner_id
        rnc = foreign_id = None
        if partner._l10n_do_ecf_is_foreign():
            foreign_id = xt.clean_text((partner.vat or "").replace(" ", ""), 20)
        else:
            digits = xt.only_digits(partner.vat)
            if len(digits) in (9, 11):
                rnc = digits
        return partner, rnc, foreign_id

    def _rule_type(self):
        """R9, R115: types 33 and 34 follow the rule of the document they modify
        (their base type); other types their own."""
        if self.type in NOTE_TYPES:
            return (
                self.reference.get("base_type")
                or referenced_type(self.reference.get("ncf"))
                or "31"
            )
        return self.type

    def _purchase_base(self):
        """R118: the base type of a note on a 41, 43 or 47, else None."""
        if self.type in NOTE_TYPES:
            rule = self._rule_type()
            return rule if rule in PURCHASE_TYPES else None
        return None

    def _buyer(self, totals):
        """R9, R10, R118.1: Comprador."""
        if self._rule_type() == "43":
            return None
        partner, rnc, foreign_id = self._buyer_identity()
        name = xt.clean_text(partner.name, 150)
        rule = self._rule_type()
        reference_total = self.reference.get("total")
        total = reference_total if reference_total is not None else self.total
        missing = []
        if rule in ("31", "45", "41"):
            if not rnc:
                missing.append(self.env._("the buyer's RNC or cédula"))
            elif rule in ("31", "45") and not partner._check_vat_number("DO", rnc):
                missing.append(
                    self.env._("a valid RNC or cédula for the buyer (%s)", rnc)
                )
        elif rule in ("44", "46") or (rule == "32" and total >= RFCE_THRESHOLD):
            if not rnc and not foreign_id:
                missing.append(self.env._("the buyer's RNC, cédula or foreign tax ID"))
        if rule != "47" and not name:
            missing.append(self.env._("the buyer's name"))
        if missing:
            self.errors.append(
                self.env._(
                    "Missing buyer data for type %(type)s: %(missing)s",
                    type=self.type,
                    missing=", ".join(missing),
                )
            )
        if rule == "47":
            return {"IdentificadorExtranjero": foreign_id, "RazonSocialComprador": name}
        if rule == "41":
            return {"RNCComprador": rnc, "RazonSocialComprador": name}
        street = ", ".join(p for p in (partner.street, partner.street2) if p)
        email = xt.clean_email(partner.email, self.type)
        if partner.email and partner.email.strip() and not email:
            # R25: CorreoComprador is optional; leave it out and say so (#159).
            self.notes.append(
                self.env._(
                    "The buyer's e-mail %s does not fit DGII's e-mail pattern, so "
                    "the e-CF was issued without it (CorreoComprador).",
                    partner.email.strip(),
                )
            )
        buyer = {
            "RNCComprador": rnc,
            "IdentificadorExtranjero": None if rnc else foreign_id,
            "RazonSocialComprador": name,
            "CorreoComprador": email,
            "DireccionComprador": xt.clean_text(street, 100),
            "ProvinciaComprador": partner.state_id.l10n_do_ecf_dgii_code or None,
            "CodigoInternoComprador": xt.clean_text(partner.ref, 20),
        }
        if self.type == "46" and partner.country_id:
            country = xt.clean_pattern_text(
                partner.country_id.name, 60, r"[^A-Za-zñÑáéíóúÁÉÍÓÚ ]"
            )
            buyer["PaisComprador"] = country if country and len(country) >= 3 else None
        return buyer

    def _reference(self):
        """R36, R119: InformacionReferencia."""
        reference = self.reference
        if not reference.get("ncf"):
            return None
        return {
            "NCFModificado": reference["ncf"],
            "RNCOtroContribuyente": reference.get("other_rnc") or None,
            "FechaNCFModificado": xt.fmt_date(reference.get("date")),
            "CodigoModificacion": reference.get("code"),
            "RazonModificacion": xt.clean_text(reference.get("reason"), 90)
            if self.type in ("33", "34")
            else None,
        }
