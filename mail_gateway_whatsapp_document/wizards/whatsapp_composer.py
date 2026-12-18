# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext, plaintext2html


class WhatsappComposer(models.TransientModel):
    _inherit = "whatsapp.composer"

    gateway_id = fields.Many2one(domain="[('id', 'in', available_gateway_ids)]")
    template_id = fields.Many2one(domain="[('id', 'in', available_template_ids)]")
    available_gateway_ids = fields.Many2many(
        "mail.gateway", compute="_compute_available_gateway_ids", compute_sudo=True
    )
    available_template_ids = fields.Many2many(
        "mail.whatsapp.template", compute="_compute_available_template_ids"
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Contact",
        compute="_compute_partner_id",
        store=True,
        readonly=False,
    )
    phone = fields.Char(
        string="Number", compute="_compute_phone", store=True, readonly=False
    )
    phone_readonly = fields.Boolean(compute="_compute_phone_readonly")
    channel_id = fields.Many2one(
        "discuss.channel", string="Conversation", compute="_compute_channel_id"
    )
    window_end = fields.Datetime(compute="_compute_channel_id")
    window_open = fields.Boolean(compute="_compute_channel_id")
    window_summary = fields.Char(compute="_compute_channel_id")
    consent_id = fields.Many2one("mail.whatsapp.consent", compute="_compute_consent_id")
    consent_summary = fields.Char(compute="_compute_consent_id")
    block_reason = fields.Char(compute="_compute_block_reason")
    will_create_partner = fields.Boolean(compute="_compute_will_create_partner")
    attachment_ids = fields.Many2many(
        "ir.attachment",
        "whatsapp_composer_ir_attachment_rel",
        "composer_id",
        "attachment_id",
        string="Attachments",
    )

    # ------------------------------------------------------------------
    # Defaults (R11, R70)
    # ------------------------------------------------------------------
    @api.model
    def _whatsapp_check_agent(self):
        if not self.env.user.has_group("mail_gateway.gateway_user"):
            raise AccessError(
                self.env._("Only WhatsApp agents can send WhatsApp messages.")
            )

    @api.model
    def default_get(self, fields):
        self._whatsapp_check_agent()
        result = super().default_get(fields)
        gateways = self.env["mail.gateway"]._whatsapp_gateways_for_user()
        record = self._whatsapp_record_from(
            result.get("res_model") or self.env.context.get("default_res_model"),
            result.get("res_id") or self.env.context.get("default_res_id"),
        )
        gateway = self._whatsapp_default_gateway(gateways, record)
        result["find_gateway"] = len(gateways) > 1
        result["gateway_id"] = gateway.id
        return result

    @api.model_create_multi
    def create(self, vals_list):
        self._whatsapp_check_agent()
        return super().create(vals_list)

    @api.model
    def _whatsapp_record_from(self, model, res_id):
        if not model or not res_id or model not in self.env:
            return None
        return self.env[model].browse(int(res_id)).exists() or None

    @api.model
    def _whatsapp_default_gateway(self, gateways, record):
        company = (
            record.company_id if record and "company_id" in record._fields else False
        )
        if company:
            same = gateways.sudo().filtered(lambda g: g.company_id == company)
            if same:
                return same[:1].sudo(False)
        without = gateways.sudo().filtered(lambda g: not g.company_id)
        if without:
            return without[:1].sudo(False)
        company = self.env.company
        same = gateways.sudo().filtered(lambda g: g.company_id == company)
        return (same or gateways)[:1]

    def _whatsapp_record(self):
        self.ensure_one()
        return self._whatsapp_record_from(self.res_model, self.res_id)

    @api.depends_context("uid", "allowed_company_ids")
    def _compute_available_gateway_ids(self):
        gateways = self.env["mail.gateway"]._whatsapp_gateways_for_user()
        for wizard in self:
            wizard.available_gateway_ids = gateways

    @api.depends("gateway_id", "res_model", "channel_id")
    def _compute_available_template_ids(self):
        """R12: approved, supported templates of the gateway and model; no
        authentication templates for a BSUID-only user."""
        Template = self.env["mail.whatsapp.template"]
        for wizard in self:
            if not wizard.gateway_id or not wizard.res_model:
                wizard.available_template_ids = Template
                continue
            domain = [
                ("gateway_id", "=", wizard.gateway_id.id),
                ("state", "=", "approved"),
                ("is_supported", "=", True),
                ("model", "=", wizard.res_model),
            ]
            channel = wizard.channel_id
            if channel and not channel._whatsapp_recipient()[0]:
                domain.append(("category", "!=", "authentication"))
            wizard.available_template_ids = Template.search(domain)

    @api.depends("res_model", "res_id")
    def _compute_partner_id(self):
        for wizard in self:
            record = wizard._whatsapp_record()
            wizard.partner_id = record._whatsapp_composer_partner() if record else False

    def _whatsapp_link(self):
        self.ensure_one()
        return self.env["mail.gateway.whatsapp"]._whatsapp_partner_link(
            self.partner_id, self.gateway_id.sudo()
        )

    @api.depends("partner_id", "gateway_id", "res_model", "res_id", "number_field_name")
    def _compute_phone(self):
        for wizard in self:
            wizard.phone = wizard._whatsapp_default_phone()

    def _whatsapp_default_phone(self):
        """R11: contact link, clicked field, record's number fields, contact."""
        link = self._whatsapp_link() if self.gateway_id else False
        if link:
            token = link.gateway_token or ""
            return f"+{token}" if token.isdigit() else token
        record = self._whatsapp_record()
        raw = False
        if record:
            if self.number_field_name and self.number_field_name in record._fields:
                raw = record[self.number_field_name]
            if not raw:
                raw = next(
                    (
                        record[name]
                        for name in record._phone_get_number_fields()
                        if name in record._fields and record[name]
                    ),
                    False,
                )
        if not raw and self.partner_id:
            raw = self.partner_id.phone
        if not raw:
            return False
        return self._whatsapp_format(raw) or raw

    def _whatsapp_format(self, number):
        record = self._whatsapp_record()
        if record:
            return record._phone_format(number=number)
        return self.env["res.partner"]._phone_format(
            number=number, country=self.partner_id.country_id or None
        )

    @api.depends("partner_id", "gateway_id")
    def _compute_phone_readonly(self):
        for wizard in self:
            wizard.phone_readonly = bool(wizard.gateway_id and wizard._whatsapp_link())

    def _whatsapp_token(self):
        """Phone digits (or BSUID of a link) the message goes to, or False."""
        self.ensure_one()
        link = self._whatsapp_link() if self.gateway_id else False
        if link:
            return link.gateway_token
        number = self._whatsapp_format(self.phone) if self.phone else False
        return number.replace("+", "") if number else False

    @api.depends("phone", "partner_id", "gateway_id")
    def _compute_channel_id(self):
        Service = self.env["mail.gateway.whatsapp"]
        tz = self.env.user.tz or "UTC"
        for wizard in self:
            channel = self.env["discuss.channel"]
            if wizard.gateway_id:
                token = wizard._whatsapp_token()
                if token:
                    gateway = wizard.gateway_id.sudo()
                    if "." in token:
                        channel = Service._whatsapp_find_conversation(
                            gateway, bsuid=token
                        )
                    else:
                        channel = Service._whatsapp_find_conversation(
                            gateway, phone=token
                        )
            wizard.channel_id = channel
            wizard.window_end = channel.whatsapp_window_end if channel else False
            wizard.window_open = bool(channel) and channel._whatsapp_window_open()
            if wizard.window_open:
                wizard.window_summary = self.env._(
                    "Free messages allowed until %(date)s",
                    date=wizard._whatsapp_format_datetime(wizard.window_end, tz),
                )
            else:
                wizard.window_summary = self.env._(
                    "Only an approved template can be sent: the customer has not "
                    "written in the last 24 hours."
                )

    def _whatsapp_format_datetime(self, value, tz):
        """Date in the user's language format and time zone, 24-hour time."""
        lang = self.env["res.lang"]._lang_get(self.env.user.lang or "en_US")
        local = fields.Datetime.context_timestamp(self.with_context(tz=tz), value)
        date_format = lang.date_format if lang else "%m/%d/%Y"
        return local.strftime(f"{date_format} %H:%M:%S")

    @api.depends("window_open")
    def _compute_is_required_template(self):
        """R22, without creating the conversation (R15)."""
        for wizard in self:
            wizard.is_required_template = not wizard.window_open

    def _whatsapp_identity(self):
        token = self._whatsapp_token()
        if not token:
            return False, False
        if "." in token:
            return False, token
        return f"+{token}", self.channel_id.whatsapp_user_id or False

    @api.depends("phone", "partner_id", "gateway_id")
    def _compute_consent_id(self):
        Consent = self.env["mail.whatsapp.consent"]
        for wizard in self:
            phone, bsuid = wizard._whatsapp_identity()
            consent = Consent
            if wizard.gateway_id and (phone or bsuid):
                consent = Consent._whatsapp_find(
                    wizard.gateway_id.sudo().company_id, phone, bsuid
                )
            wizard.consent_id = consent
            wizard.consent_summary = consent._whatsapp_summary()

    def _compute_will_create_partner(self):
        """Extended in mail_gateway_whatsapp_crm (R62)."""
        for wizard in self:
            wizard.will_create_partner = False

    @api.depends(
        "gateway_id",
        "partner_id",
        "phone",
        "template_id",
        "window_open",
        "consent_id",
        "will_create_partner",
    )
    def _compute_block_reason(self):
        for wizard in self:
            wizard.block_reason = wizard._whatsapp_block_reason()

    def _whatsapp_block_reason(self):
        """R12, R21, R34, R11: why sending is blocked, or False."""
        self.ensure_one()
        if not self.gateway_id:
            return self.env._("No WhatsApp gateway is available.")
        if not self.partner_id and not self.will_create_partner:
            return self.env._("Choose the contact to write to.")
        if not self._whatsapp_token():
            return self.env._("This phone number is not valid for WhatsApp.")
        phone, bsuid = self._whatsapp_identity()
        template = self.template_id
        if template:
            if template.category == "authentication" and not phone:
                return self.env._(
                    "An authentication template needs a phone number; this "
                    "WhatsApp user is known only by their user ID."
                )
            consent = self.consent_id
            return self.env["mail.whatsapp.consent"]._whatsapp_block_reason(
                self.gateway_id.sudo(), consent, template
            )
        if not self.window_open:
            return self.env._(
                "The 24-hour service window is closed. Send an approved template "
                "instead."
            )
        return False

    # ------------------------------------------------------------------
    # Template body (R26)
    # ------------------------------------------------------------------
    def _whatsapp_render(self, record):
        template = self.template_id
        if self.partner_id.lang:
            template = template.with_context(lang=self.partner_id.lang)
        return template.with_context(default_res_id=record.id).render_body_message()

    @api.onchange("template_id")
    def onchange_template_id(self):
        record = self._whatsapp_record()
        if self.template_id and record:
            self.body = self._whatsapp_render(record)
        elif self.template_id:
            return super().onchange_template_id()

    # ------------------------------------------------------------------
    # Sending (R10, R13, R14, R41, R62, R70, R71)
    # ------------------------------------------------------------------
    def _whatsapp_prepare_partner(self, record):
        """Hook: the contact to write to; mail_gateway_whatsapp_crm creates the
        contact of a lead (R62)."""
        return self.partner_id

    def _whatsapp_check_post_access(self, record):
        """R71: the right to post a message on the document."""
        operation = record._mail_get_operation_for_mail_message_operation("create")[
            record
        ]
        record.check_access(operation)

    def _whatsapp_clean_context(self):
        return {
            key: value
            for key, value in self.env.context.items()
            if not key.startswith("default_")
        }

    def action_send_whatsapp(self):
        self.ensure_one()
        self._whatsapp_check_agent()
        record = self._whatsapp_record()
        if not record:
            raise UserError(self.env._("The document no longer exists."))
        self._whatsapp_check_post_access(record)
        if (
            not self.template_id
            and not html2plaintext(self.body or "").strip()
            and (not self.attachment_ids)
        ):
            raise UserError(self.env._("Write a message or choose a template."))
        phone = self.phone
        partner = self._whatsapp_prepare_partner(record)
        if partner != self.partner_id:
            self.write({"partner_id": partner.id, "phone": phone})
        if self.block_reason:
            raise UserError(self.block_reason)
        gateway = self.gateway_id.sudo()
        Service = self.env["mail.gateway.whatsapp"]
        token = self._whatsapp_token()
        link = Service._whatsapp_create_link(partner, gateway, token)
        Service._whatsapp_conversation(gateway, link.gateway_token, partner)
        body = self._whatsapp_render(record) if self.template_id else self.body
        context = dict(
            self._whatsapp_clean_context(),
            whatsapp_document_send=True,
            res_id=record.id,
            whatsapp_template_id=self.template_id.id or False,
        )
        notifications = [
            {
                "channel_type": "gateway",
                "gateway_channel_id": link.id,
                "partner_id": partner.id,
            }
        ]
        # a fresh context: the composer's default_* keys must not reach the
        # records created while posting
        poster = record.with_env(record.env(context=context))
        if body:
            poster.message_post(
                body=Markup(plaintext2html(body)),
                subtype_xmlid="mail.mt_comment",
                message_type="comment",
                gateway_type="whatsapp",
                gateway_notifications=notifications,
            )
        if self.attachment_ids:
            # R14: media after the text or template, as free-form messages
            self.attachment_ids.sudo().write(
                {"res_model": record._name, "res_id": record.id}
            )
            poster.with_context(whatsapp_template_id=False).message_post(
                body=Markup(),
                attachment_ids=self.attachment_ids.ids,
                subtype_xmlid="mail.mt_comment",
                message_type="comment",
                gateway_type="whatsapp",
                gateway_notifications=notifications,
            )
        return {"type": "ir.actions.act_window_close"}

    def action_view_whatsapp(self):
        self.ensure_one()
        self._whatsapp_check_agent()
        return super().action_view_whatsapp()

    # ------------------------------------------------------------------
    # Consent by hand (R35)
    # ------------------------------------------------------------------
    def _whatsapp_open_consent_record(self, state):
        self.ensure_one()
        self._whatsapp_check_agent()
        if not self._whatsapp_token():
            raise UserError(self.env._("This phone number is not valid for WhatsApp."))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Record opt-in")
            if state == "opt_in"
            else self.env._("Record opt-out"),
            "res_model": "whatsapp.consent.record",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_composer_id": self.id,
                "default_state": state,
            },
        }

    def action_record_opt_in(self):
        return self._whatsapp_open_consent_record("opt_in")

    def action_record_opt_out(self):
        return self._whatsapp_open_consent_record("opt_out")

    def _whatsapp_reopen(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send a WhatsApp message"),
            "res_model": "whatsapp.composer",
            "res_id": self.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_res_model": self.res_model},
        }
