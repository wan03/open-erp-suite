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
    # Section I: the former-employee policy in force today, and its history.
    policy_in_force = fields.Char(
        string="Access of former employees", compute="_compute_policy"
    )
    policy_warning = fields.Char(compute="_compute_policy")
    former_count = fields.Integer(
        string="Former employees with portal access", compute="_compute_policy"
    )
    policy_ids = fields.Many2many(
        "payroll.portal.former.policy", string="History", compute="_compute_policy"
    )

    @api.depends("company_id")
    def _compute_policy(self):
        """R68, R70: the choice in force today ("Undecided" before any), the
        warning while undecided with the number of former employees who can
        log in, and every choice of the company."""
        Policy = self.env["payroll.portal.former.policy"]
        today = fields.Date.context_today(self)
        for page in self:
            company = page.company_id
            policy = Policy._in_force(company, today)
            count = page._former_count(company, today)
            page.former_count = count
            page.policy_in_force = (
                policy.option_id.name if policy else self.env._("Undecided")
            )
            page.policy_warning = (
                False
                if policy
                else self.env._(
                    "It has not been decided yet whether former employees can see "
                    "their payslips. Until then they do not. Former employees with "
                    "portal access: %(count)s.",
                    count=count,
                )
            )
            page.policy_ids = Policy.search([("company_id", "=", company.id)])

    @api.model
    def _former_count(self, company, today):
        """R68: former employees of ``company`` whose user can log in."""
        if not company:
            return 0
        employees = (
            self.env["hr.employee"]
            .sudo()
            .with_context(active_test=False)
            .search([("company_id", "=", company.id), ("user_id", "!=", False)])
        )
        return len(
            employees.filtered(
                lambda employee: employee.user_id.active
                and employee._payroll_portal_is_former(today)
            )
        )

    def _compute_display_name(self):
        for page in self:
            page.display_name = self.env._("Payslips in the portal")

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

    def action_choose_policy(self):
        """R70: record a new choice for former employees."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Choice for former employees"),
            "res_model": "payroll.portal.former.policy",
            "view_mode": "form",
            "views": [
                (self.env.ref("payroll_portal.former_policy_view_form").id, "form")
            ],
            "target": "new",
            "context": {"default_company_id": self.company_id.id},
        }

    def _payroll_portal_reopen(self):
        action = self.env["ir.actions.actions"]._for_xml_id(
            "payroll_portal.action_portal_settings"
        )
        return action
