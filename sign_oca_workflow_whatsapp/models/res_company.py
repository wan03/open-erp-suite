# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Company settings «Código por WhatsApp» (specs/sign_oca_workflow.md R134,
R141)."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ResCompany(models.Model):
    _inherit = "res.company"

    sign_workflow_whatsapp_gateway_id = fields.Many2one(
        "mail.gateway",
        string="WhatsApp account for codes",
        domain=[("gateway_type", "=", "whatsapp")],
        ondelete="set null",
    )
    sign_workflow_whatsapp_template_id = fields.Many2one(
        "mail.whatsapp.template",
        string="WhatsApp template for codes",
        domain=[("category", "=", "authentication")],
        ondelete="set null",
        help="An approved authentication template of the account, of the kind that "
        "copies the code.",
    )
    sign_workflow_whatsapp_email_fallback = fields.Boolean(
        string="Allow asking for the code by e-mail if WhatsApp fails",
    )

    @api.constrains(
        "sign_workflow_whatsapp_gateway_id", "sign_workflow_whatsapp_template_id"
    )
    def _check_sign_workflow_whatsapp(self):
        """R134, R144: an account of the company (or of none) and an
        authentication template of that account."""
        for company in self:
            gateway = company.sudo().sign_workflow_whatsapp_gateway_id
            if gateway and (
                gateway.gateway_type != "whatsapp"
                or gateway.company_id not in (company, self.env["res.company"])
            ):
                raise ValidationError(
                    self.env._(
                        "The WhatsApp account for signing codes must be a WhatsApp "
                        "account of the company or of no company."
                    )
                )
            template = company.sudo().sign_workflow_whatsapp_template_id
            if template and (
                template.gateway_id != gateway
                or template.category != "authentication"
            ):
                raise ValidationError(
                    self.env._(
                        "The WhatsApp template for signing codes must be an "
                        "authentication template of the chosen account."
                    )
                )
