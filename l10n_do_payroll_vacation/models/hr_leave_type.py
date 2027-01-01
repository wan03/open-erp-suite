# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R50: the leave type "Vacaciones"."""

from odoo import api, fields, models

VACATION_CODE = "DO_VC"


class HrLeaveType(models.Model):
    _inherit = "hr.leave.type"

    l10n_do_vacation = fields.Boolean(
        string="Dominican vacation",
        help="The paid yearly vacation of the Labour Code: earned on each "
        "anniversary, counted in working days and paid before it starts.",
    )

    @api.model
    def _l10n_do_paid_time_codes(self):
        """R57: the days of a vacation come out of the paid time of the regular
        payslips, as any leave."""
        return super()._l10n_do_paid_time_codes() + [VACATION_CODE]

    @api.model
    def _l10n_do_vacation_type(self):
        """The shipped leave type "Vacaciones"."""
        return self.env.ref("l10n_do_payroll_vacation.leave_type_vacation").sudo()
