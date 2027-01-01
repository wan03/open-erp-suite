# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R52: "Saldo inicial", the vacation days an employee acquired before this
payroll was used, recorded once by a payroll manager with a note."""

from odoo import fields, models


class PayrollVacationOpening(models.TransientModel):
    _name = "l10n_do.payroll.vacation.opening"
    _description = "Opening vacation balance"

    employee_id = fields.Many2one("hr.employee", required=True)
    number_of_days = fields.Float(string="Days", digits=(16, 2), required=True)
    date = fields.Date(
        string="Acquired on",
        required=True,
        default=fields.Date.context_today,
        help="The day the balance was acquired, for the list of pending vacations.",
    )
    note = fields.Text(
        required=True,
        help="Where the days come from, for example the former payroll's register.",
    )

    def action_create(self):
        """Create the approved "Vacaciones" allocation marked "Saldo inicial"."""
        self.ensure_one()
        Allocation = self.env["hr.leave.allocation"]
        Allocation._l10n_do_check_manager()
        self.employee_id.check_access("read")
        leave_type = self.env["hr.leave.type"]._l10n_do_vacation_type()
        allocation = Allocation.sudo().create(
            {
                "holiday_status_id": leave_type.id,
                "employee_id": self.employee_id.id,
                "allocation_type": "regular",
                "number_of_days": self.number_of_days,
                "date_from": self.date,
                "l10n_do_vacation_rule": "opening",
                "l10n_do_vacation_note": self.note,
            }
        )
        if allocation.state != "validate":
            allocation._action_validate()
        return {
            "type": "ir.actions.act_window",
            "res_model": "hr.leave.allocation",
            "res_id": allocation.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }
