import copy

from odoo import models

from odoo.addons.account.models.chart_template import template

from ..const import TAX_PRESETS


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    @template("do", "account.tax")
    def _get_do_dgii_account_tax(self):
        """Appendix C: presets for l10n_do's taxes when the chart is loaded."""
        return copy.deepcopy(TAX_PRESETS)

    def _post_load_data(self, template_code, company, template_data):
        """Issue #163: the outstanding accounts are created after the chart's
        journals, so their payment method lines get them here."""
        res = super()._post_load_data(template_code, company, template_data)
        if template_code == "do":
            self.env["account.journal"]._l10n_do_dgii_set_outstanding_accounts(
                company or self.env.company
            )
        return res
