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
