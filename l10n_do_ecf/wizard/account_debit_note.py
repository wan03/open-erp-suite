from odoo import models


class AccountDebitNote(models.TransientModel):
    _inherit = "account.debit.note"

    def _prepare_default_values(self, move):
        # EXTENDS account_debit_note (R36)
        values = super()._prepare_default_values(move)
        if self.reason and move.company_id._l10n_do_ecf_is_active():
            values["l10n_do_ecf_modification_reason"] = self.reason[:90]
        return values
