"""Draft vendor bills from received e-CF (spec R33-R47, R51, R52)."""

import logging

from odoo import Command, fields, models
from odoo.tools import SQL, float_round

from odoo.addons.l10n_do_ecf.const import ITBIS_RATES, SUPPORTED_ADDITIONAL_TAX_CODES

from ..const import DGII_TO_ISO_CURRENCY
from ..tools.xmlcheck import text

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

    def _company_products(self, products):
        return products.filtered(
            lambda p: p.active
            and p.purchase_ok
            and p.company_id in (self.company, self.env["res.company"])
        )

    def product(self, item):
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
                    ).product_tmpl_id.product_variant_ids
                )
                if len(products) == 1:
                    return products
            for field in ("barcode", "default_code"):
                products = self._company_products(Product.search([(field, "=", code)]))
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
            self.reason(
                "non_billable_lines",
                self.env._("The document has non-billable lines."),
            )
            return {
                "display_type": "line_note",
                "name": self.env._(
                    "%(label)s (not billable: %(amount)s)",
                    label=label,
                    amount=text(item, "MontoItem"),
                ),
                "l10n_do_ecf_rcv_line_key": line_key,
            }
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
        kind = text(item, "IndicadorBienoServicio")
        taxes = self.itbis_tax(
            indicator,
            kind if kind in ("1", "2") else "any",
            line_key,
            number,
            self.env._("line %s", number),
        )
        taxes |= self.additional_taxes(item, line_key, number)
        values["tax_ids"] = [Command.set(taxes.ids)]
        product = self.product(item)
        if product:
            values["product_id"] = product.id
        uom = self.uom(item)
        if uom:
            values["product_uom_id"] = uom.id
        return values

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
        """R43: global discounts (D) and surcharges (R)."""
        lines = []
        for entry in self.root.findall("DescuentosORecargos/DescuentoORecargo"):
            number = int(text(entry, "NumeroLinea") or 0)
            line_key = f"adjustment:{number}"
            is_discount = text(entry, "TipoAjuste") == "D"
            label = text(entry, "DescripcionDescuentooRecargo") or (
                "Descuento" if is_discount else "Recargo"
            )
            indicator = text(entry, "IndicadorFacturacionDescuentooRecargo")
            amount = (
                self.amount(
                    entry, "MontoDescuentooRecargo", "MontoDescuentooRecargoOtraMoneda"
                )
                or 0.0
            )
            if text(entry, "IndicadorNorma1007") == "1":
                self.reason(
                    "special_discount",
                    self.env._(
                        "Adjustment %s is a special discount (Norma 10-07).", number
                    ),
                )
            values = {
                "name": label,
                "quantity": 1,
                "price_unit": (-1 if is_discount else 1)
                * self.net_price(amount, indicator),
                "l10n_do_ecf_rcv_line_key": line_key,
            }
            taxes = self.env["account.tax"]
            if indicator and indicator != "0":
                taxes = self.itbis_tax(
                    indicator,
                    "any",
                    line_key,
                    0,
                    self.env._("adjustment %s", number),
                )
            values["tax_ids"] = [Command.set(taxes.ids)]
            lines.append(values)
        return lines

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
        """R45: the bill's untaxed amount and total against the document's, within
        0.01 per Item line; a message when they differ, else None."""
        self.ensure_one()
        root = root if root is not None else self._xml_root()
        totals = root.find("Encabezado/Totales")
        other = root.find("Encabezado/OtraMoneda")
        foreign = move.currency_id != self.company_id.currency_id and (
            other is not None
        )
        if foreign:
            untaxed = (_float(other, "MontoGravadoTotalOtraMoneda") or 0.0) + (
                _float(other, "MontoExentoOtraMoneda") or 0.0
            )
            total = _float(other, "MontoTotalOtraMoneda") or 0.0
        else:
            untaxed = (_float(totals, "MontoGravadoTotal") or 0.0) + (
                _float(totals, "MontoExento") or 0.0
            )
            total = _float(totals, "MontoTotal") or 0.0
        tolerance = 0.01 * max(len(root.findall("DetallesItems/Item")), 1) + 1e-9
        if (
            abs(move.amount_untaxed - untaxed) <= tolerance
            and abs(move.amount_total - total) <= tolerance
        ):
            return None
        return self.env._(
            "The bill's amounts (untaxed %(bill_untaxed).2f, total %(bill_total).2f) "
            "differ from the document's (untaxed %(untaxed).2f, total %(total).2f).",
            bill_untaxed=move.amount_untaxed,
            bill_total=move.amount_total,
            untaxed=untaxed,
            total=total,
        )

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
