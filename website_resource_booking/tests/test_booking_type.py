# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 22, 23, 38, 65 (intro) and 66 of
specs/website_resource_booking.md, and model tests of R25, R28, R41, R42."""

from datetime import date

from lxml import etree
from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, freeze_time, tagged
from odoo.tools import mute_logger
from odoo.tools.safe_eval import safe_eval

from .common import SANTO_DOMINGO, T0, BookingCase, local

# Wednesday 2027-03-10, inside Product demo's horizon at T0.
WED = date(2027, 3, 10)


@tagged("post_install", "-at_install")
class TestBookingType(BookingCase):
    def test_22_slug(self):
        """R25 (test 22): the page address is filled from the name, typed
        values are normalised, and it is unique."""
        Type = self.env["resource.booking.type"]
        clinic = self.booking_type_factory(
            "Clínica: Evaluación inicial",
            self.c_ana,
            resource_calendar_id=self.office_hours.id,
        )
        self.assertEqual(clinic.public_slug, "clinica-evaluacion-inicial")
        clinic.public_slug = " Hello World!! "
        self.assertEqual(clinic.public_slug, "hello-world")
        self.assertEqual(clinic.website_url, "/booking/hello-world")
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                Type.create(
                    {
                        "name": "Another demo",
                        "public_slug": "product-demo",
                        "resource_calendar_id": self.office_hours.id,
                    }
                )

    def test_22_slug_copy(self):
        """R25, R24: a duplicated type gets an address of its own, so the
        copy does not break the unique constraint."""
        copy = self.demo.copy()
        self.assertTrue(copy.public_slug)
        self.assertNotEqual(copy.public_slug, self.demo.public_slug)
        self.assertFalse(copy.is_published)

    def test_23_publish_rules(self):
        """R26 (test 23): publishing needs an address, and an organiser when
        a combination has no person; only managers may publish."""
        # An unpublished type may have no address.
        self.room_hire.public_slug = False
        self.assertFalse(self.room_hire.public_slug)
        with self.assertRaises(ValidationError):
            self.room_hire.is_published = True
        self.workshop.is_published = False
        self.workshop.public_organizer_id = False
        with self.assertRaises(ValidationError):
            self.workshop.is_published = True
        no_combination = self.booking_type_factory(
            "Empty", self.env["resource.booking.combination"]
        )
        with self.assertRaises(ValidationError):
            no_combination.is_published = True
        self.room_hire.public_slug = "room-hire"
        with self.assertRaises(AccessError):
            self.room_hire.with_user(self.ana).is_published = True
        self.assertFalse(self.room_hire.with_user(self.ana).can_publish)
        self.room_hire.public_organizer_id = self.marta
        self.room_hire.with_user(self.marta).is_published = True
        self.assertTrue(self.room_hire.is_published)
        self.assertTrue(self.room_hire.with_user(self.marta).can_publish)

    def test_28_shown_on_website(self):
        """R28, R82: which types a website shows."""
        Type = self.env["resource.booking.type"]
        shown = Type.search(Type._website_domain(self.website))
        self.assertIn(self.demo, shown)
        self.assertIn(self.workshop, shown)
        self.assertNotIn(self.room_hire, shown)
        self.assertNotIn(
            self.demo, Type.search(Type._website_domain(self.other_website))
        )
        # Without website and company, every website shows it; with a
        # company, only that company's websites.
        self.demo.write({"website_id": False, "company_id": False})
        self.assertIn(self.demo, Type.search(Type._website_domain(self.other_website)))
        self.demo.company_id = self.company
        self.assertNotIn(
            self.demo, Type.search(Type._website_domain(self.other_website))
        )
        self.assertIn(self.demo, Type.search(Type._website_domain(self.website)))
        self.demo.active = False
        self.assertNotIn(self.demo, Type.search(Type._website_domain(self.website)))

    @freeze_time(T0)
    def test_38_backend_channel(self):
        """R47 (test 38): a booking made by Ana in the back office has the
        backend channel and the requester's zone."""
        partner = self.env["res.partner"].create(
            {"name": "Requester", "email": "req@example.com", "tz": "Europe/Madrid"}
        )
        booking = self._backend_book(local(WED, 10), partner, user=self.ana)
        self.assertEqual(booking.booking_channel, "backend")
        self.assertEqual(booking.booker_tz, "Europe/Madrid")
        no_tz = self.env["res.partner"].create({"name": "No zone"})
        booking = self._backend_book(local(WED, 11), no_tz, user=self.ana)
        self.assertEqual(booking.booker_tz, SANTO_DOMINGO.zone)
        portal = (
            self.env["resource.booking"]
            .with_context(using_portal=True)
            .create(
                {
                    "type_id": self.demo.id,
                    "partner_ids": [Command.set(partner.ids)],
                }
            )
        )
        self.assertEqual(portal.booking_channel, "portal")

    @freeze_time(T0)
    def test_42_website_book(self):
        """R41, R42: `_website_book` creates the partner and a confirmed
        booking with the answers, the organiser of the combination and a
        token; the public user is never the organiser."""
        booking = self._website_book(local(WED, 10))
        partner = booking.partner_id
        self.assertEqual(partner.name, "María Rodríguez")
        self.assertEqual(partner.email, "maria@example.com")
        self.assertEqual(partner.tz, SANTO_DOMINGO.zone)
        self.assertEqual(partner.company_id, self.company)
        self.assertEqual(booking.state, "confirmed")
        self.assertEqual(booking.combination_id, self.c_ana)
        self.assertTrue(booking.combination_auto_assign)
        self.assertEqual(booking.user_id, self.ana)
        self.assertEqual(booking.meeting_id.user_id, self.ana)
        self.assertEqual(booking.booking_channel, "website")
        self.assertEqual(booking.booker_name, "María Rodríguez")
        self.assertEqual(booking.booker_email, "maria@example.com")
        self.assertEqual(booking.booker_phone, "+1 809 555 0101")
        self.assertEqual(booking.booker_tz, SANTO_DOMINGO.zone)
        self.assertEqual(len(booking.answer_ids), 2)
        self.assertTrue(booking.access_token)
        self.assertEqual(booking.ics_sequence, 0)
        public = self.env.ref("base.public_user")
        self.assertNotEqual(booking.user_id, public)
        # R41: a second booking with the same email reuses the partner.
        again = self._website_book(local(WED, 11), email="MARIA@Example.com")
        self.assertEqual(again.partner_id, partner)

    @freeze_time(T0)
    def test_42_organiser_without_person(self):
        """R42: a type without a person resource is organised by its
        organiser when no person is booked."""
        booking = self._website_book(
            local(date(2027, 3, 9), 14), booking_type=self.workshop, seat_count=2
        )
        self.assertEqual(booking.user_id, self.marta)
        self.assertEqual(booking.seat_count, 2)
        self.assertEqual(booking.combination_id, self.c_room)

    @freeze_time(T0)
    def test_43_lost_race(self):
        """R43: a slot taken meanwhile raises ValidationError and keeps
        nothing (no partner, no booking)."""
        self._backend_book(local(WED, 10), self.alice)
        self._backend_book(local(WED, 10), self.alice)
        partners = self.env["res.partner"].search_count([])
        bookings = self.env["resource.booking"].search_count([])
        with self.assertRaises(ValidationError):
            self._website_book(local(WED, 10))
        self.assertEqual(self.env["res.partner"].search_count([]), partners)
        self.assertEqual(self.env["resource.booking"].search_count([]), bookings)

    def test_65_intro_sanitised(self):
        """R84 (test 65): HTML typed by managers is sanitised."""
        self.demo.with_user(self.marta).public_intro = "<p>Hi</p><script>x()</script>"
        self.assertIn("<p>Hi</p>", self.demo.public_intro)
        self.assertNotIn("script", self.demo.public_intro)

    def test_62_reminder_rules(self):
        """R62: reminders are positive and unique per type."""
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.demo.reminder_ids = [Command.create({"hours_before": 24.0})]
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.demo.reminder_ids = [Command.create({"hours_before": 0.0})]

    def test_78_access(self):
        """R78: booking users read reminders; only managers change them;
        portal users have no access."""
        reminder = self.demo.reminder_ids
        self.assertTrue(reminder.with_user(self.ana).hours_before)
        with self.assertRaises(AccessError):
            reminder.with_user(self.ana).hours_before = 2
        reminder.with_user(self.marta).hours_before = 2
        with self.assertRaises(AccessError):
            reminder.with_user(self.pedro).read(["hours_before"])

    @freeze_time(T0)
    def test_66_screens(self):
        """R85, R86 (test 66): the type form sets the website fields; the
        booking views show the booking's website data; the "Booked online"
        filter finds website bookings only."""
        env = self.env(user=self.marta)
        with Form(env["resource.booking.type"]) as form:
            form.name = "Tax advice"
            form.resource_calendar_id = self.office_hours
            form.booking_notice = 4
            form.booking_horizon_days = 30
            form.buffer_before = 0.25
            form.buffer_after = 0.25
            form.seats_per_slot = 2
            form.max_seats_per_booking = 2
            form.public_slug = "tax-advice"
            form.public_intro = "<p>Talk to us about taxes.</p>"
            form.public_after_text = "<p>See you soon.</p>"
            form.public_combination_choice = True
            form.public_organizer_id = self.marta
            form.phone_requirement = "required"
            form.max_future_bookings_per_email = 1
            form.booking_emails = False
            with form.reminder_ids.new() as reminder:
                reminder.hours_before = 2
            with form.question_ids.new() as question:
                question.name = "Topic"
                question.answer_type = "choice"
                with question.option_ids.new() as option:
                    option.name = "Income"
                with question.option_ids.new() as option:
                    option.name = "VAT"
        tax = form.record
        self.assertEqual(tax.public_slug, "tax-advice")
        self.assertEqual(tax.phone_requirement, "required")
        self.assertEqual(tax.reminder_ids.hours_before, 2)
        self.assertEqual(len(tax.question_ids.option_ids), 2)
        arch = self.env["resource.booking"].get_view(view_type="form")["arch"]
        for name in ("seat_count", "answer_ids", "booking_channel", "booker_email"):
            self.assertIn(f'name="{name}"', arch)
        type_arch = self.env["resource.booking.type"].get_view(view_type="form")["arch"]
        self.assertIn('name="website"', type_arch)
        self.assertIn("open_website_url", type_arch)
        online = self._website_book(local(WED, 10))
        backend = self._backend_book(local(WED, 11), self.alice, user=self.ana)
        search_arch = self.env["resource.booking"].get_view(view_type="search")["arch"]
        node = etree.fromstring(search_arch).xpath("//filter[@name='booked_online']")
        self.assertEqual(len(node), 1)
        found = self.env["resource.booking"].search(safe_eval(node[0].get("domain")))
        self.assertIn(online, found)
        self.assertNotIn(backend, found)
