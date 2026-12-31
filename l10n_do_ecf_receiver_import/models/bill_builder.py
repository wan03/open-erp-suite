"""The receiver's bill building with the differences of section E (R28, R32,
R37): the entry's journal, ITBIS carried to cost for consumer invoices, and
references to bills entered by hand."""

from odoo.addons.l10n_do_ecf_receiver.models.l10n_do_ecf_received_bill import (
    GOODS,
    INDICATOR_NAMES,
    BillBuilder,
)
from odoo.addons.l10n_do_ecf_receiver.tools.xmlcheck import text

from ..const import COST_TAX_GOODS, COST_TAX_SERVICES, CONSUMER_PREFIXES


def type32_applies(type_code, modified_ncf):
    """R37, R29: consumer invoices, and notes on a consumer invoice (E32... or a
    series-B B02... NCF)."""
    if type_code == "32":
        return True
    return type_code in ("33", "34") and (modified_ncf or "")[:3].upper() in (
        CONSUMER_PREFIXES
    )


class ImportBillBuilder(BillBuilder):
    def __init__(self, record, root, journal):
        super().__init__(record, root)
        # R28.1: lines without a product use the bill's journal's account.
        self.default_account = journal.default_account_id
        modified = text(root, "InformacionReferencia/NCFModificado")
        self.type32 = (
            self.company.l10n_do_ecf_imp_type32
            if type32_applies(record.ecf_type, modified)
            else False
        )

    # ------------------------------------------------------------------
    # R37: ITBIS carried to cost
    # ------------------------------------------------------------------

    def itbis_tax(self, indicator, kind, line_key, line_number, label):
        if self.type32 != "cost" or indicator not in ("1", "2"):
            return super().itbis_tax(indicator, kind, line_key, line_number, label)
        if indicator == "1":
            xmlid = COST_TAX_GOODS if kind == GOODS else COST_TAX_SERVICES
            tax = (
                self.env["account.chart.template"]
                .with_company(self.company)
                .ref(xmlid, raise_if_not_found=False)
            )
            if tax:
                return tax
        # Indicator 2 has no "carried at cost" template (R37).
        self.reason(
            "tax_unmapped",
            self.env._(
                "No purchase tax carries %(indicator)s to cost for %(label)s.",
                indicator=INDICATOR_NAMES.get(indicator, indicator),
                label=label,
            ),
            line_number,
            f"{line_key}|itbis",
        )
        return self.env["account.tax"]

    # ------------------------------------------------------------------
    # R32: references of notes, extended to bills entered by hand
    # ------------------------------------------------------------------

    def reference_values(self, type_code):
        record = self.record
        reference = self.root.find("InformacionReferencia")
        values = {}
        if type_code not in ("33", "34"):
            return values
        code = text(reference, "CodigoModificacion") if reference is not None else ""
        ncf = text(reference, "NCFModificado") if reference is not None else ""
        rnc = (
            text(reference, "RNCOtroContribuyente") if reference is not None else ""
        ) or record.supplier_rnc
        # Receiver R44 first: bills built from received e-CF.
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
        if not origin and ncf:
            manual = self.env["account.move"]._l10n_do_ecf_imp_manual_bills(
                self.company, rnc, ncf
            )
            if len(manual) == 1:
                origin = manual
            elif manual:
                self.reason(
                    "reference_not_found",
                    self.env._(
                        "Several bills entered by hand have the fiscal number "
                        "%(ncf)s: %(bills)s.",
                        ncf=ncf,
                        bills=", ".join(manual.mapped("display_name")),
                    ),
                )
        if origin:
            field = "reversed_entry_id" if type_code == "34" else "debit_origin_id"
            values[field] = origin.id
        elif not any(r[0] == "reference_not_found" for r in self.reasons):
            self.reason(
                "reference_not_found",
                self.env._("No bill with the fiscal number %s was found.", ncf or "-"),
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
