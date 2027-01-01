# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
from datetime import timedelta
from urllib.parse import urlsplit

from babel.dates import format_date as babel_format_date
from markupsafe import Markup
from pytz import timezone, utc

from odoo import api, fields, models
from odoo.tools import html2plaintext, is_html_empty
from odoo.tools.misc import babel_locale_parse, get_lang

from odoo.addons.base.models.res_partner import _tz_get

_logger = logging.getLogger(__name__)

try:
    import vobject
except ImportError:  # pragma: no cover
    vobject = None

# Set while `resource.booking.type._website_book` builds a booking: its
# confirmation is sent once the answers and the token are stored (R42, R57).
DEFER_KEY = "website_resource_booking_defer_emails"
# Set while this module writes its own bookkeeping fields.
SYNC_GUARD_KEY = "website_resource_booking_syncing"

TEMPLATES = {
    "confirmation": "website_resource_booking.mail_template_booking_confirmation",
    "change": "website_resource_booking.mail_template_booking_change",
    "cancellation": "website_resource_booking.mail_template_booking_cancellation",
    "reminder": "website_resource_booking.mail_template_booking_reminder",
}
TIME_FORMAT = "%H:%M"
CHANNELS = [
    ("backend", "Back office"),
    ("portal", "Customer portal"),
    ("website", "Website"),
]


