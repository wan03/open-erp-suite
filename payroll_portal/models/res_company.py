# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

PUBLISH = [("confirm", "When confirmed"), ("paid", "When paid")]
REPORT_DOMAIN = [("model", "=", "hr.payslip"), ("report_type", "=", "qweb-pdf")]


class ResCompany(models.Model):
    _inherit = "res.company"

    payroll_portal_publish = fields.Selection(
        PUBLISH,
        string="Publish the payslip",
        required=True,
        default="confirm",
        help="When employees can see a payslip in the portal: once it is "
        "confirmed, or only once it is paid.",
    )
    payroll_portal_report_id = fields.Many2one(
        "ir.actions.report",
        string="Payslip format in the portal",
        domain=REPORT_DOMAIN,
        ondelete="set null",
        help="The PDF report employees get in the portal. Empty: the payslip "
        "report of the payroll application.",
    )
    payroll_portal_notify = fields.Boolean(
        string="Notify by email",
        help="Send an email to the employee each time a payslip becomes "
        "visible in the portal. It carries no amount and no attachment.",
    )

    @api.constrains("payroll_portal_report_id")
    def _check_payroll_portal_report(self):
        """R58: only PDF reports of payslips."""
        for company in self:
            report = company.sudo().payroll_portal_report_id
            if report and (
                report.model != "hr.payslip" or report.report_type != "qweb-pdf"
            ):
                raise ValidationError(
                    self.env._(
                        "The payslip format in the portal must be a PDF report "
                        "of payslips."
                    )
                )

    def _payroll_portal_report(self):
        """R58: the report chosen by the company, else OCA's payslip."""
        self.ensure_one()
        return (
            self.sudo().payroll_portal_report_id
            or self.env.ref("payroll.action_report_payslip").sudo()
        )
