# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R82 of specs/l10n_do_payroll_statutory_pay.md: the TSS change ``SA`` (exit)
that a confirmed settlement records for the TSS files of H4, and the end of
the employee's version on T. A reversed or cancelled settlement archives the
change and gives the version back the end it had."""

from odoo import fields, models

EXIT = "SA"


class L10nDoPayrollTssChange(models.Model):
    _name = "l10n_do.payroll.tss.change"
    _description = "TSS change of an employee"
    _order = "date desc, id desc"

    active = fields.Boolean(default=True)
    employee_id = fields.Many2one(
        "hr.employee", required=True, readonly=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True
    )
    code = fields.Char(
        required=True,
        readonly=True,
        help="The TSS change code: SA is an exit.",
    )
    date = fields.Date(required=True, readonly=True)
    termination_id = fields.Many2one(
        "l10n_do.payroll.termination", readonly=True, index=True, ondelete="cascade"
    )
    payslip_id = fields.Many2one(
        "hr.payslip", string="Settlement", readonly=True, ondelete="set null"
    )
    version_id = fields.Many2one(
        "hr.version",
        string="Version ended",
        readonly=True,
        ondelete="set null",
        help="The version whose contract the settlement ended on this date.",
    )
    version_ended = fields.Boolean(
        string="End date set by the settlement",
        readonly=True,
        help="The version had no end: the settlement gave it this date, and "
        "takes it back if it is reversed.",
    )
