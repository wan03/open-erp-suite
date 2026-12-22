# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from markupsafe import Markup
from pytz import timezone, utc

from odoo import Command, api, fields, models
from odoo.tools import format_date
from odoo.tools.misc import clean_context

_logger = logging.getLogger(__name__)

# Set by website_resource_booking while it builds a public booking: the
# booking gets its meeting before its answers are stored, so the lead waits
# until the first write made without this key (R68, R69).
WEBSITE_DEFER_KEY = "website_resource_booking_defer_emails"
# Set while this module writes the booking itself.
SYNC_GUARD_KEY = "resource_booking_crm_lead_syncing"
# Set while a lead is created from a booking: the requester's contact is not
# changed by the lead's email and phone (R41 of website_resource_booking).
KEEP_PARTNER_KEY = "resource_booking_crm_lead_keep_partner"
# Transaction cache entry: ids of bookings whose lead was put off.
DEFERRED_KEY = "resource_booking_crm_lead_deferred"


class ResourceBooking(models.Model):
    _name = "resource.booking"
    _inherit = ["resource.booking", "utm.mixin"]

    # R73, R77
    lead_id = fields.Many2one(
        comodel_name="crm.lead",
        ondelete="set null",
        copy=False,
        index="btree_not_null",
        groups="sales_team.group_sale_salesman",
        help="The lead or opportunity made or reused for this booking.",
    )

    # Writes (R68, R74)

    @api.model_create_multi
    def create(self, vals_list):
        bookings = super().create(vals_list)
        if not self.env.context.get(SYNC_GUARD_KEY):
            bookings._crm_lead_after_change({})
        return bookings

    def write(self, vals):
        syncing = set(self.env.context.get("syncing_booking_ids") or [])
        if self.env.context.get(SYNC_GUARD_KEY) or set(self.ids) <= syncing:
            # Our own writes, and the link `resource_booking` writes while it
            # creates the meeting: the create or write that started it
            # handles the lead once the meeting exists.
            return super().write(vals)
        before = {
            booking.id: {
                "meeting": booking.meeting_id,
                "start": booking.start,
                "lead": booking.lead_id,
            }
            for booking in self.sudo()
        }
        result = super().write(vals)
        self._crm_lead_after_change(before)
        return result

    def action_cancel(self):
        """R74: tell the lead that the booking was cancelled."""
        with_lead = self.sudo().filtered(lambda booking: booking.active)
        with_lead = with_lead.filtered("lead_id")
        result = super().action_cancel()
        for booking in with_lead:
            booking._crm_lead_post(
                booking.lead_id,
                Markup(self.env._("The booking %(booking)s was cancelled."))
                % {"booking": booking._get_html_link()},
            )
        return result

    def _crm_lead_after_change(self, before):
        """Create, reuse or tell the lead after bookings were created
        (``before`` empty) or written (``before`` maps each id to its meeting,
        start and lead before the write)."""
        bookings = self.sudo().exists()
        deferred = self.env.cr.cache.setdefault(DEFERRED_KEY, set())
        if self.env.context.get(WEBSITE_DEFER_KEY):
            # The answers come later: wait for the next write (R69).
            deferred.update(bookings.filtered("meeting_id").ids)
            return
        # R68: bookings that got a meeting
        gained = bookings.filtered(
            lambda booking: booking.meeting_id
            and (
                not before.get(booking.id, {}).get("meeting") or booking.id in deferred
            )
        )
        deferred.difference_update(gained.ids)
        # R74: bookings with a lead that got another time
        moved = bookings.filtered(
            lambda booking: before.get(booking.id, {}).get("lead")
            and booking.lead_id
            and booking.meeting_id
            and booking.start
            and booking.start != before[booking.id]["start"]
        )
        gained.filtered(
            lambda booking: booking.type_id.create_lead and not booking.lead_id
        )._crm_lead_make()
        for booking in moved:
            booking._crm_lead_post(
                booking.lead_id,
                Markup(self.env._("The booking %(booking)s was moved to %(when)s."))
                % {
                    "booking": booking._get_html_link(),
                    "when": booking._crm_lead_when(),
                },
            )
        bookings._crm_lead_link_meetings()

    # Lead (R69-R73, R76)

    def _crm_lead_make(self):
        """R72, R73, R76: link each booking to an open lead of its customer or
        to a new one. A failure is noted on the booking and never stops it."""
        for booking in self.sudo():
            try:
                with self.env.cr.savepoint():
                    booking._crm_lead_make_one()
            except Exception as error:
                _logger.warning(
                    "Booking %s: the lead could not be created: %s",
                    booking.id,
                    error,
                )
                booking.with_context(**{SYNC_GUARD_KEY: True}).message_post(
                    body=Markup("%s")
                    % self.env._(
                        "The lead of this booking could not be created: %(error)s",
                        error=str(error),
                    ),
                    message_type="comment",
                    subtype_xmlid="mail.mt_note",
                    author_id=self.env.ref("base.partner_root").id,
                )

    def _crm_lead_make_one(self):
        self.ensure_one()
        booking_type = self.type_id
        lead = (
            self._crm_lead_find_open()
            if booking_type.lead_reuse
            else self.env["crm.lead"]
        )
        if lead:
            # R72
            self._crm_lead_post(
                lead,
                Markup("%s<br/>%s")
                % (
                    self.env._(
                        "New booking: %(type)s, %(when)s",
                        type=booking_type.name,
                        when=self._crm_lead_when(),
                    ),
                    self._get_html_link(),
                ),
            )
        else:
            lead = (
                self.env["crm.lead"]
                .sudo()
                .with_context(
                    clean_context(self.env.context),
                    mail_create_nosubscribe=True,
                    **{KEEP_PARTNER_KEY: True},
                )
                .create(self._crm_lead_values())
            )
            # R73
            self._crm_lead_post(
                lead,
                Markup(self.env._("Created from the booking %(booking)s."))
                % {"booking": self._get_html_link()},
            )
        self.with_context(**{SYNC_GUARD_KEY: True}).write({"lead_id": lead.id})
        self._crm_lead_link_meetings()
        return lead

    def _crm_lead_find_open(self):
        """R72: the newest active lead or opportunity, not won, of the
        requester's commercial partner or its contacts, in the type's company
        or in none."""
        self.ensure_one()
        Lead = self.env["crm.lead"].sudo().with_context(active_test=True)
        commercial = self.partner_id.commercial_partner_id
        if not commercial:
            return Lead
        company = self.type_id.company_id
        return Lead.search(
            [
                ("partner_id", "child_of", commercial.id),
                ("company_id", "in", [company.id, False]),
                "|",
                ("stage_id", "=", False),
                ("stage_id.is_won", "=", False),
            ],
            order="create_date desc, id desc",
            limit=1,
        )

    def _crm_lead_values(self):
        """R69: the values of a new lead."""
        self.ensure_one()
        booking_type = self.type_id
        partner = self.partner_id
        booker_name = self._crm_lead_booker("booker_name")
        vals = {
            "name": "{} \u2013 {}".format(
                booking_type.name, partner.name or booker_name or ""
            ),
            "type": booking_type._crm_lead_kind(),
            "partner_id": partner.id,
            "team_id": booking_type.lead_team_id.id,
            "tag_ids": [Command.set(booking_type.lead_tag_ids.ids)],
            "user_id": self._crm_lead_salesperson().id,
            "company_id": booking_type.company_id.id,
            "campaign_id": self.campaign_id.id,
            "source_id": self.source_id.id,
            "medium_id": self.medium_id.id,
            "description": self._crm_lead_description(),
        }
        # Without booker values, CRM takes them from the partner.
        for lead_field, booking_field in (
            ("contact_name", "booker_name"),
            ("email_from", "booker_email"),
            ("phone", "booker_phone"),
        ):
            value = self._crm_lead_booker(booking_field)
            if value:
                vals[lead_field] = value
        return vals

    def _crm_lead_booker(self, field_name):
        """A booker field of website_resource_booking, if installed."""
        return self[field_name] if field_name in self._fields else False

    def _crm_lead_salesperson(self):
        """R71: the type's salesperson, else the first person booked who is an
        internal salesperson, else nobody."""
        self.ensure_one()
        if self.type_id.lead_user_id:
            return self.type_id.lead_user_id
        resources = self.combination_id.resource_ids.filtered(
            lambda resource: resource.resource_type == "user"
            and resource.user_id.active
            and not resource.user_id.share
            and resource.user_id.has_group("sales_team.group_sale_salesman")
        )
        return resources.sorted("id")[:1].user_id

    def _crm_lead_when(self):
        """The start in the type time zone, as "<date> <HH:MM> (<zone>)"."""
        self.ensure_one()
        if not self.start:
            return ""
        tz_name = self.type_id.resource_calendar_id.tz or "UTC"
        start = utc.localize(self.start).astimezone(timezone(tz_name))
        return "{} {} ({})".format(
            format_date(self.env, start.date()), start.strftime("%H:%M"), tz_name
        )

    def _crm_lead_duration(self):
        minutes = round((self.duration or 0.0) * 60)
        hours, minutes = divmod(minutes, 60)
        if hours and minutes:
            return self.env._(
                "%(hours)s h %(minutes)s min", hours=hours, minutes=minutes
            )
        if hours:
            return self.env._("%(hours)s h", hours=hours)
        return self.env._("%(minutes)s min", minutes=minutes)

    def _crm_lead_description(self):
        """R69: when, how long, seats (types with seats), and the answers."""
        self.ensure_one()
        lines = [
            self.env._("Booked for: %(when)s", when=self._crm_lead_when()),
            self.env._("Duration: %(duration)s", duration=self._crm_lead_duration()),
        ]
        # Seats come from resource_booking_policy, when installed.
        if "seat_count" in self._fields and (self.type_id["seats_per_slot"] or 1) > 1:
            lines.append(self.env._("Seats: %(seats)s", seats=self.seat_count))
        description = Markup("<p>%s</p>") % Markup("<br/>").join(lines)
        return description + self._answers_block()

    def _crm_lead_link_meetings(self):
        """R73: the meeting of a booking belongs to its lead."""
        for booking in self.sudo().filtered("meeting_id"):
            lead = booking.lead_id
            if lead and booking.meeting_id.opportunity_id != lead:
                booking.meeting_id.write({"opportunity_id": lead.id})

    def _crm_lead_post(self, lead, body):
        """A note on the lead, written by the system (R72-R74)."""
        return lead.sudo().message_post(
            body=body,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
            author_id=self.env.ref("base.partner_root").id,
        )

    # Screens (R73)

    def action_open_lead(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "crm.lead",
            "res_id": self.lead_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }
