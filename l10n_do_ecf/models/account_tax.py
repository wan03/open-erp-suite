from odoo import fields, models

from ..const import ADDITIONAL_TAX_CODES, BILLING_INDICATORS, WITHHOLDING_KINDS


class AccountTax(models.Model):
    _inherit = "account.tax"

    # R77
    l10n_do_ecf_billing_indicator = fields.Selection(
        selection=BILLING_INDICATORS,
        string="e-CF billing indicator",
        help="DGII's IndicadorFacturacion for lines carrying this ITBIS tax.",
    )
    l10n_do_ecf_additional_tax_code = fields.Selection(
        selection=ADDITIONAL_TAX_CODES,
        string="e-CF additional tax code",
        help="DGII's code (Tabla I) for an additional tax such as the legal tip.",
    )
    l10n_do_ecf_withholding_kind = fields.Selection(
        selection=WITHHOLDING_KINDS,
        string="e-CF withholding",
        help="Whether this tax is an ITBIS or ISR withholding for e-CF.",
    )
