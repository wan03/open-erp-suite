# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.exceptions import UserError


class AccountPaymentOrder(models.Model):
    _inherit = "account.payment.order"

    def draft2open(self):
        """R49: do not confirm an order that pays a bill now on receipt hold."""
        # As superuser: whoever confirms an order may not read its journal items (a
        # payroll officer, with payroll_payment_batch).
        held_lines = self.sudo().payment_line_ids.filtered(
            lambda line: line.move_line_id.move_id.receipt_check_state == "hold"
        )
        if held_lines:
            raise UserError(
                self.env._(
                    "These payment lines pay vendor bills that charge more than has "
                    "been received and are on payment hold. Remove them or wait for "
                    "the hold to end:\n%s",
                    "\n".join(
                        f"{line.name}: {line.move_line_id.move_id.display_name}"
                        for line in held_lines
                    ),
                )
            )
        return super().draft2open()
