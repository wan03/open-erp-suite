# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import re
import unicodedata
from datetime import datetime, time, timedelta

from pytz import utc

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools import email_normalize

SLUG_MAX = 64
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def normalize_slug(value):
    """R25: lowercase ASCII letters, digits and single hyphens.

    Accents are removed, any other character becomes a hyphen, hyphens are
    collapsed and trimmed, and the result is cut to 64 characters.
    """
    if not value:
        return False
    ascii_value = (
        unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    )
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value.lower()).strip("-")
    slug = slug[:SLUG_MAX].strip("-")
    return slug or False


class ResourceBookingType(models.Model):
    _name = "resource.booking.type"
    _inherit = ["resource.booking.type", "website.published.multi.mixin"]

    _public_slug_unique = models.Constraint(
        "UNIQUE(public_slug)",
        "Another booking type already uses this page address.",
    )
    _max_future_bookings_per_email_not_negative = models.Constraint(
        "CHECK (max_future_bookings_per_email >= 0)",
        "The number of future bookings per email cannot be negative.",
    )

    # R25
    public_slug = fields.Char(
        string="Page address",
        copy=False,
        index=True,
        help="Last part of the address of the booking page: lowercase letters, "
        "digits and hyphens. Filled from the name when left empty.",
    )
    public_intro = fields.Html(
        string="Intro",
        translate=True,
        sanitize=True,
        help="Shown at the top of the booking page.",
    )
    public_after_text = fields.Html(
        string="Text after booking",
        translate=True,
        sanitize=True,
        help="Shown once the booking is made, and in the confirmation email.",
    )
    public_combination_choice = fields.Boolean(
        string="Visitor chooses who",
        help="Let the visitor choose the person or resource to book. Otherwise "
        "the first free one is assigned.",
    )
    public_organizer_id = fields.Many2one(
        comodel_name="res.users",
        string="Organiser when no person is booked",
        domain=[("share", "=", False)],
        help="Organises the meetings of website bookings whose resources "
        "include no person with a user.",
    )
    phone_requirement = fields.Selection(
        selection=[
            ("hidden", "Not asked"),
            ("optional", "Optional"),
            ("required", "Required"),
        ],
        string="Phone",
        default="optional",
        required=True,
    )
    max_future_bookings_per_email = fields.Integer(
        string="Future bookings per email",
        default=3,
        help="How many future bookings of this type one email address may hold. "
        "0 means no limit.",
    )
    booking_emails = fields.Boolean(
        default=True,
        help="Send the people who book a confirmation, change, cancellation and "
        "reminder emails with a calendar file, instead of the calendar's "
        "own invitations.",
    )
    reminder_ids = fields.One2many(
        comodel_name="resource.booking.reminder",
        inverse_name="type_id",
        string="Reminders",
        copy=True,
    )

    # Publishing (R25, R26)

    @api.depends("public_slug")
    def _compute_website_url(self):
        result = super()._compute_website_url()
        for booking_type in self:
            booking_type.website_url = (
                f"/booking/{booking_type.public_slug}"
                if booking_type.public_slug
                else "#"
            )
        return result

    @api.depends_context("uid")
    def _compute_can_publish(self):
        """R26: only booking managers publish or unpublish."""
        can_publish = self.env.user.has_group("resource_booking.group_manager")
        for booking_type in self:
            booking_type.can_publish = can_publish

    def _get_can_publish_error_message(self):
        return self.env._("Only booking managers can publish booking types.")

    @api.constrains(
        "is_published", "public_slug", "combination_rel_ids", "public_organizer_id"
    )
    def _check_publishable(self):
        """R26: what a published type needs."""
        for booking_type in self.filtered("is_published"):
            missing = booking_type._website_missing_to_publish()
            if missing:
                raise ValidationError(
                    self.env._(
                        "%(type)s cannot be published: %(missing)s",
                        type=booking_type.display_name,
                        missing="; ".join(missing),
                    )
                )

    def _website_missing_to_publish(self):
        self.ensure_one()
        missing = []
        if not self.public_slug:
            missing.append(self.env._("it needs a page address"))
        combinations = self.sudo().combination_rel_ids.combination_id
        if not combinations:
            missing.append(self.env._("it needs at least one resource combination"))
        elif not self.public_organizer_id and any(
            not combination._website_person_users() for combination in combinations
        ):
            missing.append(
                self.env._(
                    "a combination books no person with a user, so the type "
                    "needs an organiser"
                )
            )
        return missing

    @api.model
    def _website_slug_taken(self, slug):
        return bool(
            self.with_context(active_test=False)
            .sudo()
            .search_count([("public_slug", "=", slug)], limit=1)
        )

    @api.model
    def _website_slug_from_name(self, name):
        """R25: a free address made from a name (a number is added when the
        name gives an address already used, so that copies can be saved)."""
        base = normalize_slug(name) or "booking"
        slug, number = base, 1
        while self._website_slug_taken(slug):
            number += 1
            suffix = f"-{number}"
            slug = base[: SLUG_MAX - len(suffix)].strip("-") + suffix
        return slug

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("public_slug"):
                vals["public_slug"] = normalize_slug(vals["public_slug"])
            if not vals.get("public_slug"):
                vals["public_slug"] = self._website_slug_from_name(vals.get("name"))
        return super().create(vals_list)

    def write(self, vals):
        if "public_slug" in vals:
            vals = dict(vals, public_slug=normalize_slug(vals["public_slug"]))
        return super().write(vals)

    # Which types a website shows (R28, R82)

    @api.model
    def _website_domain(self, website):
        return Domain.AND(
            [
                [("active", "=", True), ("is_published", "=", True)],
                [("website_id", "in", [False, website.id])],
                [("company_id", "in", [False, website.company_id.id])],
                [("public_slug", "!=", False)],
            ]
        )

    @api.model
    def _website_find(self, website, slug):
        """R28: the type shown on `website` at `slug`, as superuser, or an
        empty recordset."""
        if not slug or not SLUG_RE.match(slug):
            return self.browse()
        return self.sudo().search(
            Domain.AND([self._website_domain(website), [("public_slug", "=", slug)]]),
            limit=1,
        )

    # Slots (R29-R34, R39)

    def _website_tz(self):
        return self._policy_tz()

    def _website_probe(self, combination=None, seat_count=1, booking=None):
        """A booking to list slots for: the real `booking` when rescheduling,
        else a new one with the chosen combination (R33) or automatic
        assignment."""
        self.ensure_one()
        if booking:
            return booking
        values = {
            "type_id": self.id,
            "duration": self.duration,
            "seat_count": max(seat_count or 1, 1),
            "combination_auto_assign": not combination,
        }
        if combination:
            values["combination_id"] = combination.id
        return self.env["resource.booking"].new(values)

    def _website_slots(
        self, start_dt, end_dt, combination=None, seat_count=1, booking=None
    ):
        """R11, R32: offered starts between two aware datetimes, as a dict of
        aware UTC start to seats left (1 for types without seats).

        With `booking`, the slots are those it may move to (R51): its own
        meeting and seats are not counted.
        """
        self.ensure_one()
        probe = self._website_probe(combination, seat_count, booking)
        seats = probe._get_available_slot_seats(start_dt, end_dt)
        return {start.astimezone(utc): left for start, left in seats.items()}

    def _website_slot_offered(
        self, start, combination=None, seat_count=1, booking=None
    ):
        """R39: whether a naive UTC start is offered now for `seat_count`
        seats."""
        self.ensure_one()
        tz = self._website_tz()
        aware = utc.localize(start)
        day_start = tz.localize(datetime.combine(aware.astimezone(tz).date(), time()))
        slots = self._website_slots(
            day_start,
            day_start + timedelta(days=1, hours=self.duration),
            combination=combination,
            seat_count=seat_count,
            booking=booking,
        )
        return slots.get(aware, 0) >= max(seat_count or 1, 1)

    def _website_last_date(self):
        """R31: the last date (type zone) a slot may start on, or None."""
        self.ensure_one()
        horizon_end = self._policy_horizon_end()
        if not horizon_end:
            return None
        tz = self._website_tz()
        return (utc.localize(horizon_end).astimezone(tz) - timedelta(seconds=1)).date()

    # Booking from the website (R40-R43)

    def _website_count_future(self, email):
        """R40: active future bookings of this type held by `email`."""
        self.ensure_one()
        normalized = email_normalize(email)
        if not normalized:
            return 0
        return (
            self.env["resource.booking"]
            .sudo()
            .search_count(
                [
                    ("type_id", "=", self.id),
                    ("active", "=", True),
                    ("start", ">", fields.Datetime.now()),
                    ("partner_ids.email_normalized", "=", normalized),
                ]
            )
        )

    def _website_limit_reached(self, email):
        self.ensure_one()
        limit = self.max_future_bookings_per_email
        return bool(limit) and self._website_count_future(email) >= limit

    def _website_partner(self, values):
        """R41: the partner a booking from the website is for."""
        self.ensure_one()
        Partner = self.env["res.partner"].sudo()
        if values.get("partner_id"):
            return Partner.browse(values["partner_id"])
        normalized = email_normalize(values["email"])
        company = self.company_id
        partner = Partner.search(
            [
                ("email_normalized", "=", normalized),
                ("company_id", "in", [False, company.id] if company else [False]),
            ],
            order="id",
            limit=1,
        )
        if partner:
            return partner
        return Partner.create(
            {
                "name": values["name"],
                "email": values["email"],
                "phone": values.get("phone") or False,
                "tz": values.get("tz") or False,
                "lang": values.get("lang") or False,
                "company_id": company.id or False,
            }
        )

    def _website_organizer(self, combination):
        """R42: the first person of the combination with an active internal
        user, else the type's organiser."""
        self.ensure_one()
        users = combination._website_person_users()
        return users[:1] or self.public_organizer_id

    def _website_book(self, values):
        """R41-R43: book this type from the website.

        ``values`` are already validated by the page:

        - ``start``: naive UTC datetime of an offered slot;
        - ``partner_id``: the logged-in user's partner, or else ``name``,
          ``email`` and ``phone`` of the visitor;
        - ``tz``: the display zone; ``lang``: the website's language;
        - ``seat_count``; ``combination_id``: the combination chosen by the
          visitor (R33), if any;
        - ``answers``: answers cleaned by ``_validate_answers`` (R20).

        Raises ``ValidationError`` when the slot cannot be booked any more
        (R43); then nothing is kept.
        """
        self.ensure_one()
        booking_type = self.sudo().with_context(
            using_portal=True, tz=self._website_tz().zone
        )
        Booking = booking_type.env["resource.booking"]
        chosen = Booking.combination_id.browse(values.get("combination_id"))
        seat_count = max(int(values.get("seat_count") or 1), 1)
        with self.env.cr.savepoint():
            partner = booking_type._website_partner(values)
            combination = chosen
            if not combination:
                probe = Booking.new(
                    {
                        "type_id": booking_type.id,
                        "partner_ids": [Command.set(partner.ids)],
                        "start": values["start"],
                        "duration": booking_type.duration,
                        "seat_count": seat_count,
                    }
                )
                combination = probe._get_best_combination()
                if not combination:
                    raise ValidationError(self.env._("This time is not free any more."))
            organizer = booking_type._website_organizer(combination)
            booking = Booking.with_context(
                website_resource_booking_defer_emails=True
            ).create(
                {
                    "type_id": booking_type.id,
                    "partner_ids": [Command.set(partner.ids)],
                    "seat_count": seat_count,
                    "combination_id": combination.id,
                    "combination_auto_assign": not chosen,
                    "booking_channel": "website",
                    "booker_name": values.get("name") or partner.name,
                    "booker_email": values.get("email") or partner.email,
                    "booker_phone": values.get("phone") or False,
                    "booker_tz": values.get("tz") or booking_type._website_tz().zone,
                    "user_id": organizer.id or False,
                    "start": values["start"],
                }
            )
            booking.action_confirm()
            if values.get("answers"):
                booking._set_answers(values["answers"])
            booking._portal_ensure_token()
        # R57: the confirmation goes out with the answers and the links.
        booking.with_context(
            website_resource_booking_defer_emails=False
        )._booking_emails_sync()
        return booking.with_env(self.env)
