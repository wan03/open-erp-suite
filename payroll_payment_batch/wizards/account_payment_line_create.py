# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models
from odoo.fields import Domain


class AccountPaymentLineCreate(models.TransientModel):
    _inherit = "account.payment.line.create"

    def _prepare_move_line_domain(self):
        """R10: OCA's wizard proposes net-pay items only to payroll orders, and
        only net-pay items to them."""
        domain = super()._prepare_move_line_domain()
        if self.order_id.payroll_order:
            return domain & Domain("payroll_payslip_id", "!=", False)
        return domain & Domain("payroll_payslip_id", "=", False)
