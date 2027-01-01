# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class AccountCryptoPolicy(models.Model):
    """R13: with the two-person rule on, confirming a policy version needs a
    second approver."""

    _name = "account.crypto.policy"
    _inherit = ["account.crypto.policy", "account.crypto.protected.mixin"]

    def _crypto_protected_change(self, action):
        if (
            action == "confirm"
            and self.company_id.crypto_two_person
            and not self.env.context.get("crypto_change_apply")
        ):
            request = self.env["account.crypto.change.request"]._crypto_request(
                self, {}, operation="confirm_policy"
            )
            return request._crypto_pending_notification()
        return super()._crypto_protected_change(action)
