# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models


class PayrollPortalPayslipView(models.Model):
    """R63: when the employee first opened a payslip's PDF in the portal.

    Kept in its own table, not on the payslip: a module that locks confirmed
    payslips (as `l10n_do_payroll` does) must not refuse the portal's
    record, and the payslip's own history stays as payroll wrote it."""

    _name = "payroll.portal.payslip.view"
    _description = "First view of a payslip in the portal"
    _rec_name = "payslip_id"

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, index=True, ondelete="cascade", readonly=True
    )
    viewed_at = fields.Datetime(
        string="Seen by the employee on",
        required=True,
        default=lambda self: fields.Datetime.now(),
    )

    _payslip_unique = models.Constraint(
        "UNIQUE(payslip_id)", "A payslip has only one first view."
    )
