# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Leave types of R64: their code in the payslip's worked days, and the change
code of the TSS file (H4)."""

from odoo import api, fields, models

from .paid_time import LEAVE_CODES


class HrLeaveType(models.Model):
    _inherit = "hr.leave.type"

    l10n_do_work_entry_code = fields.Char(
        string="Dominican payroll code",
        help="The code of this leave in the worked days of Dominican payslips: "
        "DO_LV unpaid leave, DO_LD sick leave, DO_LM maternity leave. The "
        "Dominican structures read the leave by this code.",
    )
    l10n_do_tss_change_code = fields.Char(
        string="TSS change code",
        help="The code of this leave in the changes reported to the TSS, for "
        "example LV, LD or LM.",
    )

    @api.model
    def _l10n_do_paid_time_codes(self):
        """The codes of the leave types that take time away from the pay of the
        Dominican payslips (R63): those of R64. A module that ships another
        such type adds its code (the vacation of the statutory pay spec)."""
        return list(LEAVE_CODES)


class HrLeave(models.Model):
    _inherit = "hr.leave"

    def _l10n_do_days_kept(self, date_from, date_to):
        """The days from ``date_from`` to ``date_to`` inside this leave that it
        does not take from the pay (R63): none. A module's own leave type can
        keep some, for example the public holidays inside a vacation."""
        return set()
