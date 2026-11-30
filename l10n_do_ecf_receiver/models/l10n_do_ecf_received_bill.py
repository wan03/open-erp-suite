"""Draft vendor bills from received e-CF (spec R33-R47, R51, R52)."""

import logging

from odoo import Command, fields, models
from odoo.tools import SQL, float_round

from odoo.addons.l10n_do_ecf.const import ITBIS_RATES, SUPPORTED_ADDITIONAL_TAX_CODES

from ..const import DGII_TO_ISO_CURRENCY
from ..tools.xmlcheck import text
from .product import GOODS_PRODUCT_XMLID

_logger = logging.getLogger(__name__)

# R36: indicator names in the review messages.
INDICATOR_NAMES = {
    "0": "not billable",
    "1": "ITBIS 18 %",
    "2": "ITBIS 16 %",
    "3": "ITBIS 0 %",
    "4": "exempt",
}
REPLACEMENT_CODE = "4"  # R46: replaces a contingency NCF
GOODS = "1"  # IndicadorBienoServicio: 1 goods, 2 services
SERVICES = "2"
# R66, 606 spec R27: product types read as goods; Service is services.
GOODS_PRODUCT_TYPES = ("consu", "combo")
# R45: the document's figures, their OtraMoneda mirrors, and the bill's.
TOTAL_FIGURES = (
    ("MontoGravadoI1", "MontoGravado1OtraMoneda", ("untaxed", "1")),
    ("MontoGravadoI2", "MontoGravado2OtraMoneda", ("untaxed", "2")),
    ("MontoGravadoI3", "MontoGravado3OtraMoneda", ("untaxed", "3")),
    ("TotalITBIS1", "TotalITBIS1OtraMoneda", ("tax", "1")),
    ("TotalITBIS2", "TotalITBIS2OtraMoneda", ("tax", "2")),
    ("TotalITBIS3", "TotalITBIS3OtraMoneda", ("tax", "3")),
    ("MontoExento", "MontoExentoOtraMoneda", ("untaxed", "4")),
)


def _half_up(value):
    return float_round(value, precision_digits=2, rounding_method="HALF-UP")


def _line_kind(value):
    """R66: goods for IndicadorBienoServicio 1, services otherwise."""
    return GOODS if value == GOODS else SERVICES


def _float(element, path):
    value = text(element, path) if element is not None else ""
    try:
        return float(value) if value else None
    except ValueError:
        return None


