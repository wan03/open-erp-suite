# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from markupsafe import Markup

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools import plaintext2html

from .mail_gateway_whatsapp import QUEUE_KEY
from .mail_notification import SEND_JOB_CRON

# Key in ``cr.postcommit.data``: the send job's trigger of this transaction
# (R88: once per batch of the step job, as phase 1 R48).
WAKE_KEY = "automation_oca_whatsapp.send_job_trigger"
# R92: statuses of a message that did not reach the person.
NOT_REACHED = ("cancel", "error", "bounce")


class AutomationRecordStep(models.Model):
    _inherit = "automation.record.step"

    # ------------------------------------------------------------
    # Running a WhatsApp step (R83 to R87)
    # ------------------------------------------------------------

    def _run_whatsapp(self):
        """Post the step's template on the participant's document and queue
        it for the send job, or record why it is blocked. Meta is never
        called here (R87). Test participants send nothing (R85)."""
        self.ensure_one()
        if self.is_test:
            return True
        config_step = self.configuration_step_id.sudo()
        if not (config_step.whatsapp_gateway_id and config_step.whatsapp_template_id):
            raise UserError(
                self.env._(
                    "The WhatsApp step %(step)s has no gateway or no template.",
                    step=config_step.name,
                )
            )
        config_step._create_step_mailings()
        record = self.record_id.resource_ref.sudo()
        send = self._whatsapp_prepare_send(config_step, record)
        if send["failure_type"]:
            self._whatsapp_create_trace(config_step, record, send, "cancel")
        else:
            self._whatsapp_queue(config_step, record, send)
        return True

    def _whatsapp_prepare_send(self, config_step, record):
        """R83 steps 1 and 2: the contact and number, as WA R11 chooses them
        in the composer, and the checks of WA R12, R34 and R9.

        :return: dict with ``partner``, ``number`` (E.164), ``token`` (of
          the contact link), ``bsuid``, and ``failure_type`` and ``reason``
          when the send is blocked
        """
        gateway = config_step.whatsapp_gateway_id
        template = config_step.whatsapp_template_id
        Service = self.env["mail.gateway.whatsapp"].sudo()
        send = {
            "partner": self.env["res.partner"].sudo(),
            "number": False,
            "token": False,
            "bsuid": False,
            "failure_type": False,
            "reason": False,
        }
        partner = self.env["res.partner"]
        if hasattr(record, "_whatsapp_composer_partner"):
            partner = record._whatsapp_composer_partner() or partner
        partner = partner.sudo()
        link = Service._whatsapp_partner_link(partner, gateway) if partner else False
        if link and link.gateway_token:
            token = link.gateway_token
            if token.isdigit():
                send.update(token=token, number=f"+{token}")
            else:
                send.update(token=token, bsuid=token)
        else:
            raw = self._whatsapp_raw_number(record, partner)
            if not raw:
                return self._whatsapp_blocked_send(send, "whatsapp_number_missing")
            number = record._phone_format(number=raw)
            if not number:
                return self._whatsapp_blocked_send(send, "whatsapp_number_format")
            send.update(token=number.replace("+", ""), number=number)
        if not partner:
            if config_step.whatsapp_create_contact and record._name == "crm.lead":
                # R83 (WA R62, Q15): Community creates the contact from the
                # lead and sets it on the lead
                record._handle_partner_assignment(create_missing=True)
                partner = record.partner_id.sudo()
            if not partner:
                return self._whatsapp_blocked_send(send, "whatsapp_no_contact")
        send["partner"] = partner
        if send["number"]:
            channel = Service._whatsapp_find_conversation(gateway, phone=send["token"])
            send["bsuid"] = (channel.whatsapp_user_id if channel else False) or False
        block = self._whatsapp_block(gateway, template, send["number"], send["bsuid"])
        if block:
            send.update(failure_type=block[0], reason=block[1])
        return send

    @api.model
    def _whatsapp_raw_number(self, record, partner):
        """WA R11: the document's number fields, else the contact's phone."""
        for name in record._phone_get_number_fields():
            if name in record._fields and record[name]:
                return record[name]
        return partner.phone if partner else False

    def _whatsapp_blocked_send(self, send, failure_type):
        send.update(
            failure_type=failure_type, reason=self._whatsapp_reason(failure_type)
        )
        return send

    @api.model
    def _whatsapp_reason(self, failure_type):
        """R84: the reasons of the blocks this module finds itself; consent
        reasons are WA R34's own texts."""
        reasons = {
            "whatsapp_number_missing": self.env._(
                "The document has no phone number for WhatsApp."
            ),
            "whatsapp_number_format": self.env._(
                "This phone number is not valid for WhatsApp."
            ),
            "whatsapp_no_contact": self.env._(
                "The document has no contact to write to on WhatsApp."
            ),
            "whatsapp_bsuid": self.env._(
                "An authentication template needs a phone number; this WhatsApp "
                "user is known only by their user ID."
            ),
        }
        return reasons.get(failure_type, False)

    @api.model
    def _whatsapp_block(self, gateway, template, phone, bsuid):
        """R84, R88: why a template cannot be sent to this identity now (WA
        R9, R32, R34), as (failure type, reason), or None."""
        if template.category == "authentication" and not phone:
            return "whatsapp_bsuid", self._whatsapp_reason("whatsapp_bsuid")
        Consent = self.env["mail.whatsapp.consent"]
        consent = Consent._whatsapp_find(gateway.company_id, phone, bsuid)
        reason = Consent._whatsapp_block_reason(gateway, consent, template)
        if not reason:
            return None
        if consent.state == "opt_out":
            return "whatsapp_opt_out", reason
        if template.category == "marketing" and consent.marketing_stopped:
            return "whatsapp_marketing_stopped", reason
        return "whatsapp_no_consent", reason

    def _whatsapp_render(self, template, record, partner):
        """WA R26, R27: the template's text for the document, in the
        contact's language."""
        template = template.with_context(default_res_id=record.id)
        if partner.lang:
            template = template.with_context(lang=partner.lang)
        return template.render_body_message()

    def _whatsapp_queue(self, config_step, record, send):
        """R83 step 3: post the rendered template as WA R10 does, with both
        gateway notifications left ``ready`` and queued, and its trace."""
        gateway = config_step.whatsapp_gateway_id
        template = config_step.whatsapp_template_id
        partner = send["partner"]
        Service = self.env["mail.gateway.whatsapp"].sudo()
        link = Service._whatsapp_create_link(partner, gateway, send["token"])
        channel = Service._whatsapp_conversation(gateway, link.gateway_token, partner)
        body = self._whatsapp_render(template, record, partner)
        context = {
            key: value
            for key, value in self.env.context.items()
            if not key.startswith("default_")
        }
        context.update(
            {
                "whatsapp_document_send": True,
                "whatsapp_template_id": template.id,
                "mail_post_autofollow_author_skip": True,
                QUEUE_KEY: True,
            }
        )
        poster = record.with_env(record.env(context=context))
        message = poster.message_post(
            body=Markup(plaintext2html(body)),
            subtype_xmlid="mail.mt_comment",
            message_type="comment",
            gateway_type="whatsapp",
            author_id=config_step.mail_author_id.id,
            gateway_notifications=[
                {
                    "channel_type": "gateway",
                    "gateway_channel_id": link.id,
                    "partner_id": partner.id,
                }
            ],
        )
        notifications = message.sudo().gateway_message_ids.notification_ids
        notification = notifications.filtered(
            lambda n: n.notification_type == "gateway"
            and n.gateway_channel_id == channel
        )[:1]
        self._whatsapp_create_trace(
            config_step,
            record,
            send,
            "outgoing",
            notification=notification,
            channel=channel,
        )
        self._wake_whatsapp_send_job()

    def _whatsapp_create_trace(
        self, config_step, record, send, status, notification=None, channel=None
    ):
        """R86: one trace per queued or blocked send."""
        values = {
            "trace_type": "whatsapp",
            "trace_status": status,
            "model": record._name,
            "res_id": record.id,
            "mass_mailing_id": config_step.mailing_id.id,
            "automation_record_step_id": self.id,
            "sms_number": send.get("number") or False,
            "whatsapp_notification_id": notification.id if notification else False,
            "whatsapp_channel_id": channel.id if channel else False,
        }
        if status == "cancel":
            values.update(
                failure_type=send["failure_type"], failure_reason=send["reason"]
            )
        return self.env["mailing.trace"].sudo().create(values)

    @api.model
    def _wake_whatsapp_send_job(self):
        """R88: trigger the send job for now, once per transaction (a batch
        of the step job commits on its own)."""
        data = self.env.cr.postcommit.data
        Trigger = self.env["ir.cron.trigger"].sudo()
        if Trigger.browse(data.get(WAKE_KEY, [])).exists():
            return
        cron = self.env.ref(SEND_JOB_CRON, raise_if_not_found=False)
        if cron:
            data[WAKE_KEY] = cron.sudo()._trigger().ids

    def _fill_childs(self, **kwargs):
        """R84, R92: a send blocked in the step activates its "failed"
        children at once."""
        children = super()._fill_childs(**kwargs)
        if children and self.step_type == "whatsapp":
            trace = self._whatsapp_last_trace()
            if trace.trace_status in NOT_REACHED:
                self._set_whatsapp_failed(children)
        return children

    def _whatsapp_last_trace(self):
        """The latest WhatsApp trace of the participant step (a retry of the
        step adds one, R86)."""
        if not self:
            return self.env["mailing.trace"]
        self.ensure_one()
        return (
            self.env["mailing.trace"]
            .sudo()
            .search(
                [
                    ("automation_record_step_id", "=", self.id),
                    ("trace_type", "=", "whatsapp"),
                ],
                order="id desc",
                limit=1,
            )
        )

    # ------------------------------------------------------------
    # Triggers (R92)
    # ------------------------------------------------------------

    def _whatsapp_waiting(self, trigger_type, children=None):
        candidates = self.child_ids if children is None else children
        return candidates.filtered(
            lambda r: (
                r.trigger_type == trigger_type
                and not r.scheduled_date
                and r.state == "scheduled"
            )
        )

    def _set_whatsapp_read(self, children=None):
        self._whatsapp_waiting("whatsapp_read", children)._activate()
        self._whatsapp_waiting("whatsapp_failed", children)._reject()

    def _set_whatsapp_replied(self, children=None):
        self._whatsapp_waiting("whatsapp_replied", children)._activate()

    def _set_whatsapp_failed(self, children=None):
        self._whatsapp_waiting("whatsapp_failed", children)._activate()
        self._whatsapp_waiting("whatsapp_read", children)._reject()
        self._whatsapp_waiting("whatsapp_replied", children)._reject()

    def _check_to_execute(self):
        """R92: the negative WhatsApp triggers run only for a message that
        reached the person and was not read (or not replied to)."""
        trigger = self.configuration_step_id.trigger_type
        if trigger in ("whatsapp_not_read", "whatsapp_not_replied"):
            trace = self.parent_id._whatsapp_last_trace()
            if not trace:
                # Only test participants send nothing, hence have no trace.
                return self.is_test and super()._check_to_execute()
            if trace.trace_status in NOT_REACHED:
                return False
            if trigger == "whatsapp_not_read" and (
                trace.open_datetime or trace.trace_status in ("open", "reply")
            ):
                return False
            if trigger == "whatsapp_not_replied" and trace.trace_status == "reply":
                return False
        return super()._check_to_execute()

    # ------------------------------------------------------------
    # Indicators (R93)
    # ------------------------------------------------------------

    def _get_step_actions(self):
        if self.step_type != "whatsapp":
            return super()._get_step_actions()
        trace = self._whatsapp_last_trace()
        status = trace.trace_status
        return [
            {
                "icon": "fa fa-whatsapp",
                "name": self.env._("Sent"),
                "done": bool(trace.sent_datetime),
                "color": "text-success",
            },
            {
                "icon": "fa fa-check",
                "name": self.env._("Delivered"),
                "done": status in ("sent", "open", "reply"),
                "color": "text-success",
            },
            {
                "icon": "fa fa-eye",
                "name": self.env._("Read"),
                "done": bool(trace.open_datetime) or status in ("open", "reply"),
                "color": "text-success",
            },
            {
                "icon": "fa fa-reply",
                "name": self.env._("Replied"),
                "done": status == "reply",
                "color": "text-success",
            },
            {
                "icon": "fa fa-exclamation-circle",
                "name": self.env._("Failed"),
                "done": status in NOT_REACHED,
                "color": "text-danger",
            },
        ]
