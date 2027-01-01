# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models

CRYPTO_GROUPS = (
    "account_crypto_ledger.group_crypto_manager,"
    "account_crypto_ledger.group_crypto_accountant"
)


class AccountPayment(models.Model):
    _inherit = "account.payment"

    crypto_movement_count = fields.Integer(
        string="Crypto movements",
        compute="_compute_crypto_movement_count",
        groups=CRYPTO_GROUPS,
    )

    @api.depends("payment_transaction_id.crypto_movement_ids")
    def _compute_crypto_movement_count(self):
        for payment in self:
            payment.crypto_movement_count = len(
                payment.payment_transaction_id.crypto_movement_ids
            )

    def action_view_crypto_movements(self):
        """R48: the crypto movements of the payment's transaction."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account_crypto_ledger.account_crypto_movement_action"
        )
        action["domain"] = [
            ("payment_transaction_id", "=", self.payment_transaction_id.id)
        ]
        action["context"] = {"create": False}
        return action