class BillBuilder:
    """Builds the values of one draft bill and collects its review reasons."""

    def __init__(self, record, root):
        self.record = record
        self.root = root
        self.env = record.env
        self.company = record.company_id
        self.reasons = []  # (code, message, line number, check key)
        self.price_included = (
            text(root, "Encabezado/IdDoc/IndicadorMontoGravado") == "1"
        )
        totals = root.find("Encabezado/Totales")
        self.rates = {
            indicator: _float(totals, f"ITBIS{indicator}") or float(rate)
            for indicator, rate in ITBIS_RATES.items()
        }
        self.withholding_itbis = 0.0
        self.withholding_isr = 0.0
        self.withholding_declared = False
        self.partner = self.env["res.partner"]
        self.currency, self.exchange_rate = self._currency()
        # R43: the item lines already built (indicator, kind, tax, amount).
        self.items = []
        # R66: the shared goods product, and the account it must not change.
        self.goods_product = self.env.ref(GOODS_PRODUCT_XMLID, raise_if_not_found=False)
        journal = self.company.l10n_do_ecf_rcv_journal_id
        self.default_account = journal.default_account_id

    @property
    def foreign(self):
        return self.exchange_rate is not None

    def reason(self, code, message, line_number=0, check_key=None):
        self.reasons.append((code, message, line_number, check_key))

    # ------------------------------------------------------------------
    # Supplier (R35)
    # ------------------------------------------------------------------

    def supplier_candidates(self, rnc):
        """Partners visible to the company whose vat, digits only, is `rnc`."""
        self.env.cr.execute(
            SQL(
                "SELECT id FROM res_partner WHERE active AND vat IS NOT NULL"
                " AND regexp_replace(vat, '[^0-9]', '', 'g') = %s"
                " AND (company_id IS NULL OR company_id = %s)",
                rnc,
                self.company.id,
            )
        )
        ids = [row[0] for row in self.env.cr.fetchall()]
        return self.env["res.partner"].browse(ids)

    def match_supplier(self):
        record = self.record
        commercial = self.supplier_candidates(record.supplier_rnc).commercial_partner_id
        if len(commercial) == 1:
            self.partner = commercial
        elif not commercial:
            self.reason(
                "supplier_not_found",
                self.env._(
                    "No supplier has the RNC %(rnc)s (%(name)s).",
                    rnc=record.supplier_rnc,
                    name=record.supplier_name,
                ),
            )
        else:
            self.reason(
                "supplier_ambiguous",
                self.env._(
                    "Several suppliers have the RNC %(rnc)s: %(names)s.",
                    rnc=record.supplier_rnc,
                    names=", ".join(commercial.mapped("display_name")),
                ),
            )

    # ------------------------------------------------------------------
    # Currency (R37)
    # ------------------------------------------------------------------

    def _currency(self):
        code = text(self.root, "Encabezado/OtraMoneda/TipoMoneda")
        if not code:
            return self.company.currency_id, None
        iso = DGII_TO_ISO_CURRENCY.get(code, code)
        currency = self.env["res.currency"].search([("name", "=", iso)], limit=1)
        rate = _float(self.root, "Encabezado/OtraMoneda/TipoCambio")
        if not currency or not rate:
            self.reason(
                "currency_unknown",
                self.env._(
                    "The currency %s is unknown or inactive; the bill is in DOP.", code
                ),
                check_key=f"currency:{iso}",
            )
            return self.company.currency_id, None
        return currency, rate

    def amount(self, element, dop_path, foreign_path):
        """A document amount in the bill's currency (R37, R43)."""
        dop = _float(element, dop_path)
        if not self.foreign:
            return dop
        value = _float(element, foreign_path) if foreign_path else None
        if value is None and dop is not None:
            value = dop / self.exchange_rate
        return value

    # ------------------------------------------------------------------
    # Taxes (R36, R39, R41)
    # ------------------------------------------------------------------

    def itbis_tax(self, indicator, kind, line_key, line_number, label):
        tax = self.env["l10n_do_ecf.received.tax_map"]._find(
            self.company, indicator, kind
        )
        if not tax:
            self.reason(
                "tax_unmapped",
                self.env._(
                    "No purchase tax is mapped for %(label)s, %(indicator)s.",
                    label=label,
                    indicator=INDICATOR_NAMES.get(indicator, indicator),
                ),
                line_number,
                f"{line_key}|itbis",
            )
        return tax

    def additional_taxes(self, item, line_key, line_number):
        taxes = self.env["account.tax"]
        nodes = item.findall("TablaImpuestoAdicional/ImpuestoAdicional/TipoImpuesto")
        for code in [(node.text or "").strip() for node in nodes]:
            if code not in SUPPORTED_ADDITIONAL_TAX_CODES:
                self.reason(
                    "additional_tax_unsupported",
                    self.env._(
                        "Line %(line)s carries the additional tax %(code)s, which "
                        "is not supported.",
                        line=line_number,
                        code=code,
                    ),
                    line_number,
                )
                continue
            tax = self.env["account.tax"].search(
                [
                    ("company_id", "=", self.company.id),
                    ("type_tax_use", "=", "purchase"),
                    ("l10n_do_ecf_additional_tax_code", "=", code),
                ],
                limit=1,
            )
            if tax:
                taxes |= tax
            else:
                self.reason(
                    "tax_unmapped",
                    self.env._(
                        "No purchase tax has the additional-tax code %(code)s "
                        "(line %(line)s).",
                        code=code,
                        line=line_number,
                    ),
                    line_number,
                    f"{line_key}|additional:{code}",
                )
        return taxes

    def net_price(self, price, indicator):
        """R39: prices that include ITBIS are divided by (1 + rate)."""
        if self.price_included and indicator in ("1", "2") and price:
            return price / (1 + self.rates[indicator] / 100)
        return price

    # ------------------------------------------------------------------
    # Products and units (R38, R42)
    # ------------------------------------------------------------------

    def _company_products(self, products, kind):
        """R42, R66: active purchasable products of the company and of the
        line's kind (Goods or Combo for goods, Service for services)."""
        return products.filtered(
            lambda p: p.active
            and p.purchase_ok
            and p.company_id in (self.company, self.env["res.company"])
            and ((p.type in GOODS_PRODUCT_TYPES) == (kind == GOODS))
        )

    def kind_values(self, kind):
        """R66: a goods line without a matched product gets the goods product;
        it changes nothing else, so the account stays the journal's default."""
        if kind != GOODS or not self.goods_product:
            return {}
        return {
            "product_id": self.goods_product.id,
            "account_id": self.default_account.id,
        }

    def product(self, item, kind):
        Product = self.env["product.product"].with_company(self.company)
        codes = [
            text(node, "CodigoItem")
            for node in item.findall("TablaCodigosItem/CodigosItem")
        ]
        for code in filter(None, codes):
            if self.partner:
                infos = self.env["product.supplierinfo"].search(
                    [
                        ("partner_id", "child_of", self.partner.id),
                        ("product_code", "=", code),
                        ("company_id", "in", (False, self.company.id)),
                    ]
                )
                products = self._company_products(
                    infos.product_id
                    | infos.filtered(
                        lambda i: not i.product_id
                    ).product_tmpl_id.product_variant_ids,
                    kind,
                )
                if len(products) == 1:
                    return products
            for field in ("barcode", "default_code"):
                products = self._company_products(
                    Product.search([(field, "=", code)]), kind
                )
                if len(products) == 1:
                    return products
        return Product

    def uom(self, item):
        code = text(item, "UnidadMedida")
        if not code.isdigit():
            return self.env["uom.uom"]
        return self.env["uom.uom"].search(
            [("l10n_do_ecf_unit_code", "=", int(code))], limit=1
        )

    # ------------------------------------------------------------------
    # Lines (R38-R43)
    # ------------------------------------------------------------------

    def item_lines(self):
        items = self.root.findall("DetallesItems/Item")
        items.sort(key=lambda i: int(text(i, "NumeroLinea") or 0))
        return [self.item_line(item) for item in items]

    def item_line(self, item):
        number = int(text(item, "NumeroLinea") or 0)
        line_key = f"item:{number}"
        indicator = text(item, "IndicadorFacturacion")
        label = text(item, "NombreItem")
        if text(item, "DescripcionItem"):
            label = f"{label}\n{text(item, 'DescripcionItem')}"
        self.add_withholding(item)
        if indicator == "0":
            # R40: not part of MontoTotal; a note line.
            return self.note_line(label, text(item, "MontoItem"), line_key)
        quantity = _float(item, "CantidadItem") or 0.0
        price = self.amount(
            item, "PrecioUnitarioItem", "OtraMonedaDetalle/PrecioOtraMoneda"
        )
        price = price or 0.0
        values = {
            "name": label,
            "quantity": quantity,
            "price_unit": self.net_price(price, indicator),
            "discount": self.discount(item, price, quantity),
            "l10n_do_ecf_rcv_line_key": line_key,
        }
        kind = _line_kind(text(item, "IndicadorBienoServicio"))
        itbis = self.itbis_tax(
            indicator, kind, line_key, number, self.env._("line %s", number)
        )
        taxes = itbis | self.additional_taxes(item, line_key, number)
        values["tax_ids"] = [Command.set(taxes.ids)]
        product = self.product(item, kind)
        if product:
            values["product_id"] = product.id
        else:
            values.update(self.kind_values(kind))
        self.items.append(
            {
                "number": number,
                "indicator": indicator,
                "kind": kind,
                "tax": itbis,
                "amount": self.amount(
                    item, "MontoItem", "OtraMonedaDetalle/MontoItemOtraMoneda"
                )
                or 0.0,
            }
        )
        uom = self.uom(item)
        if uom:
            values["product_uom_id"] = uom.id
        return values

    def note_line(self, label, amount, line_key):
        """R40: a line of billing indicator 0 (not billable) is outside
        MontoTotal: a note line with its label and amount, and review reason
        non_billable_lines."""
        self.reason(
            "non_billable_lines",
            self.env._("The document has non-billable lines."),
        )
        return {
            "display_type": "line_note",
            "name": self.env._(
                "%(label)s (not billable: %(amount)s)", label=label, amount=amount
            ),
            "l10n_do_ecf_rcv_line_key": line_key,
        }

    def discount(self, item, price, quantity):
        """R38: a discount percentage that makes the subtotal MontoItem; a
        surcharge gives a negative discount."""
        if text(item, "DescuentoMonto") == "" and text(item, "RecargoMonto") == "":
            return 0.0
        amount = self.amount(item, "MontoItem", "OtraMonedaDetalle/MontoItemOtraMoneda")
        gross = price * quantity
        if not gross or amount is None:
            return 0.0
        digits = self.env["decimal.precision"].precision_get("Discount")
        return float_round((1 - amount / gross) * 100, precision_digits=digits)

    def add_withholding(self, item):
        """R41: the supplier declares that the company must withhold."""
        if item.find("Retencion") is not None:
            self.withholding_declared = True
            self.withholding_itbis += _float(item, "Retencion/MontoITBISRetenido") or 0
            self.withholding_isr += _float(item, "Retencion/MontoISRRetenido") or 0

    def adjustment_lines(self):
        """R43: global discounts (D) and surcharges (R), spread over the item
        lines of their billing indicator, goods and services alike, in
        proportion to their MontoItem; one line per tax and kind."""
        lines = []
        for entry in self.root.findall("DescuentosORecargos/DescuentoORecargo"):
            number = int(text(entry, "NumeroLinea") or 0)
            line_key = f"adjustment:{number}"
            is_discount = text(entry, "TipoAjuste") == "D"
            label = text(entry, "DescripcionDescuentooRecargo") or (
                "Descuento" if is_discount else "Recargo"
            )
            indicator = text(entry, "IndicadorFacturacionDescuentooRecargo")
            if text(entry, "IndicadorNorma1007") == "1":
                self.reason(
                    "special_discount",
                    self.env._(
                        "Adjustment %s is a special discount (Norma 10-07).", number
                    ),
                )
            amount = self.amount(
                entry, "MontoDescuentooRecargo", "MontoDescuentooRecargoOtraMoneda"
            )
            if not amount:
                continue  # R43 step 5
            if indicator == "0":
                # R40, R43 (maintainer decision, issue #99): an entry of billing
                # indicator 0 is outside MontoTotal, like an item line of it.
                lines.append(
                    self.note_line(
                        label,
                        text(entry, "MontoDescuentooRecargo") or f"{amount:.2f}",
                        line_key,
                    )
                )
                continue
            sign = -1 if is_discount else 1
            if not indicator:
                # R43 step 4: no indicator, no tax.
                self.reason(
                    "tax_unmapped",
                    self.env._(
                        "Adjustment %s has no billing indicator, so it has no tax.",
                        number,
                    ),
                    number,
                    f"{line_key}|itbis",
                )
                lines.append(
                    self.adjustment_line(
                        line_key, label, sign * _half_up(amount), self.no_tax, SERVICES
                    )
                )
                continue
            items = [item for item in self.items if item["indicator"] == indicator]
            if not items:
                # R43 step 4: one services line, so its tax is the one of
                # (indicator, services), else (indicator, any) (R36; maintainer
                # decision, issue #99).
                tax = self.itbis_tax(
                    indicator,
                    SERVICES,
                    line_key,
                    number,
                    self.env._("adjustment %s", number),
                )
                price = sign * _half_up(self.net_price(amount, indicator))
                lines.append(
                    self.adjustment_line(line_key, label, price, tax, SERVICES)
                )
                continue
            groups = self.adjustment_groups(items, amount)
            for index, group in enumerate(groups, start=1):
                key = line_key if len(groups) == 1 else f"{line_key}:{index}"
                if not group["tax"]:
                    self.reason(
                        "tax_unmapped",
                        self.env._(
                            "No purchase tax is mapped for adjustment %(number)s, "
                            "%(indicator)s.",
                            number=number,
                            indicator=INDICATOR_NAMES.get(indicator, indicator),
                        ),
                        number,
                        f"{key}|itbis",
                    )
                price = sign * _half_up(self.net_price(group["part"], indicator))
                lines.append(
                    self.adjustment_line(key, label, price, group["tax"], group["kind"])
                )
        return lines

    @property
    def no_tax(self):
        return self.env["account.tax"]

    @staticmethod
    def adjustment_groups(items, amount):
        """R43 steps 1-2: the item lines grouped by tax and kind, each with its
        part of `amount`, rounded half-up; the group with the largest share (the
        lowest first line number on a tie) takes the remainder."""
        groups = {}
        for item in items:
            group = groups.setdefault(
                (item["tax"].id, item["kind"]),
                {
                    "tax": item["tax"],
                    "kind": item["kind"],
                    "first": item["number"],
                    "amount": 0.0,
                },
            )
            group["amount"] += item["amount"]
            group["first"] = min(group["first"], item["number"])
        groups = sorted(groups.values(), key=lambda g: g["first"])
        base = sum(group["amount"] for group in groups)
        largest = max(groups, key=lambda g: (g["amount"], -g["first"]))
        for group in groups:
            group["part"] = _half_up(amount * group["amount"] / base) if base else 0.0
        largest["part"] = _half_up(
            amount - sum(g["part"] for g in groups if g is not largest)
        )
        return groups

    def adjustment_line(self, key, label, price, tax, kind):
        """R43 step 3: quantity 1, the group's tax and kind (R66)."""
        return {
            "name": label,
            "quantity": 1,
            "price_unit": price,
            "tax_ids": [Command.set(tax.ids)],
            "l10n_do_ecf_rcv_line_key": key,
            **self.kind_values(kind),
        }

    def totals_withholding(self):
        totals = self.root.find("Encabezado/Totales")
        itbis = _float(totals, "TotalITBISRetenido")
        isr = _float(totals, "TotalISRRetencion")
        if itbis is not None or isr is not None:
            self.withholding_declared = True
            self.withholding_itbis = itbis or self.withholding_itbis
            self.withholding_isr = isr or self.withholding_isr
        if self.withholding_declared:
            self.reason(
                "withholding_declared",
                self.env._(
                    "The supplier declares withholdings: ITBIS %(itbis)s, ISR "
                    "%(isr)s. Add the withholding taxes yourself.",
                    itbis=self.withholding_itbis,
                    isr=self.withholding_isr,
                ),
            )

    # ------------------------------------------------------------------
    # References (R44)
    # ------------------------------------------------------------------

    def reference_values(self, type_code):
        record = self.record
        reference = self.root.find("InformacionReferencia")
        code = text(reference, "CodigoModificacion") if reference is not None else ""
        values = {}
        if type_code not in ("33", "34"):
            return values
        ncf = text(reference, "NCFModificado") if reference is not None else ""
        rnc = (
            text(reference, "RNCOtroContribuyente") if reference is not None else ""
        ) or record.supplier_rnc
        origin = (
            self.env["l10n_do_ecf.received"]
            .search(
                [
                    ("company_id", "=", self.company.id),
                    ("supplier_rnc", "=", rnc),
                    ("encf", "=", ncf),
                    ("bill_id", "!=", False),
                ],
                order="id desc",
                limit=1,
            )
            .bill_id
        )
        if origin:
            field = "reversed_entry_id" if type_code == "34" else "debit_origin_id"
            values[field] = origin.id
        else:
            self.reason(
                "reference_not_found",
                self.env._("No bill of a received e-CF %s was found.", ncf or "-"),
            )
        if type_code == "34" and code == "2":
            self.reason(
                "text_correction",
                self.env._(
                    "This credit note only corrects texts (code 2); decide whether "
                    "to keep it."
                ),
            )
        return values


