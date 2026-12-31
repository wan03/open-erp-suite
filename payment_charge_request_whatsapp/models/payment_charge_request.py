# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Charges by WhatsApp: specs/payment_charge_request.md, section K (step 4).

R97 opens the composer of `mail_gateway_whatsapp_document` on the charge,
R98 prefills its text, R99 marks the charge shared once Meta has taken the
message, and R99a sends due reminders with a template. The WhatsApp module's
rules (service window, consent, approved templates, a number) always apply:
this module never sends around them.
"""

import logging

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import plaintext2html

_logger = logging.getLogger(__name__)

CHARGE = "payment.charge.request"
# Context key of a reminder's post (R99a): its message is not a share (R99).
REMINDER_KEY = "charge_whatsapp_reminder"


class PaymentChargeRequest(models.Model):
    _inherit = "payment.charge.request"

    whatsapp_charge_available = fields.Boolean(
        string="WhatsApp available", compute="_compute_whatsapp_charge_available"
    )
    whatsapp_message_ids = fields.Many2many(
        "mail.message",
        "payment_charge_request_whatsapp_message_rel",
        "charge_id",
        "message_id",
        string="WhatsApp messages counted",
        readonly=True,
        copy=False,
        help="WhatsApp messages of the charge already taken into account: "
        "shares (R99) and reminders (R99a).",
    )

    # ------------------------------------------------------------------ R97

    def _charge_whatsapp_gateways(self):
        """R97: the WhatsApp gateways of the charge's company or of no
        company. sudo: gateways are readable by administrators only."""
        self.ensure_one()
        return (
            self.env["mail.gateway"]
            .sudo()
            .search(
                [
                    ("gateway_type", "=", "whatsapp"),
                    ("company_id", "in", [self.company_id.id, False]),
                ]
            )
        )

    @api.depends_context("uid")
    @api.depends("company_id")
    def _compute_whatsapp_charge_available(self):
        agent = self.env.user.has_group("mail_gateway.gateway_user")
        for charge in self:
            charge.whatsapp_charge_available = bool(
                agent and charge.company_id and charge._charge_whatsapp_gateways()
            )

    def action_send_whatsapp(self):
        """R97: the WhatsApp composer on the charge; its contact defaults to
        the customer (WA R11)."""
        self.ensure_one()
        self.check_access("write")
        if not self.env.user.has_group("mail_gateway.gateway_user"):
            raise AccessError(
                self.env._("Only WhatsApp agents can send WhatsApp messages.")
            )
        if not self._charge_whatsapp_gateways():
            raise UserError(
                self.env._("No WhatsApp gateway is available for this company.")
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send by WhatsApp"),
            "res_model": "whatsapp.composer",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_res_model": self._name,
                "default_res_id": self.id,
            },
        }

    # ------------------------------------------------------------------ R98

    def _charge_whatsapp_share_text(self, partner=None):
        """R98: the free text, in the customer's language."""
        self.ensure_one()
        partner = partner or self.partner_id
        charge = self.with_context(lang=partner.lang or self.env.lang)
        return charge.env._(
            "Hello %(name)s, here is the link to pay %(concept)s for %(amount)s: "
            "%(link)s",
            name=partner.name or "",
            concept=self.description,
            amount=charge.amount_display,
            link=self.public_url,
        )

    # ------------------------------------------------------------------ R99

    def _charge_whatsapp_sent(self, message):
        """R99: Meta took a WhatsApp message of the charge. A share marks the
        charge shared by WhatsApp and notes it on the source, once per
        message; a reminder only joins the counted messages."""
        self.ensure_one()
        if message in self.whatsapp_message_ids:
            return
        self._write_internal({"whatsapp_message_ids": [(4, message.id)]})
        if self.env.context.get(REMINDER_KEY):
            return
        self._mark_shared("whatsapp")
        charge = self._in_internal_lang()
        body = charge.env._("Charge %(ref)s sent by WhatsApp.", ref=self.name)
        author = self.env.user.partner_id if not self.env.user._is_public() else None
        for record in self._get_note_records():
            record.sudo().message_post(
                body=body,
                subtype_xmlid="mail.mt_note",
                message_type="comment",
                author_id=author.id if author else None,
            )

    # ------------------------------------------------------------------ R99a

    def _charge_reminder_channel(self):
        self.ensure_one()
        return self.company_id.charge_reminder_channel or "email"

    def _charge_reminder_reachable(self):
        """R99a: with WhatsApp in the channel, a customer WhatsApp would
        accept counts as reachable (R72 item 4 is about the email)."""
        if super()._charge_reminder_reachable():
            return True
        if self._charge_reminder_channel() == "email":
            return False
        return not self._charge_whatsapp_reminder_plan()["reason"]

    def _charge_whatsapp_reminder_plan(self):
        """R99a: what a WhatsApp reminder would use, and why WhatsApp would
        refuse it (WA R9, R11, R12, R31-R34), as a dict with ``gateway``,
        ``template``, ``partner``, ``token``, ``phone``, ``bsuid`` and
        ``reason`` (False when WhatsApp allows the send)."""
        self.ensure_one()
        env = self._in_internal_lang().env
        Service = self.env["mail.gateway.whatsapp"].sudo()
        template = self.company_id.sudo().charge_reminder_whatsapp_template_id
        partner = self.partner_id.sudo()
        plan = {
            "gateway": template.gateway_id,
            "template": template,
            "partner": partner,
            "token": False,
            "phone": False,
            "bsuid": False,
            "reason": False,
        }
        if not template:
            plan["reason"] = env._("No WhatsApp template is set for reminders.")
            return plan
        if (
            template.state != "approved"
            or not template.is_supported
            or template.model != self._name
        ):
            plan["reason"] = env._(
                "The WhatsApp template of reminders is not approved."
            )
            return plan
        gateway = template.gateway_id
        if gateway.company_id and gateway.company_id != self.company_id:
            plan["reason"] = env._(
                "The WhatsApp template of reminders belongs to another company."
            )
            return plan
        link = Service._whatsapp_partner_link(partner, gateway)
        token = link.gateway_token if link else False
        if not token and partner.phone:
            number = partner._phone_format(fname="phone")
            token = number.replace("+", "") if number else False
        if not token:
            plan["reason"] = env._("The customer has no valid WhatsApp number.")
            return plan
        plan["token"] = token
        if token.isdigit():
            plan["phone"] = f"+{token}"
            channel = Service._whatsapp_find_conversation(gateway, phone=token)
            plan["bsuid"] = (channel.whatsapp_user_id if channel else False) or False
        else:
            plan["bsuid"] = token
        if template.category == "authentication" and not plan["phone"]:
            plan["reason"] = env._(
                "An authentication template needs a phone number; this WhatsApp "
                "user is known only by their user ID."
            )
            return plan
        Consent = self.env["mail.whatsapp.consent"].sudo()
        consent = Consent._whatsapp_find(
            gateway.company_id, plan["phone"], plan["bsuid"]
        )
        plan["reason"] = Consent._whatsapp_block_reason(gateway, consent, template)
        return plan

    def _send_due_reminder(self):
        """R99a: by email, by WhatsApp, or both; a reminder WhatsApp refuses
        goes by email when the channel is WhatsApp. One reminder is counted
        whatever the channels."""
        self.ensure_one()
        channel = self._charge_reminder_channel()
        if channel == "email":
            return super()._send_due_reminder()
        sent = self._charge_send_whatsapp_reminder()
        if self.partner_id.email and (channel == "both" or not sent):
            # Posts the email and counts the reminder (step 1).
            return super()._send_due_reminder()
        if sent:
            self._count_reminder()
        return None

    def _charge_send_whatsapp_reminder(self):
        """R99a: send the reminder template through the template's gateway, as
        the WhatsApp module sends from a document (WA R10). Returns whether
        Meta took the message."""
        self.ensure_one()
        plan = self._charge_whatsapp_reminder_plan()
        if plan["reason"]:
            self._charge_whatsapp_reminder_refused(plan["reason"])
            return False
        gateway = plan["gateway"].sudo()
        template = plan["template"].sudo()
        partner = plan["partner"]
        Service = self.env["mail.gateway.whatsapp"].sudo()
        link = Service._whatsapp_create_link(partner, gateway, plan["token"])
        Service._whatsapp_conversation(gateway, link.gateway_token, partner)
        rendered = template.with_context(
            default_res_id=self.id, lang=partner.lang or self.env.lang
        ).render_body_message()
        context = {
            key: value
            for key, value in self.env.context.items()
            if not key.startswith("default_")
        }
        context.update(
            {
                "whatsapp_document_send": True,
                "whatsapp_template_id": template.id,
                "res_id": self.id,
                "mail_post_autofollow_author_skip": True,
                REMINDER_KEY: True,
            }
        )
        poster = self.sudo().with_context(**context)
        message = poster.message_post(
            body=Markup(plaintext2html(rendered)),
            subtype_xmlid="mail.mt_comment",
            message_type="comment",
            gateway_type="whatsapp",
            gateway_notifications=[
                {
                    "channel_type": "gateway",
                    "gateway_channel_id": link.id,
                    "partner_id": partner.id,
                }
            ],
        )
        notifications = message.sudo().notification_ids.filtered(
            lambda n: n.notification_type == "gateway"
        )
        if notifications and all(
            n.notification_status != "exception" and n.gateway_message_id
            for n in notifications
        ):
            self._write_internal({"whatsapp_message_ids": [(4, message.id)]})
            return True
        # Refused by Meta: the reminder goes another way, so WhatsApp must not
        # send it later as well ("never twice").
        failed = notifications.filtered(lambda n: n.notification_status == "exception")
        sending = failed._whatsapp_siblings()
        sending.write({"whatsapp_next_retry_date": False})
        self._write_internal({"whatsapp_message_ids": [(4, message.id)]})
        reason = failed[:1].failure_reason or self._in_internal_lang().env._(
            "Meta did not accept the message."
        )
        self._charge_whatsapp_reminder_refused(reason)
        return False

    def _charge_whatsapp_reminder_refused(self, reason):
        """Tell the charge's followers why WhatsApp was not used."""
        self.ensure_one()
        env = self._in_internal_lang().env
        _logger.info("Charge %s: WhatsApp reminder refused: %s", self.name, reason)
        self.sudo().message_post(
            body=env._(
                "The reminder was not sent by WhatsApp: %(reason)s", reason=reason
            ),
            subtype_xmlid="mail.mt_note",
            message_type="notification",
        )
