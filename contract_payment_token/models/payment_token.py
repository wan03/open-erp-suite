# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class PaymentToken(models.Model):
    _inherit = "payment.token"

    def get_linked_records_info(self):
        """R21: list the contracts that charge this token."""
        res = super().get_linked_records_info()
        self.check_access("read")
        internal = self.env.user._is_internal()
        contracts = (
            self.env["contract.contract"]
            .sudo()
            .search([("payment_token_id", "=", self.id)])
        )
        for contract in contracts:
            res.append(
                {
                    "description": self.env._("Contract"),
                    "id": contract.id,
                    "name": contract.name,
                    "url": f"/odoo/contract.contract/{contract.id}"
                    if internal
                    else contract.access_url,
                }
            )
        return res
