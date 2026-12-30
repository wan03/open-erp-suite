# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .mailing_mailing import WHATSAPP_FORM

WHATSAPP_TRIGGERS = (
    "whatsapp_read",
    "whatsapp_not_read",
    "whatsapp_replied",
    "whatsapp_not_replied",
    "whatsapp_failed",
)
# R92: triggers whose participant step waits for an event (no date at
# creation).
WHATSAPP_EVENT_TRIGGERS = ("whatsapp_read", "whatsapp_replied", "whatsapp_failed")
WHATSAPP_MEDIUM = "WhatsApp"


class AutomationConfigurationStep(models.Model):
    _inherit = "automation.configuration.step"

    # R80
    step_type = fields.Selection(
        selection_add=[("whatsapp", "WhatsApp")], ondelete={"whatsapp": "cascade"}
    )
    whatsapp_gateway_id = fields.Many2one(
        "mail.gateway",
        string="WhatsApp gateway",
        domain=[("gateway_type", "=", "whatsapp")],
        ondelete="set null",
    )
    whatsapp_template_id = fields.Many2one(
        "mail.whatsapp.template",
        string="WhatsApp template",
        domain="[('gateway_id', '=', whatsapp_gateway_id), ('model', '=', model), "
        "('state', '=', 'approved')]",
        ondelete="set null",
        help="Only templates approved by Meta are sent; a WhatsApp step never "
        "sends free text.",
    )
    whatsapp_create_contact = fields.Boolean(
        string="Create a contact for leads that have none",
        help="A lead without contact gets one, made from the lead, before its "
        "message is sent. When off, the message to such a lead is blocked.",
    )
    # R95: the figures of this step alone
    whatsapp_sent_count = fields.Integer(
        string="WhatsApp sent", compute="_compute_whatsapp_figures"
    )
    whatsapp_delivered_count = fields.Integer(
        string="WhatsApp delivered", compute="_compute_whatsapp_figures"
    )
    whatsapp_read_count = fields.Integer(
        string="WhatsApp read", compute="_compute_whatsapp_figures"
    )
    whatsapp_replied_count = fields.Integer(
        string="WhatsApp replied", compute="_compute_whatsapp_figures"
    )
    whatsapp_failed_count = fields.Integer(
        string="WhatsApp failed", compute="_compute_whatsapp_figures"
    )
    whatsapp_blocked_count = fields.Integer(
        string="WhatsApp blocked", compute="_compute_whatsapp_figures"
    )
    whatsapp_delivered_rate = fields.Float(
        string="WhatsApp delivered rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_read_rate = fields.Float(
        string="WhatsApp read rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_replied_rate = fields.Float(
        string="WhatsApp replied rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_failed_rate = fields.Float(
        string="WhatsApp failed rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )

    # ------------------------------------------------------------
    # Gateway and template (R80, R81)
    # ------------------------------------------------------------

    def _get_whatsapp_template_domain(self):
        self.ensure_one()
        return [
            ("gateway_id", "=", self.whatsapp_gateway_id.id),
            ("model", "=", self.model),
        ]

    @api.constrains("step_type", "whatsapp_gateway_id", "whatsapp_template_id")
    def _check_whatsapp_template(self):
        for step in self.sudo():
            template = step.whatsapp_template_id
            if step.step_type != "whatsapp" or not template:
                continue
            if not template.filtered_domain(step._get_whatsapp_template_domain()):
                raise ValidationError(
                    self.env._(
                        "The WhatsApp template of step %(step)s must belong to its "
                        "gateway and to the automation's model.",
                        step=step.name,
                    )
                )

    @api.onchange("whatsapp_gateway_id")
    def _onchange_whatsapp_gateway_id(self):
        template = self.sudo().whatsapp_template_id
        if template and template.gateway_id != self.sudo().whatsapp_gateway_id:
            self.whatsapp_template_id = False

    def _whatsapp_ready(self):
        """R81: a gateway and an approved template of it, for the model."""
        self.ensure_one()
        step = self.sudo()
        template = step.whatsapp_template_id
        return bool(
            step.whatsapp_gateway_id
            and template
            and template.state == "approved"
            and template.filtered_domain(step._get_whatsapp_template_domain())
        )

    # ------------------------------------------------------------
    # Triggers and icons (R92)
    # ------------------------------------------------------------

    @api.model
    def _trigger_types(self):
        trigger_types = super()._trigger_types()
        trigger_types.update(
            {
                "whatsapp_read": {
                    "name": self.env._("WhatsApp read"),
                    "allow_expiry": True,
                    "step_type": ["whatsapp"],
                    "color": "text-success",
                    "icon": "fa fa-eye",
                    "message_configuration": self.env._("After the read"),
                    "message": self.env._("Not read yet"),
                },
                "whatsapp_not_read": {
                    "name": self.env._("WhatsApp not read"),
                    "step_type": ["whatsapp"],
                    "color": "text-danger",
                    "icon": "fa fa-eye-slash",
                    "message_configuration": self.env._("Not read within"),
                    "message": False,
                },
                "whatsapp_replied": {
                    "name": self.env._("WhatsApp replied"),
                    "allow_expiry": True,
                    "step_type": ["whatsapp"],
                    "color": "text-success",
                    "icon": "fa fa-reply",
                    "message_configuration": self.env._("After the reply"),
                    "message": self.env._("No reply yet"),
                },
                "whatsapp_not_replied": {
                    "name": self.env._("WhatsApp not replied"),
                    "step_type": ["whatsapp"],
                    "color": "text-danger",
                    "icon": "fa fa-reply",
                    "message_configuration": self.env._("No reply within"),
                    "message": False,
                },
                "whatsapp_failed": {
                    "name": self.env._("WhatsApp failed"),
                    "allow_expiry": True,
                    "step_type": ["whatsapp"],
                    "color": "text-danger",
                    "icon": "fa fa-exclamation-circle",
                    "message_configuration": self.env._("After the failure"),
                    "message": self.env._("No failure yet"),
                },
            }
        )
        return trigger_types

    @api.model
    def _step_icons(self):
        icons = super()._step_icons()
        icons["whatsapp"] = "fa fa-whatsapp"
        return icons

    def _get_record_activity_scheduled_date(self, record, force=False):
        if not force and self.trigger_type in WHATSAPP_EVENT_TRIGGERS:
            return False
        return super()._get_record_activity_scheduled_date(record, force=force)

    def _drop_disallowed_expiry(self):
        """R92: the negative WhatsApp triggers allow no expiry."""
        result = super()._drop_disallowed_expiry()
        self.filtered(
            lambda step: (
                step.expiry
                and step.trigger_type in WHATSAPP_TRIGGERS
                and not step.allow_expiry
            )
        ).write({"expiry": False})
        return result

    # ------------------------------------------------------------
    # Step mailings (R82)
    # ------------------------------------------------------------

    @api.model
    def _get_whatsapp_medium(self):
        """The UTM medium "WhatsApp", the same record that
        mail_gateway_whatsapp_crm creates when both are installed."""
        return (
            self.env["utm.mixin"]
            .sudo()
            ._find_or_create_record("utm.medium", WHATSAPP_MEDIUM)
        )

    def _prepare_step_mailing_values(self):
        if self.step_type != "whatsapp":
            return super()._prepare_step_mailing_values()
        self.ensure_one()
        configuration = self.configuration_id
        return {
            "name": self.name,
            "subject": self.name,
            "mailing_type": "whatsapp",
            "mailing_model_id": configuration.model_id.id,
            "campaign_id": configuration.campaign_id.id,
            "medium_id": self._get_whatsapp_medium().id,
            "mailing_domain": repr([("id", "=", 0)]),
            "state": "done",
            "kpi_mail_required": False,
            "automation_step_id": self.id,
            "automation_configuration_id": configuration.id,
        }

    def _create_step_mailings(self):
        """Phase 1 creates the step mailings of email and SMS steps; WhatsApp
        steps get theirs here, the same way (R82)."""
        result = super()._create_step_mailings()
        steps = self.filtered(
            lambda step: step.step_type == "whatsapp" and not step.mailing_id
        )
        if steps:
            mailings = (
                self.env["mailing.mailing"]
                .sudo()
                .with_context(tracking_disable=True, mail_create_nolog=True)
                .create([step._prepare_step_mailing_values() for step in steps])
            )
            for step, mailing in zip(steps, mailings, strict=True):
                step.sudo().mailing_id = mailing
        return result

    def action_open_step_mailing(self):
        action = super().action_open_step_mailing()
        if self.step_type == "whatsapp":
            action["views"] = [(self.env.ref(WHATSAPP_FORM).id, "form")]
        return action

    # ------------------------------------------------------------
    # Figures (R95)
    # ------------------------------------------------------------

    @api.depends("mailing_id")
    def _compute_whatsapp_figures(self):
        figures = self.env["automation.configuration"]._get_whatsapp_figures(
            {step: step.sudo().mailing_id for step in self}
        )
        for step in self:
            step.update(figures[step])

    # ------------------------------------------------------------
    # JSON export (R97)
    # ------------------------------------------------------------

    def _export_step(self, extra_data):
        data = super()._export_step(extra_data)
        if data is not None and self.step_type == "whatsapp":
            step = self.sudo()
            gateway = step.whatsapp_gateway_id
            template = step.whatsapp_template_id
            data["whatsapp_gateway"] = (
                {
                    "account_id": gateway.whatsapp_account_id or False,
                    "phone_number_id": gateway.whatsapp_from_phone or False,
                }
                if gateway
                else False
            )
            data["whatsapp_template"] = (
                {
                    "template_name": template.template_name,
                    "language": template.language,
                }
                if template
                else False
            )
            data["whatsapp_create_contact"] = step.whatsapp_create_contact
        return data
