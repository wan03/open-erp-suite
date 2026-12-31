# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging
import mimetypes
import re
from datetime import datetime, timedelta, timezone

import requests
import requests_toolbelt
from markupsafe import Markup, escape

from odoo import fields, models
from odoo.tools import html2plaintext, plaintext2html
from odoo.tools.misc import format_datetime

from odoo.addons.base.models.ir_mail_server import MailDeliveryException
from odoo.addons.mail.tools.discuss import Store

from ..tools import errors
from ..tools.text import normalize_keyword

_logger = logging.getLogger(__name__)

GRAPH_URL = "https://graph.facebook.com/v{version}/{path}"
MEDIA_TYPES = ("image", "audio", "video", "document", "sticker")
# R50: statuses applied; "played" and unknown ones are ignored
STATUSES = {"sent", "delivered", "read", "failed"}
QUERY_STRING = re.compile(r"\?[^\s)'\"]*")
MAX_RETRIES = len(errors.RETRY_DELAYS)


class WhatsAppSendError(Exception):
    def __init__(self, reason, code=None, klass=errors.PERMANENT):
        super().__init__(reason)
        self.reason = reason
        self.code = code
        self.klass = klass


def _digits(value):
    return re.sub(r"\D", "", str(value or ""))


class WhatsAppIncoming:
    """What the handlers of R42 step 3 and ``_whatsapp_after_copy`` know of
    the message being received, in the context key ``whatsapp_incoming``.
    Handlers may append ``(event, record, other)`` tuples to ``events`` for
    ``_whatsapp_after_copy``, which runs after the copy is posted."""

    __slots__ = (
        "message",
        "kind",
        "body",
        "attachments",
        "keyword_text",
        "parent_wamid",
        "copy",
        "date",
        "events",
    )

    def __init__(self, message, content, date):
        self.message = message
        self.kind = message.get("type") or ("text" if message.get("text") else "")
        (
            self.body,
            self.attachments,
            self.keyword_text,
            self.parent_wamid,
            self.copy,
        ) = content
        self.date = date
        self.events = []


def _timestamp(value):
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).replace(tzinfo=None)
    except (TypeError, ValueError):
        return fields.Datetime.now()