class L10nDoEcfReceivedBill(models.AbstractModel):
    """Methods of the received e-CF for draft bills."""

    _name = "l10n_do_ecf.received.bill.mixin"
    _description = "Received e-CF: draft bills"

    def _create_bill_isolated(self):
        """R33: the scheduled action makes one attempt; Retry and Create bill
        make the others."""
        self.sudo().bill_attempted = True
        self._create_bill()

    def action_create_bill(self):
        """R33 (Retry), R52 (Create bill again after the bill was deleted)."""
        for record in self.sudo():
            if record.receipt_state == "received" and not record.bill_id:
                record._create_bill()

    def _create_bill(self):
        """R33: one draft bill per received e-CF, built in a savepoint: on any
        error no partial bill remains."""
        self.ensure_one()
        if self.bill_id or self.bill_state == "not_applicable":
            return self.bill_id
        try:
            with self.env.cr.savepoint():
                self._build_bill()
        except Exception as error:
            _logger.info("Bill of received e-CF %s failed", self.encf, exc_info=True)
            self.sudo().write(
                {
                    "bill_state": "failed",
                    "bill_error": f"{type(error).__name__}: {error}",
                }
            )
        return self.bill_id

    def _build_bill(self):
        self.ensure_one()
        root = self._xml_root()
        if text(root, "InformacionReferencia/CodigoModificacion") == REPLACEMENT_CODE:
            return self._replacement_without_bill(root)
        company = self.company_id
        builder = BillBuilder(self, root)
        builder.match_supplier()
        lines = builder.item_lines() + builder.adjustment_lines()
        builder.totals_withholding()
        values = {
            "move_type": "in_refund" if self.ecf_type == "34" else "in_invoice",
            "company_id": company.id,
            "journal_id": company.l10n_do_ecf_rcv_journal_id.id,
            "partner_id": builder.partner.id,
            "ref": self.encf,
            "invoice_date": self.issue_date,
            "currency_id": builder.currency.id,
            "narration": text(root, "Encabezado/IdDoc/TerminoPago") or False,
            "l10n_do_ecf_rcv_received_id": self.id,
            "invoice_line_ids": [Command.create(line) for line in lines],
            **builder.reference_values(self.ecf_type),
            **self._606_values(root),
        }
        due = text(root, "Encabezado/IdDoc/FechaLimitePago")
        if due:
            values["invoice_payment_term_id"] = False
            values["invoice_date_due"] = fields.Date.to_date(
                "-".join(reversed(due.split("-")))
            )
        if builder.foreign:
            values["invoice_currency_rate"] = 1 / builder.exchange_rate
        move = (
            self.env["account.move"]
            .with_company(company)
            .with_context(
                default_move_type=values["move_type"],
                l10n_do_ecf_rcv_no_recheck=True,
            )
            .create(values)
        )
        self._attach_to_bill(move, main=True)
        self.write(
            {
                "bill_id": move.id,
                "bill_state": "created",
                "bill_error": False,
                "withholding_itbis": builder.withholding_itbis,
                "withholding_isr": builder.withholding_isr,
                **self._reference_fields(root),
            }
        )
        for code, message, line_number, check_key in builder.reasons:
            self._add_reason(code, message, line_number, move, check_key)
        totals = self._totals_message(move, root)
        if totals:
            self._add_reason("totals_mismatch", totals, 0, move)
        if self.reason_ids.filtered("is_open"):
            self._schedule_review(
                self.env._("The bill of e-CF %s needs review.", self.encf)
            )
        return move

    def _606_values(self, root):
        """R65.1: the fiscal number is the e-NCF; for notes (33, 34) the modified
        fiscal number is NCFModificado, found or not by R44. The expense type is
        computed by the 606 module, with this module's fallback (R65.2)."""
        values = {"l10n_do_dgii_fiscal_number": self.encf}
        if self.ecf_type in ("33", "34"):
            modified = text(root, "InformacionReferencia/NCFModificado")
            if modified:
                values["l10n_do_dgii_modified_fiscal_number"] = modified
        return values

    def _reference_fields(self, root):
        return {
            "modified_ncf": text(root, "InformacionReferencia/NCFModificado") or False,
            "modification_code": text(root, "InformacionReferencia/CodigoModificacion")
            or False,
            "modification_reason": text(root, "InformacionReferencia/RazonModificacion")
            or False,
        }

    def _attach_to_bill(self, move, main=False):
        """R51: the exact bytes received, as the bill's main attachment."""
        self.ensure_one()
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": self.filename,
                    "raw": self._xml_bytes(),
                    "mimetype": "application/xml",
                    "res_model": "account.move",
                    "res_id": move.id,
                    "company_id": self.company_id.id,
                }
            )
        )
        if main:
            move.sudo().message_main_attachment_id = attachment
        return attachment

    def _totals_message(self, move, root=None):
        """R45: the bill against the document's own totals, figure by figure,
        within 0.01 per Item line; a message listing every figure that differs,
        else None."""
        self.ensure_one()
        root = root if root is not None else self._xml_root()
        totals = root.find("Encabezado/Totales")
        other = root.find("Encabezado/OtraMoneda")
        foreign = move.currency_id != self.company_id.currency_id and (
            other is not None
        )
        source = other if foreign else totals
        figures = self._bill_figures(move)

        def document(dop_name, foreign_name):
            return _float(source, foreign_name if foreign else dop_name) or 0.0

        rows = [
            (name, figures[key], document(name, foreign_name))
            for name, foreign_name, key in TOTAL_FIGURES
        ]
        rows.append(
            (
                "MontoGravadoTotal + MontoExento",
                move.amount_untaxed,
                document("MontoGravadoTotal", "MontoGravadoTotalOtraMoneda")
                + document("MontoExento", "MontoExentoOtraMoneda"),
            )
        )
        rows.append(
            (
                "MontoTotal",
                move.amount_total,
                document("MontoTotal", "MontoTotalOtraMoneda"),
            )
        )
        tolerance = 0.01 * max(len(root.findall("DetallesItems/Item")), 1) + 1e-9
        differences = [
            self.env._(
                "%(figure)s (bill %(bill).2f, document %(document).2f)",
                figure=name,
                bill=bill,
                document=value,
            )
            for name, bill, value in rows
            if abs(bill - value) > tolerance
        ]
        if not differences:
            return None
        return self.env._(
            "The bill's amounts differ from the document's: %s.",
            "; ".join(differences),
        )

    @staticmethod
    def _bill_figures(move):
        """R45: the bill's untaxed and tax amounts per billing indicator (issuer
        R77) of the ITBIS tax, in the bill's currency."""
        figures = {(kind, k): 0.0 for kind in ("untaxed", "tax") for k in "1234"}
        for line in move.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        ):
            itbis = line.tax_ids.filtered(
                lambda t: t.l10n_do_ecf_billing_indicator
                and not t.l10n_do_ecf_additional_tax_code
            )[:1]
            key = ("untaxed", itbis.l10n_do_ecf_billing_indicator)
            if key in figures:
                figures[key] += line.price_subtotal
        for line in move.line_ids.filtered("tax_line_id"):
            tax = line.tax_line_id
            if tax.l10n_do_ecf_additional_tax_code:
                continue
            key = ("tax", tax.l10n_do_ecf_billing_indicator)
            if key in figures:
                figures[key] += line.amount_currency * move.direction_sign
        return figures

    def _replacement_without_bill(self, root):
        """R46: a replacement of a contingency NCF gets no bill; its XML goes to
        the bill of the replaced NCF when there is one."""
        ncf = text(root, "InformacionReferencia/NCFModificado")
        self.write(
            {
                "bill_state": "not_applicable",
                "bill_note": self.env._(
                    "Replaces the NCF %s issued during the supplier's contingency; "
                    "DGII says the paper document stays the cost support, so no "
                    "bill is created.",
                    ncf,
                ),
                **self._reference_fields(root),
            }
        )
        builder = BillBuilder(self, root)
        partners = builder.supplier_candidates(self.supplier_rnc).commercial_partner_id
        if not ncf or not partners:
            return False
        bill = self.env["account.move"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("move_type", "in", ("in_invoice", "in_refund")),
                ("ref", "=", ncf),
                ("commercial_partner_id", "in", partners.ids),
            ],
            limit=1,
        )
        if bill:
            self._attach_to_bill(bill)
        return False
