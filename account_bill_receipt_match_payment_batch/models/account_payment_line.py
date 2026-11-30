# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models
from odoo.exceptions import ValidationError


class AccountPaymentLine(models.Model):
    _inherit = "account.payment.line"

    @api.constrains("move_line_id")
    def _check_receipt_hold(self):
        """R48: a payment line cannot point at a bill on receipt hold."""
        held = self.move_line_id.move_id.filtered(
            lambda move: move.receipt_check_state == "hold"
        )
        if held:
            raise ValidationError(
                self.env._(
                    "These vendor bills charge more than has been received and are "
                    "on payment hold, so they cannot be added to a payment order: %s.",
                    ", ".join(held.mapped("display_name")),
                )
            )
