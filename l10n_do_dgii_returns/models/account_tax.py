from odoo import api, fields, models

from odoo.addons.l10n_do_dgii_formats.models.res_partner import check_manager_fields

from ..const import (
    CONCEPT_BY_ISR_TYPE,
    IR17_CONCEPTS,
    PURCHASE_COLUMNS,
    PURCHASE_ROWS,
    SALES_CLASS_BY_PERCENT,
    SALES_CLASSES,
    TAX_PRESETS,
    TREATY_COUNTRIES,
    TREATY_INCOME_SELECTION,
    WITHHOLDING_BOXES,
)

# R28: attributes only accounting managers may change.
RETURN_FIELDS = [
    "l10n_do_dgii_it1_sales_class",
    "l10n_do_dgii_it1_purchase_column",
    "l10n_do_dgii_it1_purchase_row",
    "l10n_do_dgii_it1_withholding_box",
    "l10n_do_dgii_ir17_concept",
    "l10n_do_dgii_treaty_country",
    "l10n_do_dgii_treaty_income_type",
]


class AccountTax(models.Model):
    _inherit = "account.tax"

    # R23
    l10n_do_dgii_it1_sales_class = fields.Selection(
        SALES_CLASSES,
        string="IT-1 sales class",
        compute="_compute_l10n_do_dgii_it1_sales_class",
        store=True,
        readonly=False,
        help="IT-1 box that receives the sales carrying this ITBIS.",
    )
    # R24
    l10n_do_dgii_it1_purchase_column = fields.Selection(
        PURCHASE_COLUMNS,
        string="IT-1 purchase column",
        compute="_compute_l10n_do_dgii_it1_purchase_column",
        store=True,
        readonly=False,
        help="Column of Anexo A section IX that receives this ITBIS paid.",
    )
    # R25
    l10n_do_dgii_it1_purchase_row = fields.Selection(
        PURCHASE_ROWS,
        string="IT-1 purchase row",
        help="Row of Anexo A section IX: the reason why ITBIS carried to cost is "
        "not deductible, or the destination of deductible ITBIS. Empty: 'other' "
        "for ITBIS carried to cost, the company's default destination for "
        "deductible ITBIS.",
    )
    # R26
    l10n_do_dgii_it1_withholding_box = fields.Selection(
        WITHHOLDING_BOXES,
        string="IT-1 withholding box",
        help="Box of IT-1 section A that receives the base of this withholding.",
    )
    # R27
    l10n_do_dgii_ir17_concept = fields.Selection(
        IR17_CONCEPTS,
        string="IR-17 concept",
        compute="_compute_l10n_do_dgii_ir17_concept",
        store=True,
        readonly=False,
        help="IR-17 line of this ISR withholding, or a treaty withholding for "
        "the R9C annex.",
    )
    l10n_do_dgii_treaty_country = fields.Selection(
        TREATY_COUNTRIES, string="Treaty country"
    )
    l10n_do_dgii_treaty_income_type = fields.Selection(
        TREATY_INCOME_SELECTION, string="Treaty income type"
    )

    @api.depends("amount", "amount_type", "type_tax_use", "l10n_do_dgii_category")
    def _compute_l10n_do_dgii_it1_sales_class(self):
        """R23: default from the percentage; never overwrite a set value."""
        for tax in self:
            if tax.l10n_do_dgii_it1_sales_class:
                continue
            if (
                tax.type_tax_use == "sale"
                and tax.amount_type == "percent"
                and tax.l10n_do_dgii_category == "itbis"
            ):
                tax.l10n_do_dgii_it1_sales_class = SALES_CLASS_BY_PERCENT.get(
                    round(tax.amount, 4), False
                )

    @api.depends("type_tax_use", "l10n_do_dgii_category")
    def _compute_l10n_do_dgii_it1_purchase_column(self):
        """R24: default goods."""
        for tax in self:
            if tax.l10n_do_dgii_it1_purchase_column:
                continue
            if tax.type_tax_use == "purchase" and tax.l10n_do_dgii_category == "itbis":
                tax.l10n_do_dgii_it1_purchase_column = "goods"

    @api.depends("l10n_do_dgii_isr_type", "l10n_do_dgii_category")
    def _compute_l10n_do_dgii_ir17_concept(self):
        """R27: default from the 606 ISR withholding type."""
        for tax in self:
            if tax.l10n_do_dgii_ir17_concept:
                continue
            if tax.l10n_do_dgii_category == "isr_withholding":
                tax.l10n_do_dgii_ir17_concept = CONCEPT_BY_ISR_TYPE.get(
                    tax.l10n_do_dgii_isr_type, False
                )

    def write(self, vals):
        check_manager_fields(self, vals, RETURN_FIELDS)
        return super().write(vals)

    @api.model
    def _l10n_do_dgii_returns_apply_presets(self, company):
        """R70, Appendix C: preset the empty attributes of a company's l10n_do
        taxes; values already set are kept."""
        template = self.env["account.chart.template"].with_company(company)
        for xmlid, values in TAX_PRESETS.items():
            tax = template.ref(xmlid, raise_if_not_found=False)
            if not tax:
                continue
            missing = {name: value for name, value in values.items() if not tax[name]}
            if missing:
                tax.write(missing)
