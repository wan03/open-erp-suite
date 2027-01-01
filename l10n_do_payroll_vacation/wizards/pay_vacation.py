# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R55: "Pagar vacaciones" on an approved vacation: an off-cycle payslip "Pago
de vacaciones", or a regular payslip whose period ends before the vacation."""

from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

PAYROLL_USER = "payroll.group_payroll_user"


class PayrollVacationPay(models.TransientModel):
    _name = "l10n_do.payroll.vacation.pay"
    _description = "Pay a vacation"

    leave_id = fields.Many2one("hr.leave", string="Vacation", required=True)
    employee_id = fields.Many2one(related="leave_id.employee_id")
    date_from = fields.Date(related="leave_id.request_date_from", string="First day")
    date_to = fields.Date(related="leave_id.request_date_to", string="Last day")
    number_of_days = fields.Float(related="leave_id.number_of_days", string="Days")
    method = fields.Selection(
        [
            ("offcycle", "Off-cycle payslip «Vacation pay»"),
            ("regular", "Add to a regular payslip"),
        ],
        string="Pay with",
        required=True,
        default="offcycle",
    )
    pay_date = fields.Date(
        compute="_compute_pay_date",
        store=True,
        readonly=False,
        help="By the day before the vacation starts (Labour Code art. 181).",
    )
    payslip_id = fields.Many2one(
        "hr.payslip",
        string="Regular payslip",
        domain="[('employee_id', '=', employee_id), ('state', 'in', ('draft', "
        "'verify')), ('l10n_do_payslip_kind', '=', 'regular'), "
        "('date_to', '<', date_from)]",
        help="A draft regular payslip of the employee whose period ends before "
        "the vacation starts.",
    )
    late = fields.Boolean(string="Paid late", compute="_compute_late")

    @api.depends("leave_id")
    def _compute_pay_date(self):
        for wizard in self:
            start = wizard.leave_id.request_date_from
            wizard.pay_date = start - timedelta(days=1) if start else False

    @api.depends("pay_date", "date_from", "method", "payslip_id")
    def _compute_late(self):
        for wizard in self:
            day = wizard.pay_date if wizard.method == "offcycle" else False
            if wizard.method == "regular":
                day = wizard.payslip_id.date_to
            wizard.late = bool(day and wizard.date_from and day >= wizard.date_from)

    @api.model_create_multi
    def create(self, vals_list):
        # Issue #344, question 7 (as built): OCA's record rules still limit which
        # employees' payslips an officer may create.
        if not self.env.su and not self.env.user.has_group(PAYROLL_USER):
            raise AccessError(self.env._("Only payroll officers pay vacations."))
        return super().create(vals_list)

    def action_pay(self):
        """R55, R56: pay the vacation; the leave is paid once."""
        self.ensure_one()
        leave = self.leave_id.sudo()
        leave._l10n_do_check_payable()
        Payslip = self.env["hr.payslip"]
        if self.method == "regular":
            slip = self.payslip_id
            if not slip:
                raise UserError(self.env._("Choose the regular payslip."))
            slip.check_access("write")
            slip = slip.sudo()
            if (
                slip.employee_id != leave.employee_id
                or slip.state not in ("draft", "verify")
                or slip.l10n_do_payslip_kind != "regular"
                or slip.date_to >= leave.request_date_from
            ):
                raise UserError(
                    self.env._(
                        "The vacation is paid on a draft regular payslip of "
                        "%(employee)s whose period ends before %(date)s.",
                        employee=leave.employee_id.name,
                        date=leave.request_date_from.strftime("%d/%m/%Y"),
                    )
                )
        else:
            if not self.pay_date:
                raise UserError(self.env._("Give the pay date."))
            values = Payslip._l10n_do_vacation_payslip_values(leave, self.pay_date)
            slip = Payslip.create(values).sudo()
        leave.with_context(l10n_do_vacation_sync=True).write(
            {"l10n_do_vacation_payslip_id": slip.id}
        )
        slip.with_user(self.env.user).compute_sheet()
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.payslip",
            "res_id": slip.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }
