from odoo import api, fields, models

from ..const import ISR_TYPES, ITBIS_TREATMENTS, TAX_CATEGORIES, TAX_PRESETS

ISC_CODES = ("003", "004") + tuple(f"{code:03d}" for code in range(6, 40))


class AccountTax(models.Model):
    _inherit = "account.tax"

    # R28, R29
    l10n_do_dgii_category = fields.Selection(
        TAX_CATEGORIES,
        string="DGII category",
        compute="_compute_l10n_do_dgii_category",
        store=True,
        readonly=False,
        help="Field of DGII's 606 and 607 formats that receives this tax's amounts.",
    )
    # R30
    l10n_do_dgii_itbis_treatment = fields.Selection(
        ITBIS_TREATMENTS,
        string="ITBIS treatment",
        default="deductible",
        help="How the company takes this ITBIS in the 606 format.",
    )
    # R31
    l10n_do_dgii_isr_type = fields.Selection(
        ISR_TYPES,
        string="ISR withholding type",
        help="DGII's code for this ISR withholding in the 606 format.",
    )

    @api.depends(
        "l10n_do_ecf_withholding_kind",
        "l10n_do_ecf_additional_tax_code",
        "l10n_do_ecf_billing_indicator",
    )
    def _compute_l10n_do_dgii_category(self):
        """R29: default from the e-CF attributes; never overwrite a set value."""
        for tax in self:
            if tax.l10n_do_dgii_category:
                continue
            tax.l10n_do_dgii_category = tax._l10n_do_dgii_category_from_ecf()

    def _l10n_do_dgii_category_from_ecf(self):
        self.ensure_one()
        if self.amount_type == "group":
            return False
        if self.l10n_do_ecf_withholding_kind == "itbis":
            return "itbis_withholding"
        if self.l10n_do_ecf_withholding_kind == "isr":
            return "isr_withholding"
        code = self.l10n_do_ecf_additional_tax_code
        if code == "001":
            return "legal_tip"
        if code in ISC_CODES:
            return "isc"
        if code in ("002", "005"):
            return "other"
        if self.l10n_do_ecf_billing_indicator in ("1", "2", "3", "4"):
            return "itbis"
        return False

    @api.model
    def _l10n_do_dgii_apply_presets(self, company):
        """Appendix C, for a company whose l10n_do chart is already loaded."""
        template = self.env["account.chart.template"].with_company(company)
        for xmlid, values in TAX_PRESETS.items():
            tax = template.ref(xmlid, raise_if_not_found=False)
            if tax:
                tax.write(values)
