# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from .common import amount_text

LIVE_STATES = ("draft", "open", "generated")


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    payroll_payslip_id = fields.Many2one(
        "hr.payslip",
        string="Payslip of the net pay",
        readonly=True,
        copy=False,
        index="btree_not_null",
        help="Set on the journal item that holds the net pay of this payslip: "
        "the amount owed to the employee.",
    )

    # Net-pay items (R7, R19) -------------------------------------------------------

    def _payroll_residual(self):
        """What is still owed on this net-pay item, as a positive amount."""
        self.ensure_one()
        return abs(self.sudo().amount_residual)

    def _payroll_live_lines(self):
        """The payment lines of live payroll orders that pay these items."""
        return (
            self.env["account.payment.line"]
            .sudo()
            .search(
                [
                    ("move_line_id", "in", self.ids),
                    ("order_id.state", "in", LIVE_STATES),
                ]
            )
        )

    def _payroll_holds(self):
        """R24: the held amounts of these items that are not resolved."""
        return (
            self.env["payroll.payment.hold"]
            .sudo()
            .search([("move_line_id", "in", self.ids), ("state", "=", "held")])
        )

    def _payroll_held_amount(self):
        """R24: what held amounts keep aside on this item."""
        self.ensure_one()
        return self.company_id.currency_id.round(
            sum(self._payroll_holds().mapped("amount"))
        )

    def _payroll_available(self):
        """R19: residual, minus live orders, minus held amounts."""
        self.ensure_one()
        currency = self.company_id.currency_id
        in_orders = sum(self._payroll_live_lines().mapped("amount_currency"))
        return currency.round(
            self._payroll_residual() - in_orders - self._payroll_held_amount()
        )

    def _payroll_lock(self):
        """Serialise every change that commits these net-pay items (R19).

        The rows are updated, not only locked: under the REPEATABLE READ isolation
        of the database, a second transaction that took its snapshot before the
        first one committed then fails with a serialisation error instead of
        working on a stale view of the orders, and the request is retried."""
        if not self:
            return
        self.env.cr.execute(
            SQL(
                "UPDATE account_move_line SET payroll_payslip_id = payroll_payslip_id "
                "WHERE id IN %s",
                tuple(self.ids),
            )
        )

    def _payroll_check_commitment(self, extra_lines=None):
        """R19, P-E1: for each net-pay item, what live orders include plus what is
        held never exceeds its residual. ``extra_lines`` are payment lines about
        to become live again (an order put back to draft)."""
        self.env["account.payment.line"].flush_model()
        self.env["payroll.payment.hold"].flush_model()
        extra_lines = (extra_lines or self.env["account.payment.line"]).sudo()
        for item in self.sudo():
            if not item.payroll_payslip_id:
                continue
            currency = item.company_id.currency_id
            lines = item._payroll_live_lines() | extra_lines.filtered(
                lambda line, item=item: line.move_line_id == item
            )
            in_orders = sum(lines.mapped("amount_currency"))
            held = item._payroll_held_amount()
            residual = item._payroll_residual()
            if currency.compare_amounts(in_orders + held, residual) > 0:
                slip = item.payroll_payslip_id
                raise UserError(
                    self.env._(
                        "The net pay of payslip %(number)s of %(employee)s is "
                        "already committed: %(available)s remain to be paid and "
                        "the orders %(orders)s already include %(in_orders)s.",
                        number=slip.number or slip.name,
                        employee=slip.employee_id.name,
                        available=amount_text(self.env, residual - held, currency),
                        orders=", ".join(lines.order_id.mapped("name")),
                        in_orders=amount_text(self.env, in_orders, currency),
                    )
                )

    # Supplier orders (R10)

    def _prepare_payment_line_vals(self, payment_order):
        vals = super()._prepare_payment_line_vals(payment_order)
        slip = self.sudo().payroll_payslip_id
        if slip:
            vals["payroll_payslip_id"] = slip.id
            accounts = slip._payroll_salary_accounts()
            if accounts:
                vals["partner_bank_id"] = accounts[0].id
        return vals
