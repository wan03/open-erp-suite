# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    def _charge_pending_attempts(self):
        return (
            self.env["contract.charge.attempt"]
            .sudo()
            .search([("transaction_id", "in", self.ids), ("outcome", "=", "pending")])
        )

    def _update_state(self, allowed_states, target_state, state_message):
        """R28 pending: a later refusal of the provider declines the attempt,
        counted from the time of that report."""
        txs = super()._update_state(allowed_states, target_state, state_message)
        if target_state in ("error", "cancel") and txs:
            txs._charge_pending_attempts()._charge_follow_transaction()
        return txs

    def _post_process(self):
        """R28 pending: a later confirmation makes the attempt paid once the
        transaction is post-processed."""
        res = super()._post_process()
        self._charge_pending_attempts()._charge_follow_transaction()
        return res
