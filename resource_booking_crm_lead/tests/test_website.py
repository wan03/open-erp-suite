# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 54, 59 and 60 of specs/website_resource_booking.md for
bookings made on the public pages of `website_resource_booking`.

Those pages belong to another module of the suite, which this one does not
depend on: the tests run when both modules are in the database (as in CI,
which installs every module of the repository), and are skipped otherwise.
"""

import re
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

from lxml import html as lxml_html
from pytz import utc

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, freeze_time, tagged

from .common import SANTO_DOMINGO, T0, CrmBookingMixin, local

LOGGER = "odoo.addons.resource_booking_crm_lead.models.resource_booking"
WEBSITE_MODULE = "website_resource_booking"


class WebsiteCrmMixin(CrmBookingMixin):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website_installed = "booker_name" in cls.env["resource.booking"]._fields
        if not cls.website_installed:
            return
        cls.website = cls.env["website"].create(
            {
                "name": "Ejemplo",
                "domain": "http://ejemplo.test",
                "company_id": cls.company.id,
            }
        )
        cls.demo.write(
            {
                "website_id": cls.website.id,
                "is_published": True,
                "public_slug": "product-demo",
                "phone_requirement": "optional",
                "max_future_bookings_per_email": 2,
            }
        )

    def setUp(self):
        super().setUp()
        if not self.website_installed:
            self.skipTest(
                f"Public bookings need {WEBSITE_MODULE}, which is not installed "
                "in this database."
            )

    def _website_values(self, start, **vals):
        """The validated values the public page gives (R42)."""
        return {
            "start": start,
            "name": "María Rodríguez",
            "email": "maria@example.com",
            "phone": "+1 809 555 0101",
            "tz": SANTO_DOMINGO.zone,
            "lang": "en_US",
            "seat_count": 1,
            "answers": {
                self.q1.id: "Ejemplo Muebles SRL",
                self.q2.id: [self.opt_11_50.id],
            },
            **vals,
        }


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestWebsiteLead(WebsiteCrmMixin, TransactionCase):
    def test_54_public_booking(self):
        """R67, R68, R69, R71, R73 (test 54): a public booking gets one
        opportunity with the booker's name, email and phone and the answers
        given on the page."""
        booking = self.demo._website_book(self._website_values(local(2027, 3, 10, 10)))
        lead = booking.lead_id
        self.assertEqual(self._leads(), lead)
        self.assertEqual(lead.name, "Product demo \u2013 María Rodríguez")
        self.assertEqual(lead.type, "opportunity")
        self.assertEqual(lead.partner_id, self.maria)
        self.assertEqual(lead.contact_name, "María Rodríguez")
        self.assertEqual(lead.email_from, "maria@example.com")
        self.assertEqual(lead.phone, "+1 809 555 0101")
        self.assertEqual(lead.team_id, self.team)
        self.assertEqual(lead.tag_ids, self.tag)
        self.assertEqual(lead.user_id, self.ana)
        self.assertEqual(lead.company_id, self.company)
        description = str(lead.description)
        self.assertIn("Company name: Ejemplo Muebles SRL", description)
        self.assertIn("Team size: 11-50", description)
        self.assertIn("10:00 (America/Santo_Domingo)", description)
        self.assertEqual(booking.meeting_id.opportunity_id, lead)
        self.assertEqual(lead.resource_booking_count, 1)
        self.assertEqual(booking.state, "confirmed")

    def test_69_booker_data(self):
        """R69, with R41 of the public pages: the lead takes what the booker
        typed, and the existing contact is not changed by it."""
        booking = self.demo._website_book(
            self._website_values(
                local(2027, 3, 10, 10),
                name="María R.",
                email="MARIA@example.com",
                phone="+1 809 555 0199",
            )
        )
        lead = booking.lead_id
        self.assertEqual(lead.partner_id, self.maria)
        self.assertEqual(lead.contact_name, "María R.")
        self.assertEqual(lead.email_from, "MARIA@example.com")
        self.assertEqual(lead.phone, "+1 809 555 0199")
        self.assertEqual(self.maria.phone, "+1 809 555 0101")
        self.assertEqual(self.maria.email, "maria@example.com")
        self.assertEqual(self.maria.name, "María Rodríguez")

    def test_69_seats(self):
        """R69: the description of a booking of a type with seats gives the
        seats booked."""
        self.workshop.write(
            {
                "create_lead": True,
                "website_id": self.website.id,
                "is_published": True,
                "public_slug": "workshop",
                "public_organizer_id": self.marta.id,
            }
        )
        booking = self.workshop._website_book(
            self._website_values(local(2027, 3, 9, 14), seat_count=2, answers={})
        )
        self.assertIn("Seats: 2", str(booking.lead_id.description))
        self.assertIn("2 h", str(booking.lead_id.description))


@tagged("post_install", "-at_install")
class TestWebsiteLeadHttp(WebsiteCrmMixin, HttpCase):
    """Page tests run at real time, as those of the public pages."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.website_installed:
            return
        cls.demo.booking_notice = 0.0
        # The first Wednesday at least 7 days after today.
        today = utc.localize(fields.Datetime.now()).astimezone(
            SANTO_DOMINGO
        ).date() + timedelta(days=7)
        cls.day_d = today + timedelta(days=(2 - today.weekday()) % 7)

    def setUp(self):
        super().setUp()
        others = self.env["website"].search([("id", "!=", self.website.id)])
        for other in others:
            if other.domain == self.base_url():
                other.domain = f"http://website{other.id}.test"
        self.env.flush_all()
        self.website.domain = self.base_url()
        self.env.flush_all()
        self.env.registry.clear_cache()

    def _start(self):
        return local(self.day_d.year, self.day_d.month, self.day_d.day, 10)

    def _csrf(self, url):
        response = self.url_open(url)
        tree = lxml_html.fromstring(response.content)
        tokens = tree.xpath("//input[@name='csrf_token']/@value")
        if not tokens:
            tokens = re.findall(r'csrf_token: "([^"]+)"', response.text)
        self.assertTrue(tokens, f"no CSRF token in {url}")
        return tokens[0]

    def _post_details(self, start):
        iso = start.strftime("%Y-%m-%dT%H:%M:%SZ")
        url = f"/booking/product-demo/details?start={iso}&tz={SANTO_DOMINGO.zone}"
        data = {
            "csrf_token": self._csrf(url),
            "start": iso,
            "tz": SANTO_DOMINGO.zone,
            "booker_name": "María Rodríguez",
            "booker_email": "maria@example.com",
            "booker_phone": "+1 809 555 0101",
            f"question_{self.q1.id}": "Ejemplo Muebles SRL",
            f"question_{self.q2.id}": str(self.opt_11_50.id),
            f"question_{self.q3.id}": "",
            "website_hp": "",
        }
        return self.url_open(
            "/booking/product-demo/details", data=data, allow_redirects=False
        )

    def _booking(self):
        return (
            self.env["resource.booking"]
            .with_context(active_test=False)
            .search([("booker_email", "=", "maria@example.com")])
        )

    def test_59_origin_from_cookies(self):
        """R75 (test 59): a public booking made with UTM cookies gives the
        booking and its opportunity that campaign, source and medium."""
        for name, value in (
            ("odoo_utm_campaign", "Spring demo"),
            ("odoo_utm_source", "Newsletter"),
            ("odoo_utm_medium", "Email"),
        ):
            self.opener.cookies.set(name, value)
        response = self._post_details(self._start())
        self.assertEqual(response.status_code, 303)
        booking = self._booking()
        self.assertEqual(len(booking), 1)
        lead = booking.lead_id
        self.assertTrue(lead)
        for record in (booking, lead):
            self.assertEqual(record.campaign_id.name, "Spring demo")
            self.assertEqual(record.source_id.name, "Newsletter")
            self.assertEqual(record.medium_id.name, "Email")

    def test_59_no_cookies(self):
        """R75: without cookies, a public booking has no origin."""
        response = self._post_details(self._start())
        self.assertEqual(response.status_code, 303)
        booking = self._booking()
        self.assertTrue(booking.lead_id)
        self.assertFalse(booking.campaign_id)
        self.assertFalse(booking.lead_id.source_id)

    def test_60_failure(self):
        """R76 (test 60): when the lead cannot be created, the public booking
        still succeeds, with a note on the booking and a warning."""
        Lead = self.env.registry["crm.lead"]
        with (
            patch.object(Lead, "create", side_effect=ValidationError("boom")),
            self.assertLogs(LOGGER, "WARNING") as logs,
        ):
            response = self._post_details(self._start())
        self.assertIn("boom", "\n".join(logs.output))
        self.assertEqual(response.status_code, 303)
        location = urlsplit(response.headers["Location"])
        manage = self.url_open(f"{location.path}?{location.query}")
        self.assertEqual(manage.status_code, 200)
        booking = self._booking()
        self.assertEqual(len(booking), 1)
        self.assertEqual(booking.state, "confirmed")
        self.assertFalse(booking.lead_id)
        self.assertFalse(self._leads())
        self.assertTrue(
            self._notes(booking).filtered(lambda message: "boom" in str(message.body))
        )
