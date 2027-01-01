# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Leave types of R64: their code in the payslip's worked days, and the change
code of the TSS file (H4)."""

from odoo import fields, models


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
