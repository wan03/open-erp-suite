from odoo import models


class AccountMoveReversal(models.TransientModel):
    _inherit = "account.move.reversal"

    def _prepare_default_reversal(self, move):
        # EXTENDS account (R36: RazonModificacion from the wizard's reason)
        values = super()._prepare_default_reversal(move)
        if self.reason and move.company_id._l10n_do_ecf_is_active():
            values["l10n_do_ecf_modification_reason"] = self.reason[:90]
        return values
