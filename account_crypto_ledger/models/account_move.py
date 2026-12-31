# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    crypto_can_pay = fields.Boolean(compute="_compute_crypto_can_pay")
    crypto_can_refund = fields.Boolean(compute="_compute_crypto_can_pay")

    def _compute_crypto_can_pay(self):
        for move in self:
            open_due = (
                move.state == "posted"
                and move.payment_state not in ("paid", "in_payment", "reversed")
                and not move.currency_id.is_zero(move.amount_residual)
            )
            move.crypto_can_pay = open_due and move.move_type == "in_invoice"
            move.crypto_can_refund = open_due and move.move_type == "out_refund"

    def _crypto_open_pay_wizard(self, mode):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Pay with crypto assets")
            if mode == "pay"
            else self.env._("Refund in crypto assets"),
            "res_model": "account.crypto.pay.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_invoice_id": self.id, "default_mode": mode},
        }

    def action_crypto_pay(self):
        """R36: pay a vendor bill with crypto assets."""
        return self._crypto_open_pay_wizard("pay")

    def action_crypto_refund(self):
        """R37: refund a customer credit note in crypto assets."""
        return self._crypto_open_pay_wizard("refund")
