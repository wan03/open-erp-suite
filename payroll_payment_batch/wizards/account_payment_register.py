# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.exceptions import UserError


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def _payroll_check_items(self):
        """R22, P-E3: no other payment for a net-pay item that a live payroll
        order includes."""
        items = self.line_ids.sudo().filtered("payroll_payslip_id")
        items._payroll_lock()
        lines = items._payroll_live_lines()
        if lines:
            raise UserError(
                self.env._(
                    "This net pay is in payroll payment order %(order)s. Pay it from "
                    "that order or remove it from the order before registering "
                    "another payment.",
                    order=", ".join(lines.order_id.mapped("name")),
                )
            )

    def _create_payments(self):
        self._payroll_check_items()
        return super()._create_payments()
