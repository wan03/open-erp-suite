from odoo import api, models


class AccountMoveSend(models.AbstractModel):
    _inherit = "account.move.send"

    @api.model
    def _get_invoice_extra_attachments(self, move):
        # EXTENDS account (R88): the signed full e-CF goes with the PDF.
        attachments = super()._get_invoice_extra_attachments(move)
        if move._l10n_do_ecf_is_required():
            attachments |= move._get_invoice_extra_attachments_ecf()
        return attachments
