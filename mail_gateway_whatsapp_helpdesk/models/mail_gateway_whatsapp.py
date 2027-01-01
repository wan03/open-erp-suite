# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging
import re
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext

from odoo.addons.mail_gateway_whatsapp_document.tools.text import normalize_keyword

_logger = logging.getLogger(__name__)

# R31: what stands for the text of a message without text. Fixed Spanish
# labels, as section 10.5 of the spec shows them in ticket titles whatever
# the webhook user's language.
TYPE_LABELS = {
    "image": "(imagen)",
    "audio": "(audio)",
    "video": "(video)",
    "document": "(documento)",
    "sticker": "(sticker)",
    "location": "(ubicación)",
    "contacts": "(contacto)",
}
# R20 item 3: messages that only join an open ticket
NO_NEW_TICKET_TYPES = ("reaction", "sticker", "system")
SUMMARY_LENGTH = 60
# R55: when each gateway last warned of its hourly limit, per database
UNKNOWN_LIMIT_WARNED = {}
# R44: placeholders of the texts of this module
PLACEHOLDER = re.compile(r"\{(\w+)\}")


class MailGatewayWhatsappService(models.AbstractModel):
    _inherit = "mail.gateway.whatsapp"

    # ------------------------------------------------------------------
    # Contacts for unknown numbers (R53, R60)
    # ------------------------------------------------------------------
    def _whatsapp_find_author(self, gateway, phone, bsuid, contact):
        """R53: on a support gateway, a guest author becomes a contact, so that
        its ticket has a contact."""
        author = super()._whatsapp_find_author(gateway, phone, bsuid, contact)
        incoming = self.env.context.get("whatsapp_incoming")
        if (
            incoming is None
            or not author
            or author._name != "mail.guest"
            or not self._whatsapp_support_wants_contact(gateway, phone, bsuid)
        ):
            return author
        profile = contact.get("profile") or {}
        name = profile.get("name") or profile.get("username")
        channel = self._whatsapp_find_conversation(gateway, phone, bsuid)
        partner = self._whatsapp_support_contact(gateway, channel, phone, bsuid, name)
        return partner or author

    def _whatsapp_support_wants_contact(self, gateway, phone, bsuid):
        """R53: whether a new number's message should get a contact: a
        support gateway, a message that may open a ticket, and a webhook user
        allowed to create tickets and contacts (R60)."""
        incoming = self.env.context.get("whatsapp_incoming")
        if (
            gateway.whatsapp_route != "support"
            or not gateway.whatsapp_ticket_team_id
            or self._whatsapp_support_blocked(gateway, phone, bsuid)
            or self._whatsapp_only_open_ticket(gateway, incoming)
            or not self._whatsapp_support_may_create_contact(gateway, phone, bsuid)
        ):
            return False
        return self._whatsapp_support_rights(gateway, "res.partner")

    def _whatsapp_support_may_create_contact(self, gateway, phone, bsuid):
        """R53: no contact under the policy ``conversation_only``. R55: at
        most ``whatsapp_unknown_limit_per_hour`` contacts made for unknown
        numbers of the gateway in the hour before the message; over it, a
        warning naming the gateway, once per hour."""
        if gateway.whatsapp_unknown_policy == "conversation_only":
            return False
        limit = gateway.whatsapp_unknown_limit_per_hour
        if not limit:
            return True
        incoming = self.env.context.get("whatsapp_incoming")
        date = incoming.date if incoming is not None else fields.Datetime.now()
        count = (
            self.env["res.partner"]
            .sudo()
            .with_context(active_test=False)
            .search_count(
                [
                    ("whatsapp_auto_created", "=", True),
                    ("gateway_channel_ids.gateway_id", "=", gateway.id),
                    ("whatsapp_auto_created_date", ">", date - timedelta(hours=1)),
                    ("whatsapp_auto_created_date", "<=", date),
                ]
            )
        )
        if count < limit:
            return True
        key = (self.env.cr.dbname, gateway.id)
        now = fields.Datetime.now()
        last = UNKNOWN_LIMIT_WARNED.get(key)
        if not last or now - last >= timedelta(hours=1):
            UNKNOWN_LIMIT_WARNED[key] = now
            _logger.warning(
                "WhatsApp gateway %s: %s contacts were made for unknown numbers in "
                "the last hour; new numbers stay in their conversation",
                gateway.name,
                count,
            )
        return False

    @api.model
    def _whatsapp_unknown_warned_reset(self):
        """Forget when R55 last warned (for tests)."""
        for key in [k for k in UNKNOWN_LIMIT_WARNED if k[0] == self.env.cr.dbname]:
            del UNKNOWN_LIMIT_WARNED[key]

    def _whatsapp_support_rights(self, gateway, model):
        """R60: the webhook user must be a helpdesk user and may create
        ``model``; otherwise a warning names the gateway and the right."""
        user = self.env.user
        missing = None
        if not user.has_group("helpdesk_mgmt.group_helpdesk_user"):
            missing = "helpdesk_mgmt.group_helpdesk_user"
        elif not self.env[model].has_access("create"):
            missing = f"create {model}"
        if missing:
            _logger.warning(
                "WhatsApp gateway %s: the webhook user %s lacks the right %s; the "
                "message stays in the conversation",
                gateway.name,
                user.login,
                missing,
            )
            return False
        return True

    def _whatsapp_support_contact(self, gateway, channel, phone, bsuid, name):
        """R53: a contact for a WhatsApp identity, with a contact link on the
        gateway. Named after the profile name, else the number, else the
        BSUID."""
        number = f"+{phone}" if phone else False
        if not name or (phone and name == phone):
            name = number or bsuid
        try:
            with self.env.cr.savepoint():
                partner = self.env["res.partner"].create(
                    {
                        "name": name,
                        "phone": number,
                        "company_id": False,
                        "whatsapp_auto_created": True,
                        "whatsapp_auto_created_date": self._whatsapp_message_date(),
                    }
                )
        except (AccessError, UserError) as error:
            _logger.warning(
                "WhatsApp gateway %s: the contact could not be created: %s",
                gateway.name,
                error,
            )
            return None
        token = channel.gateway_channel_token if channel else (phone or bsuid)
        self._whatsapp_create_link(partner, gateway, token, bsuid)
        return partner

    # ------------------------------------------------------------------
    # Which document gets the message (R20-R25)
    # ------------------------------------------------------------------
    def _whatsapp_support_blocked(self, gateway, phone, bsuid):
        """R56: a number blocked for support in the gateway's company; its
        messages stay in the conversation only."""
        if not phone and not bsuid:
            return False
        consent = self.env["mail.whatsapp.consent"]._whatsapp_find(
            gateway.company_id, f"+{phone}" if phone else False, bsuid
        )
        return bool(consent.support_blocked)

    def _whatsapp_reply_document(
        self, gateway, channel, quoted, author, phone, bsuid, contact
    ):
        """R20 item 1: nothing but the conversation for a blocked identity."""
        if self._whatsapp_support_blocked(gateway, phone, bsuid):
            return None
        return super()._whatsapp_reply_document(
            gateway, channel, quoted, author, phone, bsuid, contact
        )

    def _whatsapp_only_open_ticket(self, gateway, incoming):
        """R20 items 2 and 3, R57: a consent keyword, a reaction, a sticker or
        a system message may join an open ticket but never opens one."""
        if incoming is None:
            return False
        if incoming.kind in NO_NEW_TICKET_TYPES:
            return True
        word = normalize_keyword(incoming.keyword_text or "")
        return bool(word) and (
            word in gateway._whatsapp_keywords("opt_out")
            or word in gateway._whatsapp_keywords("opt_in")
        )

    def _whatsapp_incoming_document_support(
        self, gateway, channel, author, phone, bsuid, contact
    ):
        """R20-R25 on a gateway whose route is ``support``."""
        team = gateway.whatsapp_ticket_team_id
        if not team or not author or author._name != "res.partner":
            # an unknown number without contact (R53, R55, R60)
            return None
        if not self._whatsapp_support_rights(gateway, "helpdesk.ticket"):
            return None
        incoming = self.env.context.get("whatsapp_incoming")
        try:
            with self.env.cr.savepoint():
                ticket = self._whatsapp_ticket_for(
                    gateway, team, channel, author, incoming
                )
                if ticket:
                    channel._whatsapp_set_document(ticket)
        except (AccessError, UserError) as error:
            _logger.warning(
                "WhatsApp gateway %s: the webhook user could not handle a ticket: %s",
                gateway.name,
                error,
            )
            self.env.invalidate_all()
            return None
        return ticket.sudo() if ticket else None

    def _whatsapp_ticket_domain(self, team, company, partner):
        """R22, R63: tickets of the contact, the team and the company."""
        return [
            ("partner_id", "=", partner.id),
            ("team_id", "=", team.id),
            ("company_id", "in", [company.id, False] if company else [False]),
        ]

    def _whatsapp_ticket_for(self, gateway, team, channel, partner, incoming):
        """R22 open ticket, R23 reopened ticket, R24 new ticket. Without
        ``incoming`` an agent asked (/soporte, R26): no exclusions, no limits,
        the transcript as description."""
        Ticket = self.env["helpdesk.ticket"].sudo()
        company = team.company_id or gateway.company_id
        domain = self._whatsapp_ticket_domain(team, company, partner)
        ticket = Ticket.search(
            domain + [("stage_id.closed", "=", False)],
            order="whatsapp_last_message_date desc nulls last, create_date desc, "
            "id desc",
            limit=1,
        )
        if ticket:
            self._whatsapp_note_event(incoming, "joined", ticket)
            return ticket.sudo(False)
        if self._whatsapp_only_open_ticket(gateway, incoming):
            return None
        closed = Ticket.search(
            domain + [("stage_id.closed", "=", True)],
            order="closed_date desc nulls last, id desc",
            limit=1,
        )
        date = incoming.date if incoming is not None else fields.Datetime.now()
        days = gateway.whatsapp_reopen_days
        if (
            closed
            and days
            and closed.closed_date
            and closed.closed_date >= date - timedelta(days=days)
        ):
            closed = closed.sudo(False)
            self._whatsapp_reopen_ticket(gateway, closed)
            self._whatsapp_note_event(incoming, "reopened", closed)
            return closed
        if incoming is not None and not self._whatsapp_may_create_ticket(
            gateway, channel, partner, incoming
        ):
            return None
        values = self._whatsapp_ticket_values(
            gateway, team, company, channel, partner, incoming
        )
        ticket = (
            self.env["helpdesk.ticket"]
            .with_context(mail_create_nosubscribe=True)
            .create(values)
        )
        if incoming is not None:
            self._whatsapp_note_event(incoming, "created", ticket, closed)
        elif closed:
            self._whatsapp_continuation_notes(ticket, closed)
        return ticket

    def _whatsapp_may_create_ticket(self, gateway, channel, partner, incoming):
        """R54: at most ``whatsapp_ticket_limit_per_day`` tickets opened by
        messages of the contact on the gateway in the 24 hours before the
        message; over it, a note in the conversation says why."""
        limit = gateway.whatsapp_ticket_limit_per_day
        if not limit:
            return True
        count = (
            self.env["helpdesk.ticket"]
            .sudo()
            .with_context(active_test=False)
            .search_count(
                [
                    ("partner_id", "=", partner.id),
                    ("whatsapp_created_by_route", "=", True),
                    ("whatsapp_channel_id.gateway_id", "=", gateway.id),
                    ("whatsapp_route_date", ">", incoming.date - timedelta(hours=24)),
                    ("whatsapp_route_date", "<=", incoming.date),
                ]
            )
        )
        if count < limit:
            return True
        service = self._whatsapp_in_user_lang()
        channel.sudo().with_context(no_gateway_notification=True).message_post(
            body=service.env._(
                "No ticket was created: this number already opened %(count)s "
                "tickets in 24 hours.",
                count=count,
            ),
            message_type="notification",
            subtype_xmlid="mail.mt_note",
        )
        return False

    def _whatsapp_message_date(self):
        """The time of the message being received, else now."""
        incoming = self.env.context.get("whatsapp_incoming")
        return incoming.date if incoming is not None else fields.Datetime.now()

    @staticmethod
    def _whatsapp_note_event(incoming, event, ticket, previous=None):
        """Tell what happened to the ticket to ``_whatsapp_after_copy`` and to
        the modules of steps 3 to 6 (acknowledgement, out-of-hours reply)."""
        if incoming is not None:
            incoming.events.append((event, ticket, previous))

    def _whatsapp_reopen_ticket(self, gateway, ticket):
        """R23: back to the gateway's reopen stage, else the team's first open
        stage."""
        stage = gateway.whatsapp_reopen_stage_id
        if not stage:
            stage = ticket.team_id._get_applicable_stages().filtered(
                lambda s: not s.closed
            )[:1]
        if stage:
            ticket.stage_id = stage

    def _whatsapp_ticket_values(
        self, gateway, team, company, channel, partner, incoming
    ):
        """R24."""
        if incoming is not None:
            summary, description = self._whatsapp_ticket_text(incoming)
        else:
            summary = self._whatsapp_last_customer_text(channel)
            description = channel._whatsapp_transcript()
        if len(summary) > SUMMARY_LENGTH:
            summary = summary[:SUMMARY_LENGTH] + "…"
        return {
            "name": f"{partner.name}: {summary}",
            "description": description,
            "team_id": team.id,
            "company_id": company.id or gateway.company_id.id or self.env.company.id,
            "partner_id": partner.id,
            "user_id": False,
            "channel_id": self.env.ref(
                "mail_gateway_whatsapp_helpdesk.helpdesk_ticket_channel_whatsapp"
            ).id,
            "whatsapp_channel_id": channel.id,
            "whatsapp_created_by_route": incoming is not None,
            "whatsapp_route_date": incoming.date if incoming is not None else False,
        }

    @staticmethod
    def _whatsapp_one_line(text):
        return " ".join((text or "").replace("\r", "\n").split("\n")).strip()

    def _whatsapp_ticket_text(self, incoming):
        """R24, R31: the title's summary and the description of a ticket made
        from a message."""
        label = TYPE_LABELS.get(incoming.kind, "")
        text = ""
        if incoming.kind not in ("location", "contacts"):
            text = self._whatsapp_one_line(html2plaintext(incoming.body or ""))
        if text:
            return text, incoming.body
        label = label or "(WhatsApp)"
        return label, Markup("<p>%s</p>") % label

    def _whatsapp_last_customer_text(self, channel):
        """R26: the summary of a ticket made by /soporte, from the latest
        customer message of the conversation."""
        messages = (
            self.env["mail.message"]
            .sudo()
            .search(
                [
                    ("model", "=", "discuss.channel"),
                    ("res_id", "=", channel.id),
                    ("message_type", "=", "comment"),
                    ("whatsapp_wamid", "!=", False),
                ],
                order="date desc, id desc",
                limit=10,
            )
        )
        for message in messages:
            author_users = message.author_id.user_ids
            if author_users and not all(author_users.mapped("share")):
                continue
            text = self._whatsapp_one_line(html2plaintext(message.body or ""))
            if text:
                return text
            if message.attachment_ids:
                return "(adjunto)"
        return "WhatsApp"

    def _whatsapp_after_copy(self, gateway, channel, document, copy_message):
        """R23 and R25: notes after the customer's message; then the
        automatic texts it calls for."""
        result = super()._whatsapp_after_copy(gateway, channel, document, copy_message)
        incoming = self.env.context.get("whatsapp_incoming")
        service = self._whatsapp_in_user_lang()
        for event, ticket, previous in incoming.events if incoming else []:
            if event == "reopened":
                ticket.sudo().message_post(
                    body=escape(
                        service.env._(
                            "Reopened by a WhatsApp message from the customer."
                        )
                    ),
                    message_type="comment",
                    subtype_xmlid="mail.mt_note",
                )
            elif event == "created" and previous:
                service._whatsapp_continuation_notes(ticket, previous)
        if incoming is not None and document._name == "helpdesk.ticket":
            service._whatsapp_auto_reply(gateway, channel, document, incoming)
        return result

    # ------------------------------------------------------------------
    # Automatic texts for a customer message (R40, R44, R52, R72, R73)
    # ------------------------------------------------------------------
    def _whatsapp_auto_reply(self, gateway, channel, ticket, incoming):
        """Issue #286: a customer gets at most one automatic text for one
        message, and none after opting out. The texts the message calls for
        are joined, in the order of spec section 12: privacy notice (R72),
        acknowledgement with the complaint period (R40, R73), out-of-hours
        reply (R52)."""
        updates = [
            update
            for event, record, update in incoming.events
            if event == "update" and record == ticket
        ]
        parts = []
        if self._whatsapp_auto_reply_allowed(gateway, channel, incoming):
            parts = self._whatsapp_auto_parts(gateway, channel, ticket.sudo(), incoming)
        texts = [text for text, _done in parts if text and text.strip()]
        if texts:
            # the text answers the message; an update it caused (a reopened
            # ticket, R23) would be a second automatic message
            if ticket._whatsapp_auto_send(text="\n\n".join(texts)):
                for _text, done in parts:
                    if done:
                        done()
            return
        for event in updates:
            ticket._whatsapp_send_update(event)

    def _whatsapp_auto_reply_allowed(self, gateway, channel, incoming):
        """No automatic text before the legal choices (section 12), for a
        consent keyword, a reaction, a sticker or a system message (R20), or
        to an identity that opted out (R76)."""
        if (
            gateway.whatsapp_route != "support"
            or not gateway._whatsapp_legal_ready()
            or self._whatsapp_only_open_ticket(gateway, incoming)
        ):
            return False
        phone, bsuid = channel._whatsapp_recipient()
        consent = self.env["mail.whatsapp.consent"]._whatsapp_find(
            gateway.company_id, phone, bsuid
        )
        return consent.state != "opt_out"

    def _whatsapp_auto_parts(self, gateway, channel, ticket, incoming):
        """The automatic texts for a message, in order, as (text, done)
        pairs: ``done`` records that the text went out."""
        opening = gateway._whatsapp_next_opening(incoming.date)
        values = {"apertura": gateway._whatsapp_format_opening(opening)}
        return [
            self._whatsapp_privacy_part(gateway, channel, ticket),
            self._whatsapp_ack_part(gateway, ticket, incoming, values),
            self._whatsapp_closed_hours_part(
                gateway, channel, ticket, incoming, opening, values
            ),
        ]

    def _whatsapp_closed_hours_part(
        self, gateway, channel, ticket, incoming, opening, values
    ):
        """R51, R52: the out-of-hours reply, once until the next opening
        time."""
        text = gateway.whatsapp_closed_hours_text
        if opening is None or not (text or "").strip():
            return (None, None)
        until = channel.sudo().whatsapp_closed_reply_until
        if until and incoming.date < until:
            return (None, None)

        def done():
            channel.sudo().whatsapp_closed_reply_until = opening or incoming.date

        return (self._whatsapp_placeholders(gateway, ticket, text, values), done)

    def _whatsapp_ack_part(self, gateway, ticket, incoming, values=None):
        """R40, R44, R73: the acknowledgement of a ticket the message opened
        (not one of /soporte or made by hand), with the complaint period."""
        created = any(
            event == "created" and record == ticket
            for event, record, _previous in incoming.events
        )
        if not created or not (gateway.whatsapp_ack_text or "").strip():
            return (None, None)
        text = self._whatsapp_placeholders(
            gateway, ticket, gateway.whatsapp_ack_text, values
        )
        if gateway.whatsapp_complaint_notice_mode == "in_ack":
            complaint = self._whatsapp_placeholders(
                gateway, ticket, gateway.whatsapp_complaint_text, values
            )
            if complaint.strip():
                text = f"{text}\n\n{complaint}"
        return (text, None)

    def _whatsapp_placeholders(self, gateway, ticket, text, values=None):
        """R44: {numero}, {empresa}, {direccion}, {apertura}, {dias}; an
        unknown placeholder is sent as written."""
        company = ticket.company_id or gateway.company_id or self.env.company
        address = ", ".join(
            part for part in (company.street, company.street2, company.city) if part
        )
        known = {
            "numero": ticket.number or "",
            "empresa": company.name or "",
            "direccion": address,
            "dias": str(gateway.whatsapp_complaint_days or ""),
            "apertura": "",
        }
        known.update(values or {})
        return PLACEHOLDER.sub(
            lambda match: known.get(match.group(1), match.group(0)), text or ""
        )

    def _whatsapp_privacy_part(self, gateway, channel, ticket):
        """R72: the privacy notice, once per identity and company."""
        if gateway.whatsapp_privacy_notice_mode != "first_contact":
            return (None, None)
        phone, bsuid = channel._whatsapp_recipient()
        Consent = self.env["mail.whatsapp.consent"]
        consent = Consent._whatsapp_find(gateway.company_id, phone, bsuid)
        if consent.privacy_notice_date:
            return (None, None)

        def done():
            Consent._whatsapp_record(
                gateway.company_id,
                phone,
                bsuid,
                {"privacy_notice_date": fields.Datetime.now()},
            )

        text = self._whatsapp_placeholders(
            gateway, ticket, gateway.whatsapp_privacy_notice_text
        )
        return (text, done)

    # ------------------------------------------------------------------
    # The basis of ticket updates on the send path (R70)
    # ------------------------------------------------------------------
    def _whatsapp_deliver(
        self, gateway, notification, template, retry=False, raise_exception=False
    ):
        """R70: the consent check knows the ticket a message is sent from and
        its conversation, also on retries."""
        message = notification.sudo().mail_message_id
        document = message if message.model != "discuss.channel" else None
        if document is None:
            document = message.gateway_message_id
        service = self
        if document and document.model == "helpdesk.ticket" and document.res_id:
            service = self.with_context(
                whatsapp_ticket_id=document.res_id,
                whatsapp_ticket_channel_id=notification.sudo().gateway_channel_id.id,
            )
        return super(MailGatewayWhatsappService, service)._whatsapp_deliver(
            gateway,
            notification,
            template,
            retry=retry,
            raise_exception=raise_exception,
        )

    def _whatsapp_in_user_lang(self):
        """Notes left by the webhook user are in that user's language (the
        webhook request itself carries none)."""
        lang = self.env.user.lang
        if not lang or lang == self.env.lang:
            return self
        return self.with_context(lang=lang)

    def _whatsapp_continuation_notes(self, ticket, previous):
        """R25: notes that tie a new ticket to the contact's previous one."""
        ticket = ticket.sudo()
        previous = previous.sudo()
        ticket.message_post(
            body=self.env._(
                "Continues from ticket %(ticket)s.",
                ticket=previous._get_html_link(title=previous.number),
            ),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        previous.message_post(
            body=self.env._(
                "The customer wrote again on WhatsApp; ticket %(ticket)s was opened.",
                ticket=ticket._get_html_link(title=ticket.number),
            ),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
