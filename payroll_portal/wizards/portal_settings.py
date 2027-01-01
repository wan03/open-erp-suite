# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models

from ..models.res_company import PUBLISH, REPORT_DOMAIN


class PayrollPortalSettings(models.TransientModel):
    """R65: the page Payroll › Configuration › Payslips in the portal, where
    payroll managers edit their company's portal settings. Only payroll
    managers may open it (access rights); it writes the company's fields on
    their behalf, as they need no right on companies."""

    _name = "payroll.portal.settings"
    _description = "Payslips in the portal: settings"

    company_id = fields.Many2one(
        "res.company",
        required=True,
        readonly=True,
        default=lambda self: self.env.company,
    )
    publish = fields.Selection(
        PUBLISH,
        string="Publish the payslip",
        required=True,
        default="confirm",
        help="When employees can see a payslip in the portal: once it is "
        "confirmed, or only once it is paid.",
    )
    report_id = fields.Many2one(
        "ir.actions.report",
        string="Payslip format in the portal",
        domain=REPORT_DOMAIN,
        help="The PDF report employees get in the portal.",
    )
    notify = fields.Boolean(
        string="Notify by email",
        help="Send an email to the employee each time a payslip becomes "
        "visible in the portal. It carries no amount and no attachment.",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        company = self.env["res.company"].browse(
            values.get("company_id") or self.env.company.id
        )
        values.update(
            {
                "publish": company.payroll_portal_publish,
                "report_id": company._payroll_portal_report().id,
                "notify": company.payroll_portal_notify,
            }
        )
        return values

    def action_save(self):
        self.ensure_one()
        self.company_id.sudo().write(
            {
                "payroll_portal_publish": self.publish,
                "payroll_portal_report_id": self.report_id.id,
                "payroll_portal_notify": self.notify,
            }
        )
        return self._payroll_portal_reopen()

    def _payroll_portal_reopen(self):
        action = self.env["ir.actions.actions"]._for_xml_id(
            "payroll_portal.action_portal_settings"
        )
        return action
