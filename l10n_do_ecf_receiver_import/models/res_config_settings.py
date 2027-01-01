from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R2, R3
    l10n_do_ecf_imp_enabled = fields.Boolean(
        related="company_id.l10n_do_ecf_imp_enabled", readonly=False
    )
    l10n_do_ecf_imp_daily_limit = fields.Integer(
        related="company_id.l10n_do_ecf_imp_daily_limit", readonly=False
    )

    def action_l10n_do_ecf_imp_settings(self):
        return self.env["l10n_do_ecf.import.settings"]._action_open()