class ResourceBooking(models.Model):
    _inherit = "resource.booking"

    # R47
    booking_channel = fields.Selection(
        selection=CHANNELS,
        string="Channel",
        default=lambda self: self._default_booking_channel(),
        readonly=True,
        copy=False,
        help="Where the booking was made.",
    )
    booker_name = fields.Char(readonly=True, copy=False)
    booker_email = fields.Char(readonly=True, copy=False)
    booker_phone = fields.Char(readonly=True, copy=False)
    booker_tz = fields.Selection(
        selection=_tz_get,
        string="Booker's time zone",
        compute="_compute_booker_tz",
        store=True,
        readonly=False,
        precompute=True,
        help="Times in the booking emails and on the booking page are shown in "
        "this zone.",
    )
    # R58, R63
    ics_sequence = fields.Integer(
        string="Calendar file version",
        default=0,
        copy=False,
        readonly=True,
    )
    scheduled_at = fields.Datetime(
        string="Time last scheduled",
        copy=False,
        readonly=True,
        help="When the booking got its current time. Reminders whose time had "
        "already passed then are not sent.",
    )
    sent_reminder_ids = fields.Many2many(
        comodel_name="resource.booking.reminder",
        string="Reminders sent",
        copy=False,
        readonly=True,
    )
    # The start the requester was last told about (by a confirmation or a
    # change email, or the calendar file). Empty when no meeting was announced.
    notified_start = fields.Datetime(copy=False, readonly=True)

    @api.model
    def _default_booking_channel(self):
        """R47: portal users and `resource_booking`'s portal book through the
        portal; anybody else in the back office. The website sets its own."""
        if self.env.context.get("using_portal") or self.env.user.share:
            return "portal"
        return "backend"

    @api.depends("partner_ids", "type_id")
    def _compute_booker_tz(self):
        """R47: the requester's zone, else the type's."""
        for booking in self:
            if not booking.booker_tz:
                booking.booker_tz = (
                    booking.partner_ids[:1].tz
                    or booking.type_id.resource_calendar_id.tz
                    or False
                )

    # Writes (R57, R59, R60, R63)

    @api.model_create_multi
    def create(self, vals_list):
        bookings = super().create(vals_list)
        bookings._booking_emails_sync()
        return bookings

    def write(self, vals):
        result = super().write(vals)
        if not self.env.context.get(SYNC_GUARD_KEY):
            self._booking_emails_sync()
        return result

    def _booking_write_own(self, vals):
        """Write this module's bookkeeping fields, without starting a sync."""
        return self.with_context(**{SYNC_GUARD_KEY: True}).sudo().write(vals)

    def _booking_is_cart_hold(self):
        """Whether the booking is only held for an unpaid shop cart.

        `website_sale_resource_booking` (not a dependency) sets `expiration`
        on the bookings of a cart and clears it when the order is confirmed.
        """
        self.ensure_one()
        return "expiration" in self._fields and bool(self.expiration)

    def _booking_emails_sync(self):
        """Tell the requesters what changed about the meeting of their booking.

        Idempotent: compares the meeting's start with the start they were
        last told about (`notified_start`).

        - a booking that gets a meeting gets a confirmation (R57);
        - a booking whose meeting moved gets a change email (R59);
        - a booking that lost its meeting other than by `action_unschedule`
          gets a cancellation (R60);
        - a booking held for an unpaid shop cart gets nothing until the order
          is confirmed.
        """
        if self.env.context.get(DEFER_KEY) or self.env.context.get(SYNC_GUARD_KEY):
            return
        now = fields.Datetime.now()
        for booking in self.sudo().with_context(active_test=False).exists():
            if not booking.notified_start and booking._booking_is_cart_hold():
                continue
            scheduled = booking.active and booking.meeting_id and booking.start
            if scheduled and not booking.notified_start:
                vals = {
                    "notified_start": booking.start,
                    "scheduled_at": now,
                    "sent_reminder_ids": [fields.Command.clear()],
                }
                if booking.scheduled_at:
                    # Scheduled again after being unscheduled (R58).
                    vals["ics_sequence"] = booking.ics_sequence + 1
                booking._booking_write_own(vals)
                booking._booking_send_email_if_on("confirmation")
            elif scheduled and booking.notified_start != booking.start:
                old_start = booking.notified_start
                booking._booking_write_own(
                    {
                        "notified_start": booking.start,
                        "scheduled_at": now,
                        "sent_reminder_ids": [fields.Command.clear()],
                        "ics_sequence": booking.ics_sequence + 1,
                    }
                )
                booking._booking_send_email_if_on("change", old_start=old_start)
            elif not scheduled and booking.notified_start:
                booking._booking_announce_cancel()

    def _booking_announce_cancel(self):
        """R60: raise the calendar file's version, tell the requesters, and
        forget the announced start."""
        for booking in self.filtered("notified_start"):
            booking._booking_write_own({"ics_sequence": booking.ics_sequence + 1})
            booking._booking_send_email_if_on(
                "cancellation", old_start=booking.notified_start
            )
            booking._booking_write_own(
                {"notified_start": False, "sent_reminder_ids": [fields.Command.clear()]}
            )

    def action_unschedule(self):
        """R60: the cancellation email is rendered while the meeting still
        exists."""
        if not self.env.context.get(DEFER_KEY):
            self.sudo().filtered(
                lambda booking: booking.meeting_id and booking.notified_start
            )._booking_announce_cancel()
        return super().action_unschedule()

    # Emails (R56-R65)

    def _booking_send_email_if_on(self, kind, old_start=None):
        for booking in self:
            if booking.type_id.booking_emails:
                booking._booking_send_email(kind, old_start=old_start)

    def _booking_requesters(self):
        """R56: requester partners with an email."""
        return self.partner_ids.filtered("email")

    def _booking_sender(self):
        """R65: the organiser's address, else the type company's."""
        self.ensure_one()
        company = self.type_id.company_id or self.env.company
        return self.user_id.email_formatted or company.email_formatted or None

    def _booking_send_email(self, kind, old_start=None):
        """Queue the email `kind` to the requesters and log it in the chatter
        (R56, R64, R65)."""
        self.ensure_one()
        booking = self.sudo()
        template = self.env.ref(TEMPLATES[kind], raise_if_not_found=False)
        template = template.sudo() if template else template
        requesters = booking._booking_requesters()
        if not template or not requesters:
            return self.env["mail.message"]
        method = "CANCEL" if kind == "cancellation" else "REQUEST"
        ics = booking._booking_ics(method, attendees=requesters, start=old_start)
        attachments = [("booking.ics", ics)] if ics else []
        author = (
            self.user_id.partner_id
            or (self.type_id.company_id or self.env.company).partner_id
        )
        messages = self.env["mail.message"]
        for partner in requesters:
            lang = partner.lang or get_lang(self.env).code
            render_values = booking.with_context(lang=lang)._booking_mail_values(
                kind, lang, old_start=old_start
            )
            subject = template._render_field(
                "subject",
                booking.ids,
                set_lang=lang,
                add_context={"booking_mail": render_values},
            )[booking.id]
            body = template._render_field(
                "body_html",
                booking.ids,
                set_lang=lang,
                add_context={"booking_mail": render_values},
            )[booking.id]
            messages |= booking.with_context(lang=lang).message_post(
                body=body,
                subject=subject,
                author_id=author.id,
                email_from=booking._booking_sender(),
                partner_ids=partner.ids,
                message_type="comment",
                subtype_xmlid="mail.mt_comment",
                attachments=attachments,
                email_layout_xmlid="mail.mail_notification_light",
                notify_skip_followers=True,
                force_send=False,
            )
        return messages

    def _booking_base_url(self):
        """R57: the domain of the type's website, else of the first website
        of the type's company, else `web.base.url`."""
        self.ensure_one()
        booking_type = self.sudo().type_id
        website = booking_type.website_id
        if not website and booking_type.company_id:
            website = (
                self.env["website"]
                .sudo()
                .search([("company_id", "=", booking_type.company_id.id)], limit=1)
            )
        if website and website.domain:
            return website.get_base_url().rstrip("/")
        return self.get_base_url().rstrip("/")

    def _booking_manage_path(self, suffix="", token=None):
        self.ensure_one()
        token = token or self.sudo().access_token
        return f"/booking/manage/{self.id}{suffix}?token={token}"

    def _booking_links(self):
        """R57: manage, reschedule and cancel links, with the token."""
        self.ensure_one()
        base = self._booking_base_url()
        return {
            "manage": base + self._booking_manage_path(),
            "reschedule": base + self._booking_manage_path("/reschedule"),
            "cancel": base + self._booking_manage_path("/cancel"),
        }

    def _booking_rebook_url(self):
        """R60: the type page, while the type is still published."""
        self.ensure_one()
        booking_type = self.sudo().type_id
        if not (
            booking_type.active
            and booking_type.is_published
            and booking_type.public_slug
        ):
            return False
        return self._booking_base_url() + booking_type.website_url

    # Display helpers (pages and emails)

    @api.model
    def _booking_format_when(self, start, stop, tz_name, lang_code):
        """Date, start and end time of naive UTC times in a zone and a
        language (R49, R57, R64)."""
        tz = timezone(tz_name or "UTC")
        lang = get_lang(self.env, lang_code)
        local_start = utc.localize(start).astimezone(tz)
        local_stop = utc.localize(stop).astimezone(tz) if stop else None
        # Times are shown on 24 hours (spec acceptance tests 26, 40, 47).
        time_format = TIME_FORMAT
        weekday = babel_format_date(
            local_start.date(), "EEEE", locale=babel_locale_parse(lang.code)
        )
        return {
            "weekday": weekday,
            "date": local_start.strftime(lang.date_format),
            "start": local_start.strftime(time_format),
            "stop": local_stop.strftime(time_format) if local_stop else "",
            "tz": tz.zone,
            "local_start": local_start,
        }

    def _booking_duration_text(self):
        """Duration in words (R49, R57)."""
        self.ensure_one()
        total = round((self.duration or 0.0) * 60)
        hours, minutes = divmod(total, 60)
        parts = []
        if hours == 1:
            parts.append(self.env._("1 hour"))
        elif hours:
            parts.append(self.env._("%(hours)s hours", hours=hours))
        if minutes == 1:
            parts.append(self.env._("1 minute"))
        elif minutes:
            parts.append(self.env._("%(minutes)s minutes", minutes=minutes))
        return " ".join(parts)

    def _booking_state_text(self):
        """R49: the state in words."""
        self.ensure_one()
        return {
            "confirmed": self.env._("Confirmed"),
            "scheduled": self.env._("Waiting for confirmation"),
            "canceled": self.env._("Cancelled"),
            "pending": self.env._("Not scheduled"),
        }.get(self.state, "")

    def _booking_answer_lines(self):
        """R49, R57: (label, value) of each answer, in sequence order."""
        self.ensure_one()
        return [
            (answer.question_label or "", answer.value_text or "")
            for answer in self.sudo().answer_ids.sorted(lambda a: (a.sequence, a.id))
        ]

    def _booking_mail_values(self, kind, lang, old_start=None):
        """What the email templates show (R57, R59, R60, R63)."""
        self.ensure_one()
        tz_name = self.booker_tz or self.type_id.resource_calendar_id.tz or "UTC"
        start = self.start or old_start
        duration = timedelta(hours=self.duration or 0.0)
        # A booking with no time yet has none to show (issue #242).
        when = (
            self._booking_format_when(start, start + duration, tz_name, lang)
            if start
            else None
        )
        old_when = (
            self._booking_format_when(old_start, old_start + duration, tz_name, lang)
            if old_start
            else None
        )
        booking_type = self.type_id
        after_text = booking_type.with_context(lang=lang).public_after_text
        return {
            "kind": kind,
            "name": self.booker_name or self.partner_id.name or "",
            "type_name": booking_type.with_context(lang=lang).name,
            "when": when,
            "old_when": old_when,
            "duration": self._booking_duration_text(),
            "who": self.combination_id.name or "",
            "location": self.location or "",
            "videocall": self.videocall_location or "",
            "seats": self.seat_count if booking_type.seats_per_slot > 1 else False,
            "answers": self._booking_answer_lines(),
            "after_text": after_text if not is_html_empty(after_text) else False,
            "links": self._booking_links() if self.access_token else {},
            "rebook_url": self._booking_rebook_url(),
        }

    # Calendar file (R50, R58)

    def _booking_ics_uid(self):
        """R58: stable for the life of the booking."""
        self.ensure_one()
        uuid = self.env["ir.config_parameter"].sudo().get_param("database.uuid")
        host = urlsplit(self.get_base_url()).hostname or "localhost"
        return f"resource-booking-{self.id}-{uuid}@{host}"

    def _booking_ics(self, method, attendees=None, start=None):
        """R58: an iCalendar file (RFC 5545, RFC 5546) for this booking, as
        bytes, or None when `vobject` is missing.

        ``method`` is ``REQUEST``, ``PUBLISH`` or ``CANCEL``; ``attendees``
        (partners) are listed except for ``PUBLISH``; ``start`` (naive UTC)
        replaces the booking's start, for a booking that lost its meeting.
        """
        self.ensure_one()
        if vobject is None:
            _logger.warning(
                "vobject is not installed: booking emails go without calendar file"
            )
            return None
        booking = self.sudo()
        start = booking.start or start
        if not start:
            return None
        stop = start + timedelta(hours=booking.duration or 0.0)
        meeting = booking.meeting_id
        cal = vobject.iCalendar()
        cal.add("method").value = method
        event = cal.add("vevent")
        event.add("uid").value = booking._booking_ics_uid()
        event.add("sequence").value = str(booking.ics_sequence)
        event.add("dtstamp").value = utc.localize(fields.Datetime.now())
        event.add("dtstart").value = utc.localize(start)
        event.add("dtend").value = utc.localize(stop)
        event.add("summary").value = meeting.name or booking.display_name
        description = html2plaintext(meeting.description or "").strip()
        if booking.access_token:
            manage = booking._booking_links()["manage"]
            description = f"{description}\n\n{manage}".strip()
        if description:
            event.add("description").value = description
        if booking.location:
            event.add("location").value = booking.location
        if booking.videocall_location:
            event.add("url").value = booking.videocall_location
        organizer = booking.user_id
        if organizer.email:
            node = event.add("organizer")
            node.value = f"mailto:{organizer.email}"
            node.params["CN"] = [organizer.name]
        if method != "PUBLISH":
            for partner in attendees or booking._booking_requesters():
                node = event.add("attendee")
                node.value = f"mailto:{partner.email}"
                node.params["CN"] = [partner.name]
                node.params["ROLE"] = ["REQ-PARTICIPANT"]
        event.add("status").value = "CANCELLED" if method == "CANCEL" else "CONFIRMED"
        return cal.serialize().encode()

    # Reminders (R63)

    @api.model
    def _cron_send_reminders(self):
        now = fields.Datetime.now()
        [(hours,)] = (
            self.env["resource.booking.reminder"]
            .sudo()
            ._read_group([], aggregates=["hours_before:max"])
        )
        if not hours:
            return
        bookings = self.sudo().search(
            [
                ("active", "=", True),
                ("meeting_id", "!=", False),
                ("state", "in", ["scheduled", "confirmed"]),
                ("type_id.booking_emails", "=", True),
                ("type_id.reminder_ids", "!=", False),
                ("start", ">", now),
                ("start", "<=", now + timedelta(hours=hours)),
            ],
            order="start, id",
        )
        for booking in bookings:
            due = booking._booking_due_reminders(now)
            if not due:
                continue
            try:
                with self.env.cr.savepoint():
                    booking._booking_send_email("reminder")
                    booking._booking_write_own(
                        {"sent_reminder_ids": [fields.Command.link(r.id) for r in due]}
                    )
            except Exception:
                _logger.exception(
                    "Could not send the reminder of booking %s", booking.id
                )

    def _booking_due_reminders(self, now):
        """R63: reminders of the type due now and not sent yet, skipping
        those whose time had passed when the booking got its start."""
        self.ensure_one()
        scheduled_at = self.scheduled_at or self.create_date
        due = self.env["resource.booking.reminder"]
        if self._booking_is_cart_hold():
            return due
        for reminder in self.type_id.reminder_ids - self.sent_reminder_ids:
            send_at = self.start - timedelta(hours=reminder.hours_before)
            if send_at <= now < self.start and send_at >= scheduled_at:
                due |= reminder
        return due

    # Manage page actions (R52, R53, R66)

    def _website_staff_partners(self):
        """R66: partners of the internal users booked through the
        combination."""
        self.ensure_one()
        if not self.combination_id:
            return self.env["res.partner"]
        return self.combination_id._website_person_users().partner_id

    def _website_tell_staff(self, subtype_xmlid, body):
        """R66: subscribe the booked staff, then post with `subtype_xmlid`
        so that they are notified."""
        self.ensure_one()
        booking = self.sudo()
        staff = booking._website_staff_partners()
        if staff:
            booking.message_subscribe(partner_ids=staff.ids)
        return booking.message_post(
            body=body,
            subtype_xmlid=subtype_xmlid,
            message_type="notification",
            author_id=booking.partner_id.id or None,
        )

    def _website_reschedule(self, start):
        """R52: move the booking to a naive UTC start, as the requester.

        Raises ValidationError when the time cannot be booked (nothing is
        kept)."""
        self.ensure_one()
        booking = self.sudo().with_context(
            using_portal=True, tz=self.type_id.resource_calendar_id.tz
        )
        old = booking._booking_format_when(
            booking.start, None, booking.type_id.resource_calendar_id.tz, None
        )
        with self.env.cr.savepoint():
            booking.write({"start": start})
        new = booking._booking_format_when(
            booking.start, None, booking.type_id.resource_calendar_id.tz, None
        )
        booking._website_tell_staff(
            "website_resource_booking.mt_booking_moved_by_customer",
            Markup("%s")
            % self.env._(
                "The customer moved the booking from %(old)s to %(new)s (%(tz)s).",
                old=f"{old['date']} {old['start']}",
                new=f"{new['date']} {new['start']}",
                tz=new["tz"],
            ),
        )
        return booking

    def _website_cancel(self):
        """R53, R66: cancel the booking, as the requester.

        The staff are told before `action_cancel` clears the token, so that
        notifying them does not give the cancelled booking a new one (R55)."""
        self.ensure_one()
        booking = self.sudo().with_context(
            using_portal=True, tz=self.type_id.resource_calendar_id.tz
        )
        tz_name = booking.type_id.resource_calendar_id.tz
        when = (
            booking._booking_format_when(booking.start, None, tz_name, None)
            if booking.start
            else None
        )
        body = (
            self.env._(
                "The customer cancelled the booking of %(date)s %(time)s (%(tz)s).",
                date=when["date"],
                time=when["start"],
                tz=when["tz"],
            )
            if when
            else self.env._("The customer cancelled the booking.")
        )
        with self.env.cr.savepoint():
            booking._website_tell_staff(
                "website_resource_booking.mt_booking_cancelled_by_customer",
                Markup("%s") % body,
            )
            booking.action_cancel()
        return booking
