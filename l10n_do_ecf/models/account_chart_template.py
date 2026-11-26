from odoo import models

from odoo.addons.account.models.chart_template import template

# R77: presets for l10n_do taxes whose meaning is clear from the template.
ITBIS_INDICATORS = {
    "tax_18_sale": "1",
    "tax_0_sale": "4",
    "tax_18_purch": "1",
    "tax_18_purch_serv": "1",
    "tax_18_importation": "1",
    "tax_18_property_cost": "1",
    "tax_18_serv_cost": "1",
    "tax_16_purch": "2",
    "tax_0_purch": "4",
}
ADDITIONAL_CODES = {
    "tax_tip_sale": "001",
    "tax_tip_purch": "001",
    "tax_2_telco": "002",
    "tax_10_telco": "004",
}
WITHHOLDINGS = {
    "ret_100_tax_security": "itbis",
    "ret_100_tax_nonprofit": "itbis",
    "ret_100_tax_person": "itbis",
    "ret_30_tax_moral": "itbis",
    "ret_30_tax_freelance": "itbis",
    "ret_75_tax_nonformal": "itbis",
    "ret_100_tax_nonformal": "itbis",
    "ret_15_income_person": "isr",
    "ret_15_income_rent": "isr",
    "ret_10_income_dividend": "isr",
    "ret_3_income_person": "isr",
    "ret_2_income_transfer": "isr",
    "ret_3_income_article_70": "isr",
    "ret_27_income_remittance": "isr",
    "ret_15_income_foreign_royalties_technology": "isr",
    "ret_5_income_gov": "isr",
}


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    @template("do", "account.tax")
    def _get_do_ecf_account_tax(self):
        data = {}
        for xmlid, indicator in ITBIS_INDICATORS.items():
            data.setdefault(xmlid, {})["l10n_do_ecf_billing_indicator"] = indicator
        for xmlid, code in ADDITIONAL_CODES.items():
            data.setdefault(xmlid, {})["l10n_do_ecf_additional_tax_code"] = code
        for xmlid, kind in WITHHOLDINGS.items():
            data.setdefault(xmlid, {})["l10n_do_ecf_withholding_kind"] = kind
        return data
