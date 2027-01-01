# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    def _update_state(self, allowed_states, target_state, state_message):
        """R124: the payments of an invoice decide the outcome of its link
        attempt."""
        txs = super()._update_state(allowed_states, target_state, state_message)
        if txs:
            self.env["contract.charge.attempt"]._link_follow_transactions(txs)
        return txs
