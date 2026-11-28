from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R89
    l10n_do_dgii_consumer_threshold = fields.Monetary(
        related="company_id.l10n_do_dgii_consumer_threshold",
        readonly=False,
        currency_field="currency_id",
    )