class MailGatewayWhatsappService(models.AbstractModel):
    _inherit = "mail.gateway.whatsapp"

    # ------------------------------------------------------------------
    # Contact links and conversations
    # ------------------------------------------------------------------
    def _whatsapp_partner_link(self, partner, gateway):
        if not partner:
            return self.env["res.partner.gateway.channel"]
        return (
            self.env["res.partner.gateway.channel"]
            .sudo()
            .search(
                [("partner_id", "=", partner.id), ("gateway_id", "=", gateway.id)],
                limit=1,
            )
        )

    def _whatsapp_create_link(self, partner, gateway, token, bsuid=False):
        """R13: never a second contact link for the same contact and gateway."""
        link = self._whatsapp_partner_link(partner, gateway)
        if link:
            return link
        # sudo: contact links are technical records
        return (
            self.env["res.partner.gateway.channel"]
            .sudo()
            .create(
                {
                    "partner_id": partner.id,
                    "gateway_id": gateway.id,
                    "gateway_token": token,
                    "whatsapp_user_id": bsuid or False,
                }
            )
        )

    def _whatsapp_find_conversation(self, gateway, phone=False, bsuid=False):
        """R6: by phone digits, else by BSUID, else by a BSUID token."""
        Channel = self.env["discuss.channel"].sudo()
        base = [("gateway_id", "=", gateway.id), ("channel_type", "=", "gateway")]
        if phone:
            channel = Channel.search(
                base + [("gateway_channel_token", "=", phone)], limit=1
            )
            if channel:
                return channel
        if bsuid:
            channel = Channel.search(base + [("whatsapp_user_id", "=", bsuid)], limit=1)
            if channel:
                return channel
            return Channel.search(
                base + [("gateway_channel_token", "=", bsuid)], limit=1
            )
        return Channel

    def _whatsapp_conversation(self, gateway, token, partner=None):
        """Existing conversation of a token, or a new one."""
        if "." in token:
            channel = self._whatsapp_find_conversation(gateway, bsuid=token)
        else:
            channel = self._whatsapp_find_conversation(gateway, phone=token)
        if channel:
            return channel
        sender = {"from_user_id": token} if "." in token else {"from": token}
        update = {"messages": [sender], "contacts": []}
        if partner:
            update["contacts"] = [
                {"wa_id": token, "profile": {"name": partner.display_name}}
            ]
        return self._get_channel(gateway, token, update, force_create=True)

    @staticmethod
    def _whatsapp_match_contact(contacts, phone, bsuid):
        for contact in contacts or []:
            if phone and str(contact.get("wa_id") or "") == str(phone):
                return contact
            if bsuid and contact.get("user_id") == bsuid:
                return contact
        return {}

    def _whatsapp_identity(self, message, contacts):
        """R5: phone digits and BSUID of the sender of an incoming message."""
        phone = message.get("from")
        bsuid = message.get("from_user_id")
        contact = self._whatsapp_match_contact(contacts, phone, bsuid)
        phone = _digits(phone or contact.get("wa_id")) or False
        bsuid = bsuid or contact.get("user_id") or False
        return phone, bsuid, contact

    def _get_channel_vals(self, gateway, token, update):
        """OCA expects a `wa_id` and a profile name on every contact."""
        messages = update.get("messages") or [{}]
        phone, bsuid, contact = self._whatsapp_identity(
            messages[0], update.get("contacts")
        )
        profile = contact.get("profile") or {}
        name = profile.get("name") or profile.get("username")
        clean = dict(update)
        clean["contacts"] = (
            [{"wa_id": token, "user_id": bsuid, "profile": {"name": name}}]
            if name
            else []
        )
        clean["messages"] = [{"from": phone, "from_user_id": bsuid}]
        vals = super()._get_channel_vals(gateway, token, clean)
        if bsuid:
            vals["whatsapp_user_id"] = bsuid
        return vals

    def _get_author(self, gateway, update):
        messages = update.get("messages") or [{}]
        phone, bsuid, contact = self._whatsapp_identity(
            messages[0], update.get("contacts")
        )
        if not phone and not bsuid:
            return False
        return self._whatsapp_find_author(gateway, phone, bsuid, contact)

    def _whatsapp_find_author(self, gateway, phone, bsuid, contact):
        """R7: contact link, contact by number, contact link by BSUID, guest."""
        Link = self.env["res.partner.gateway.channel"].sudo()
        token = phone or bsuid
        link = Link.search(
            [("gateway_id", "=", gateway.id), ("gateway_token", "=", token)], limit=1
        )
        if link:
            if bsuid and link.whatsapp_user_id != bsuid:
                link.whatsapp_user_id = bsuid
            return link.partner_id
        if phone:
            partner = (
                self.env["res.partner"]
                .sudo()
                .search([("phone_sanitized", "=", f"+{phone}")], limit=1)
            )
            if partner:
                if not self._whatsapp_partner_link(partner, gateway):
                    self._whatsapp_create_link(partner, gateway, phone, bsuid)
                return partner.sudo(False)
        if bsuid:
            link = Link.search(
                [("gateway_id", "=", gateway.id), ("whatsapp_user_id", "=", bsuid)],
                limit=1,
            )
            if link:
                return link.partner_id
        Guest = self.env["mail.guest"].sudo()
        guest = Guest.search(
            [("gateway_id", "=", gateway.id), ("gateway_token", "=", token)], limit=1
        )
        if guest:
            return guest.sudo(False)
        profile = contact.get("profile") or {}
        # sudo: guests are technical records the webhook user may not create
        return Guest.create(
            {
                "name": profile.get("name") or profile.get("username") or token,
                "gateway_id": gateway.id,
                "gateway_token": token,
            }
        ).sudo(False)

    # ------------------------------------------------------------------
    # Receiving (R3, R4a, R28, R36-R37, R41-R47, R50-R51)
    # ------------------------------------------------------------------
    def _receive_update(self, gateway, update):
        if not isinstance(update, dict):
            return
        for entry in update.get("entry") or []:
            for change in entry.get("changes") or []:
                value = change.get("value") or {}
                target = self._whatsapp_route(gateway, value)
                if not target:
                    continue
                service = self._whatsapp_env_for(target)
                field = change.get("field")
                if field == "messages":
                    service._whatsapp_receive_messages(target, value)
                elif field == "user_preferences":
                    service._whatsapp_receive_preferences(target, value)
                elif field == "message_template_status_update":
                    service._whatsapp_receive_template_status(target, value)

    def _whatsapp_route(self, gateway, value):
        """R4a: the gateway of the update's phone number ID."""
        phone_number_id = (value.get("metadata") or {}).get("phone_number_id")
        if not phone_number_id or str(phone_number_id) == gateway.whatsapp_from_phone:
            return gateway
        target = False
        if gateway.whatsapp_account_id:
            target = (
                self.env["mail.gateway"]
                .sudo()
                .search(
                    [
                        ("gateway_type", "=", "whatsapp"),
                        ("whatsapp_from_phone", "=", str(phone_number_id)),
                        ("whatsapp_account_id", "=", gateway.whatsapp_account_id),
                    ],
                    limit=1,
                )
            )
        if not target:
            _logger.info(
                "WhatsApp update for phone number ID %s ignored on gateway %s: no "
                "gateway has that number",
                phone_number_id,
                gateway.name,
            )
        return target

    def _whatsapp_env_for(self, gateway):
        service = self
        user = gateway.webhook_user_id
        if user and user != self.env.user:
            service = service.with_user(user)
        company = gateway.company_id
        if company and company in service.env.user.company_ids:
            service = service.with_company(company)
        return service.with_context(no_gateway_notification=True)

    def _whatsapp_isolated(self, label, method, *args):
        """R3: each update in its own savepoint."""
        try:
            with self.env.cr.savepoint():
                method(*args)
        except Exception:
            _logger.exception("WhatsApp update %s could not be processed", label)
            self.env.invalidate_all()

    def _whatsapp_receive_messages(self, gateway, value):
        contacts = value.get("contacts") or []
        self._whatsapp_lock_senders(gateway, value)
        for message in value.get("messages") or []:
            self._whatsapp_isolated(
                message.get("id"),
                self._whatsapp_receive_message,
                gateway,
                message,
                contacts,
            )
        for status in value.get("statuses") or []:
            self._whatsapp_isolated(
                status.get("id") if isinstance(status, dict) else status,
                self._whatsapp_receive_status,
                gateway,
                status,
            )

    def _whatsapp_lock_senders(self, gateway, value):
        """Before any message of the delivery is handled, take the rows of its
        senders (see mail.whatsapp.identity.lock), outside the per-message
        savepoints, so that two deliveries of one identity at the same time
        never make two conversations or two documents: Odoo runs the later
        one again, and it then sees the earlier one's work."""
        identities = []
        for message in value.get("messages") or []:
            if isinstance(message, dict):
                phone, bsuid, _contact = self._whatsapp_identity(
                    message, value.get("contacts")
                )
                if phone or bsuid:
                    identities.append(phone or bsuid)
        if identities:
            self.env["mail.whatsapp.identity.lock"].sudo()._whatsapp_lock(
                gateway.id, identities
            )

    def _whatsapp_is_duplicate(self, gateway, wamid):
        messages = (
            self.env["mail.message"]
            .sudo()
            .search([("whatsapp_wamid", "=", wamid), ("model", "=", "discuss.channel")])
        )
        if not messages:
            return False
        return bool(
            self.env["discuss.channel"]
            .sudo()
            .search_count(
                [
                    ("id", "in", messages.mapped("res_id")),
                    ("gateway_id", "=", gateway.id),
                ]
            )
        )

    def _whatsapp_receive_message(self, gateway, message, contacts):
        wamid = message.get("id")
        phone, bsuid, contact = self._whatsapp_identity(message, contacts)
        if not phone and not bsuid:
            # R8
            _logger.warning(
                "WhatsApp message %s on gateway %s has no sender; skipped",
                wamid,
                gateway.name,
            )
            return
        if wamid and self._whatsapp_is_duplicate(gateway, wamid):
            return
        content = self._whatsapp_incoming_content(gateway, message)
        if content is None:
            return
        incoming = WhatsAppIncoming(
            message, content, _timestamp(message.get("timestamp"))
        )
        self.with_context(whatsapp_incoming=incoming)._whatsapp_receive_content(
            gateway, message, contact, phone, bsuid, incoming
        )

    def _whatsapp_receive_content(
        self, gateway, message, contact, phone, bsuid, incoming
    ):
        """Post a received message in its conversation and copy it to its
        document (R42-R45)."""
        wamid = message.get("id")
        body = incoming.body
        attachments = incoming.attachments
        keyword_text = incoming.keyword_text
        parent_wamid = incoming.parent_wamid
        date = incoming.date
        author = self._whatsapp_find_author(gateway, phone, bsuid, contact)
        channel = self._whatsapp_find_conversation(gateway, phone, bsuid)
        if not channel:
            channel = self._get_channel(
                gateway,
                phone or bsuid,
                {"contacts": [contact] if contact else [], "messages": [message]},
                force_create=True,
            ).sudo()
        if bsuid and channel.whatsapp_user_id != bsuid:
            channel.whatsapp_user_id = bsuid
        company = gateway.company_id
        Consent = self.env["mail.whatsapp.consent"]
        phone_e164 = f"+{phone}" if phone else False
        Consent._whatsapp_attach_phone(company, phone_e164, bsuid)
        parent = self._whatsapp_message_by_wamid(channel, parent_wamid)
        context_id = (message.get("context") or {}).get("id")
        quoted = self._whatsapp_message_by_wamid(channel, context_id)
        if quoted and not parent:
            parent = quoted
        is_guest = author and author._name == "mail.guest"
        poster = channel
        if is_guest:
            poster = channel.with_user(self.env.ref("base.public_user")).with_context(
                guest=author
            )
        new_message = poster.sudo().message_post(
            body=body,
            author_id=author.id if author and not is_guest else False,
            gateway_type="whatsapp",
            date=date,
            subtype_xmlid="mail.mt_comment",
            message_type="comment",
            attachments=attachments,
            parent_id=parent.id if parent else False,
        )
        new_message.sudo().whatsapp_wamid = wamid
        self._post_process_message(new_message, channel)
        # R45: window and keywords before the copy
        channel._whatsapp_register_inbound(date)
        if keyword_text:
            self._whatsapp_apply_keyword(
                gateway, channel, phone_e164, bsuid, keyword_text, date
            )
        if not incoming.copy:
            return
        document = self._whatsapp_reply_document(
            gateway, channel, quoted, author, phone, bsuid, contact
        )
        if not document:
            return
        values = {
            "body": body,
            "gateway_type": "whatsapp",
            "date": date,
            "subtype_xmlid": "mail.mt_comment",
            "message_type": "comment",
            "attachments": attachments,
        }
        if author and not is_guest:
            values["author_id"] = author.id
        else:
            name = author.name if author else (phone or bsuid)
            values["author_id"] = False
            values["email_from"] = self.env._(
                "%(name)s (WhatsApp %(identity)s)",
                name=name,
                identity=f"+{phone}" if phone else bsuid,
            )
        copy_message = (
            document.sudo()
            .with_context(mail_post_autofollow_author_skip=True)
            .message_post(**values)
        )
        new_message.sudo().gateway_message_id = copy_message
        Store(bus_channel=new_message._bus_channel()).add(
            new_message,
            {"gateway_thread_data": new_message.sudo().gateway_thread_data},
        ).bus_send()
        self._whatsapp_after_copy(gateway, channel, document, copy_message)

    def _whatsapp_after_copy(self, gateway, channel, document, copy_message):
        """Hook run after a received message was copied to its document; the
        context key ``whatsapp_incoming`` holds the message (WhatsAppIncoming)
        and the events the handlers of R42 step 3 left."""
        return None

    def _whatsapp_message_by_wamid(self, channel, wamid):
        """The conversation message of a wamid, incoming or outgoing."""
        Message = self.env["mail.message"].sudo()
        if not wamid:
            return Message
        message = Message.search(
            [
                ("whatsapp_wamid", "=", wamid),
                ("model", "=", "discuss.channel"),
                ("res_id", "=", channel.id),
            ],
            limit=1,
        )
        if message:
            return message
        return (
            self.env["mail.notification"]
            .sudo()
            .search(
                [
                    ("gateway_channel_id", "=", channel.id),
                    ("gateway_message_id", "=", wamid),
                ]
            )
            .mail_message_id.filtered(
                lambda m: m.model == "discuss.channel" and m.res_id == channel.id
            )[:1]
        )

    def _whatsapp_reply_document(
        self, gateway, channel, quoted, author, phone, bsuid, contact
    ):
        """R42: the one document that gets a copy of a reply."""
        if quoted and quoted.gateway_message_id:
            origin = quoted.gateway_message_id
            if origin.model and origin.res_id and origin.model in self.env:
                record = self.env[origin.model].sudo().browse(origin.res_id).exists()
                if record:
                    return record
        record = channel._whatsapp_linked_document()
        if record:
            return record
        return self._whatsapp_incoming_document(
            gateway, channel, author, phone, bsuid, contact
        )

    def _whatsapp_incoming_document(
        self, gateway, channel, author, phone, bsuid, contact
    ):
        """R42 step 3, S1-R1 of specs/mail_gateway_whatsapp_helpdesk.md: only
        the handler of the gateway's route runs, and none for ``none``. A
        module adding a route value defines
        ``_whatsapp_incoming_document_<value>`` with the same arguments."""
        route = gateway.whatsapp_route
        if not route or route == "none":
            return None
        handler = getattr(self, f"_whatsapp_incoming_document_{route}", None)
        if handler is None:
            return None
        return handler(gateway, channel, author, phone, bsuid, contact)

    def _whatsapp_incoming_content(self, gateway, message):
        """R47: body, attachments, keyword text, reacted wamid and whether the
        message may be copied to a document; None to ignore the message."""
        kind = message.get("type") or ("text" if message.get("text") else "")
        body = Markup()
        attachments = []
        keyword_text = None
        parent_wamid = None
        copy = True
        if kind == "text":
            text = (message.get("text") or {}).get("body") or ""
            body = self._whatsapp_to_html(text) if text else Markup()
            keyword_text = text
        elif kind in MEDIA_TYPES:
            media = message.get(kind) or {}
            caption = media.get("caption") or ""
            try:
                attachment = self._whatsapp_download_media(gateway, kind, media)
            except Exception as exc:
                _logger.info(
                    "WhatsApp %s of message %s could not be downloaded: %s",
                    kind,
                    message.get("id"),
                    QUERY_STRING.sub("", str(exc)),
                )
                attachment = None
                note = self.env._("(The %(type)s could not be downloaded.)", type=kind)
                caption = f"{caption} {note}" if caption else note
            if attachment:
                attachments.append(attachment)
            body = self._whatsapp_to_html(caption) if caption else Markup()
        elif kind == "location":
            location = message.get("location") or {}
            label = location.get("name") or location.get("address") or "Location"
            body = Markup(
                '<a target="_blank" rel="noopener noreferrer" '
                'href="https://www.openstreetmap.org/?mlat=%s&amp;mlon=%s">%s</a>'
            ) % (location.get("latitude"), location.get("longitude"), label)
        elif kind == "button":
            keyword_text = (message.get("button") or {}).get("text") or ""
            body = escape(keyword_text)
        elif kind == "interactive":
            interactive = message.get("interactive") or {}
            reply = (
                interactive.get("button_reply") or interactive.get("list_reply") or {}
            )
            keyword_text = reply.get("title") or ""
            body = escape(keyword_text)
        elif kind == "reaction":
            reaction = message.get("reaction") or {}
            if not reaction.get("emoji"):
                return None
            body = escape(reaction["emoji"])
            parent_wamid = reaction.get("message_id")
        elif kind == "contacts":
            lines = []
            for shared in message.get("contacts") or []:
                name = (shared.get("name") or {}).get("formatted_name") or ""
                phones = ", ".join(
                    p.get("phone") or p.get("wa_id") or ""
                    for p in shared.get("phones") or []
                )
                lines.append(f"{name}: {phones}" if phones else name)
            body = plaintext2html("\n".join(lines)) if lines else Markup()
        else:
            detail = message.get(kind) if kind else None
            shown = (detail.get("type") if isinstance(detail, dict) else None) or (
                kind or "unknown"
            )
            body = escape(
                self.env._(
                    "(Message of type %(type)s that cannot be shown here.)", type=shown
                )
            )
            copy = kind != "system"
        notes = [
            "[{}] {}".format(
                error.get("code"),
                (error.get("error_data") or {}).get("details")
                or error.get("title")
                or "",
            )
            for error in message.get("errors") or []
            if isinstance(error, dict)
        ]
        if notes:
            note = self.env._(
                "(WhatsApp could not deliver part of this message: %(errors)s)",
                errors="; ".join(notes),
            )
            if body.endswith("</p>"):
                body = Markup("%s %s</p>") % (Markup(body[:-4]), note)
            elif body:
                body = Markup("%s %s") % (body, note)
            else:
                body = escape(note)
        if not body and not attachments:
            return None
        return body, attachments, keyword_text, parent_wamid, copy

    def _whatsapp_download_media(self, gateway, kind, media):
        headers = {"Authorization": f"Bearer {gateway.token}"}
        media_id = media.get("id")
        info = media
        if media_id:
            response = requests.get(
                GRAPH_URL.format(version=gateway.whatsapp_version, path=media_id),
                headers=headers,
                timeout=10,
                proxies=self._get_proxies(),
            )
            response.raise_for_status()
            info = response.json()
        url = info.get("url")
        if not url:
            raise ValueError("no media url")
        response = requests.get(
            url, headers=headers, timeout=10, proxies=self._get_proxies()
        )
        response.raise_for_status()
        mimetype = info.get("mime_type") or media.get("mime_type") or ""
        attachment_info = {"voice": True} if "audio/" in mimetype else {}
        extension = mimetypes.guess_extension(mimetype.split(";")[0].strip()) or ""
        return (
            media.get("filename") or f"{media_id or kind}{extension}",
            response.content,
            attachment_info,
        )

    def _whatsapp_apply_keyword(self, gateway, channel, phone, bsuid, text, date):
        """R36: a message made only of a keyword records the consent."""
        word = normalize_keyword(text)
        if not word:
            return
        if word in gateway._whatsapp_keywords("opt_out"):
            state = "opt_out"
        elif word in gateway._whatsapp_keywords("opt_in"):
            state = "opt_in"
        else:
            return
        self.env["mail.whatsapp.consent"]._whatsapp_record(
            gateway.company_id,
            phone,
            bsuid,
            {"state": state, "source": "customer_message", "change_date": date},
        )
        if state == "opt_out" and gateway.whatsapp_optout_reply:
            channel.sudo().with_context(no_gateway_notification=False).message_post(
                body=gateway.whatsapp_optout_reply,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
            )

    def _whatsapp_receive_status(self, gateway, info):
        status = info.get("status")
        wamid = info.get("id")
        if status not in STATUSES or not wamid:
            return
        notifications = (
            self.env["mail.notification"]
            .sudo()
            .search(
                [
                    ("notification_type", "=", "gateway"),
                    ("gateway_message_id", "=", wamid),
                    ("gateway_channel_id.gateway_id", "=", gateway.id),
                ]
            )
        )
        if not notifications:
            return
        if status != "failed":
            updated = notifications._set_whatsapp_status(status)
            if updated:
                updated.mail_message_id._notify_message_notification_update()
            return
        failures = info.get("errors") or []
        reasons = []
        for error in failures:
            details = (error.get("error_data") or {}).get("details")
            reasons.append(
                f"[{error.get('code')}] "
                f"{details or error.get('message') or error.get('title') or ''}"
            )
        code = failures[0].get("code") if failures else None
        notifications.write(
            {
                "notification_status": "exception",
                "failure_type": "unknown",
                "failure_reason": "\n".join(reasons) or self.env._("Not delivered"),
                "whatsapp_error_code": code or False,
                "whatsapp_failure_class": errors.error_class(code)
                if code is not None
                else errors.PERMANENT,
                "whatsapp_next_retry_date": False,
            }
        )
        notifications.mail_message_id._notify_message_notification_update()
        channel = notifications.gateway_channel_id[:1]
        self._whatsapp_after_error(
            gateway, channel, notifications.whatsapp_template_id[:1], code
        )

    def _whatsapp_after_error(self, gateway, channel, template, code):
        """R29 and R38."""
        state = errors.TEMPLATE_STATE_BY_CODE.get(code)
        if state and template:
            template.sudo().state = state
        if code == errors.MARKETING_STOPPED_CODE and channel:
            phone, bsuid = channel._whatsapp_recipient()
            self.env["mail.whatsapp.consent"]._whatsapp_record(
                gateway.company_id,
                phone,
                bsuid,
                {"marketing_stopped": True, "source": "delivery_error"},
            )

    def _whatsapp_receive_preferences(self, gateway, value):
        """R37: Meta's marketing preference."""
        for preference in value.get("user_preferences") or []:
            self._whatsapp_isolated(
                preference.get("user_id"),
                self._whatsapp_apply_preference,
                gateway,
                preference,
            )

    def _whatsapp_apply_preference(self, gateway, preference):
        if preference.get("category") != "marketing_messages":
            return
        choice = preference.get("value")
        if choice not in ("stop", "resume"):
            return
        phone = _digits(preference.get("wa_id"))
        values = {"marketing_stopped": choice == "stop", "source": "whatsapp_setting"}
        if preference.get("timestamp"):
            values["change_date"] = _timestamp(preference["timestamp"])
        self.env["mail.whatsapp.consent"]._whatsapp_record(
            gateway.company_id,
            f"+{phone}" if phone else False,
            preference.get("user_id") or False,
            values,
        )

    def _whatsapp_receive_template_status(self, gateway, value):
        """R28: template status events."""
        template_uid = value.get("message_template_id")
        event = str(value.get("event") or "").lower()
        if not template_uid:
            return
        domain = [("template_uid", "=", str(template_uid))]
        if gateway.whatsapp_account_id:
            domain += [
                ("gateway_id.gateway_type", "=", "whatsapp"),
                ("gateway_id.whatsapp_account_id", "=", gateway.whatsapp_account_id),
            ]
        else:
            domain += [("gateway_id", "=", gateway.id)]
        Template = self.env["mail.whatsapp.template"].sudo()
        templates = Template.search(domain)
        if not templates:
            _logger.info("WhatsApp template event for unknown template ignored")
            return
        states = {key for key, _label in Template._fields["state"].selection}
        if event in states - {"draft"}:
            templates.write({"state": event})
        else:
            _logger.info(
                "WhatsApp template %s: event %s, state unchanged",
                templates[0].template_name,
                event,
            )

    # ------------------------------------------------------------------
    # Sending (R9, R14, R21, R23, R26, R29, R34, R38, R53-R56)
    # ------------------------------------------------------------------
    def _send_payload(
        self, channel, body=False, media_id=False, media_type=False, media_name=False
    ):
        payload = super()._send_payload(
            channel,
            body=body,
            media_id=media_id,
            media_type=media_type,
            media_name=media_name,
        )
        if payload:
            payload.pop("to", None)
            payload.update(self._whatsapp_address(channel))
        return payload

    def _whatsapp_address(self, channel):
        """R9: `to` with a + for numbers, `recipient` for BSUIDs."""
        token = channel.gateway_channel_token or ""
        if token.isdigit():
            return {"to": f"+{token}"}
        return {"recipient": token}

    def _whatsapp_block(self, gateway, channel, template, free_form):
        """Reason, code and class of a send that must not reach Meta."""
        phone, bsuid = channel._whatsapp_recipient()
        if template and template.category == "authentication" and not phone:
            return WhatsAppSendError(
                self.env._(
                    "An authentication template needs a phone number; this "
                    "WhatsApp user is known only by their user ID."
                )
            )
        if free_form and not channel._whatsapp_window_open():
            return WhatsAppSendError(
                self.env._(
                    "The 24-hour service window is closed. Send an approved "
                    "template instead."
                ),
                errors.WINDOW_CLOSED_CODE,
                errors.WINDOW,
            )
        if template:
            Consent = self.env["mail.whatsapp.consent"]
            consent = Consent._whatsapp_find(gateway.company_id, phone, bsuid)
            reason = Consent._whatsapp_block_reason(gateway, consent, template)
            if reason:
                return WhatsAppSendError(reason, None, errors.CONSENT)
        return None

    def _whatsapp_template_of(self, notification):
        template_id = self.env.context.get("whatsapp_template_id")
        if template_id:
            return self.env["mail.whatsapp.template"].sudo().browse(template_id)
        return notification.whatsapp_template_id

    def _send(
        self,
        gateway,
        record,
        auto_commit=False,
        raise_exception=False,
        parse_mode=False,
    ):
        for notification in record.sudo():
            self._whatsapp_deliver(
                gateway.sudo(),
                notification,
                self._whatsapp_template_of(notification),
                raise_exception=raise_exception,
            )
        if auto_commit is True:
            # pylint: disable=invalid-commit
            self.env.cr.commit()

    def _whatsapp_main_payload(self, gateway, notification, template):
        channel = notification.gateway_channel_id
        body = self._get_message_body(notification)
        if not template and not html2plaintext(body or "").strip():
            return None
        service = self.with_context(whatsapp_template_id=template.id or False)
        if template:
            # R26: values in the recipient's language
            partner = channel._get_gateway_partner()
            if partner.lang:
                service = service.with_context(lang=partner.lang)
            document = notification.mail_message_id.gateway_message_id
            res_id = self.env.context.get("res_id")
            if not res_id and document.model == template.model:
                res_id = document.res_id
            service = service.with_context(res_id=res_id, default_res_id=res_id)
        return service._send_payload(channel, body=body or " ")

    def _whatsapp_post(self, gateway, payload):
        response = requests.post(
            GRAPH_URL.format(
                version=gateway.whatsapp_version,
                path=f"{gateway.whatsapp_from_phone}/messages",
            ),
            headers={"Authorization": f"Bearer {gateway.token}"},
            json=payload,
            timeout=10,
            proxies=self._get_proxies(),
        )
        response.raise_for_status()
        return response.json()["messages"][0]["id"]

    def _whatsapp_upload(self, gateway, channel, attachment):
        kinds = self._get_whatsapp_mimetype_kind()
        if attachment.mimetype not in kinds:
            raise WhatsAppSendError(
                self.env._(
                    "Files of type %(mimetype)s cannot be sent by WhatsApp.",
                    mimetype=attachment.mimetype,
                )
            )
        encoder = requests_toolbelt.multipart.encoder.MultipartEncoder(
            fields={
                "file": (attachment.name, attachment.raw, attachment.mimetype),
                "messaging_product": "whatsapp",
            },
        )
        response = requests.post(
            GRAPH_URL.format(
                version=gateway.whatsapp_version,
                path=f"{gateway.whatsapp_from_phone}/media",
            ),
            headers={
                "Authorization": f"Bearer {gateway.token}",
                "content-type": encoder.content_type,
            },
            data=encoder,
            timeout=10,
            proxies=self._get_proxies(),
        )
        response.raise_for_status()
        return self._send_payload(
            channel,
            media_id=response.json()["id"],
            media_type=kinds[attachment.mimetype],
            media_name=attachment.name,
        )

    def _whatsapp_error(self, exc):
        """R53: class an error answer by its `error.code`."""
        if isinstance(exc, WhatsAppSendError):
            return exc
        response = getattr(exc, "response", None)
        if response is not None:
            try:
                error = (response.json() or {}).get("error") or {}
            except ValueError:
                error = {}
            if error.get("code") is not None:
                code = error["code"]
                details = (error.get("error_data") or {}).get("details") or error.get(
                    "message", ""
                )
                return WhatsAppSendError(
                    f"[{code}] {details}", code, errors.error_class(code)
                )
            return WhatsAppSendError(
                QUERY_STRING.sub("", str(exc)),
                None,
                errors.TEMPORARY if response.status_code >= 500 else errors.PERMANENT,
            )
        if isinstance(
            exc, (requests.exceptions.Timeout, requests.exceptions.ConnectionError)
        ):
            return WhatsAppSendError(
                QUERY_STRING.sub("", str(exc)), None, errors.TEMPORARY
            )
        return WhatsAppSendError(QUERY_STRING.sub("", str(exc)))

    def _whatsapp_deliver(
        self, gateway, notification, template, retry=False, raise_exception=False
    ):
        """Send one notification to Meta, or record why it was not sent."""
        notification = notification.sudo()
        template = template.sudo() if template else self.env["mail.whatsapp.template"]
        channel = notification.gateway_channel_id
        attachments = notification.mail_message_id.attachment_ids
        failure = None
        wamid = None
        payload = notification.whatsapp_request if retry else None
        try:
            if payload is None:
                payload = self._whatsapp_main_payload(gateway, notification, template)
            free_form = bool(attachments) or bool(
                payload and payload.get("type") != "template"
            )
            if payload and payload.get("type") == "template" and not template:
                template = (
                    self.env["mail.whatsapp.template"]
                    .sudo()
                    .search(
                        [
                            ("gateway_id", "=", gateway.id),
                            ("template_name", "=", payload["template"]["name"]),
                        ],
                        limit=1,
                    )
                )
            failure = self._whatsapp_block(gateway, channel, template, free_form)
            if not failure:
                if payload:
                    wamid = self._whatsapp_post(gateway, payload)
                for attachment in attachments:
                    sent = self._whatsapp_post(
                        gateway, self._whatsapp_upload(gateway, channel, attachment)
                    )
                    wamid = wamid or sent
        except Exception as exc:
            failure = self._whatsapp_error(exc)
        values = {"whatsapp_request": payload or False}
        if template:
            values["whatsapp_template_id"] = template.id
        if failure:
            values.update(self._whatsapp_failure_values(notification, failure, retry))
        elif wamid:
            values.update(
                {
                    "notification_status": "sent",
                    "failure_type": False,
                    "failure_reason": False,
                    "gateway_message_id": wamid,
                    "whatsapp_error_code": False,
                    "whatsapp_failure_class": False,
                    "whatsapp_next_retry_date": False,
                }
            )
        targets = notification._whatsapp_siblings() if retry else notification
        targets.write(values)
        if failure:
            _logger.info(
                "WhatsApp message of notification %s not sent: %s",
                notification.id,
                failure.reason,
            )
            self._whatsapp_after_error(gateway, channel, template, failure.code)
            if raise_exception:
                raise MailDeliveryException(
                    self.env._("Unable to send the WhatsApp message")
                ) from failure
        return not failure

    def _whatsapp_failure_values(self, notification, failure, retry):
        values = {
            "notification_status": "exception",
            "failure_type": "unknown",
            "failure_reason": failure.reason,
            "whatsapp_error_code": failure.code or False,
            "whatsapp_failure_class": failure.klass,
            "whatsapp_next_retry_date": False,
        }
        count = notification.whatsapp_retry_count if retry else 0
        if failure.klass == errors.TEMPORARY and count < MAX_RETRIES:
            count += 1
            next_date = fields.Datetime.now() + timedelta(
                minutes=errors.RETRY_DELAYS[count - 1]
            )
            values.update(
                {
                    "whatsapp_retry_count": count,
                    "whatsapp_next_retry_date": next_date,
                    "failure_reason": self.env._(
                        "Retrying (attempt %(attempt)s of %(total)s) at %(time)s",
                        attempt=count,
                        total=MAX_RETRIES,
                        time=format_datetime(self.env, next_date),
                    )
                    + "\n"
                    + failure.reason,
                }
            )
        elif not retry:
            values["whatsapp_retry_count"] = 0
        return values

    def _get_send_failure_reason(self, exc):
        return self._whatsapp_error(exc).reason
