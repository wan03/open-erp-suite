from odoo import api, fields, models


class L10nDoBillSettings(models.TransientModel):
    _inherit = "l10n_do_bill.settings"

    # R2.2
    qr_enabled = fields.Boolean(string="Read the QR code of printed e-CF")

    @api.model
    def _l10n_do_bill_fields(self):
        return dict(
            super()._l10n_do_bill_fields(), qr_enabled="l10n_do_bill_qr_enabled"
        )
