# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

CHARGE = "payment.charge.request"
# R99a, R100: reminder settings, changed by sales administrators.
SALES_FIELDS = {"charge_reminder_channel", "charge_reminder_whatsapp_template_id"}


class ResCompany(models.Model):
    _inherit = "res.company"

    charge_reminder_channel = fields.Selection(
        [
            ("email", "Email"),
            ("whatsapp", "WhatsApp"),
            ("both", "Email and WhatsApp"),
        ],
        string="Reminder channel",
        default="email",
        required=True,
        help="WhatsApp: a reminder that WhatsApp refuses is sent by email instead.",
    )
    charge_reminder_whatsapp_template_id = fields.Many2one(
        "mail.whatsapp.template",
        string="WhatsApp template for reminders",
        domain=[("model", "=", CHARGE), ("state", "=", "approved")],
        help="An approved template on charges, of a gateway of the company or "
        "of no company.",
    )

    @api.constrains("charge_reminder_whatsapp_template_id")
    def _check_charge_reminder_whatsapp_template(self):
        for company in self:
            template = company.sudo().charge_reminder_whatsapp_template_id
            if not template:
                continue
            if template.model != CHARGE:
                raise ValidationError(
                    self.env._("The reminder template must be a template on charges.")
                )
            gateway_company = template.gateway_id.company_id
            if gateway_company and gateway_company != company:
                raise ValidationError(
                    self.env._(
                        "The reminder template must belong to a gateway of the "
                        "company or of no company."
                    )
                )

    def _charge_check_setting_rights(self, vals):
        """R100: the reminder channel and template are sales settings."""
        super()._charge_check_setting_rights(vals)
        if self.env.su or self.env.user.has_group("sales_team.group_sale_manager"):
            return
        for company in self:
            for name in SALES_FIELDS & set(vals):
                old = company[name]
                old = old.id if name.endswith("_id") else old
                new = vals[name]
                new = getattr(new, "id", new)
                if (old or False) != (new or False):
                    raise AccessError(
                        self.env._(
                            'You are not allowed to change the setting "%(setting)s".',
                            setting=self._fields[name]._description_string(self.env),
                        )
                    )
