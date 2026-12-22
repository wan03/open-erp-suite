# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 39-41, 43, 45, 46 and 65 (page) of
specs/website_resource_booking.md, section D, and the reschedule and cancel
actions by direct HTTP requests (the browser journeys are in test_tours)."""

from datetime import date, timedelta

import vobject

from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import SANTO_DOMINGO, BookingHttpCase, local


@tagged("post_install", "-at_install")
class TestManagePage(BookingHttpCase):
    def setUp(self):
        super().setUp()
        self.booking = self._website_book(local(self.day_d, 10))
        self.token = self.booking.access_token
        self.manage = f"/booking/manage/{self.booking.id}"

    def _url(self, suffix="", **params):
        query = "&".join(f"{key}={value}" for key, value in params.items())
        url = f"{self.manage}{suffix}?token={self.token}"
        return f"{url}&{query}" if query else url

    def _has(self, response, css_class):
        return bool(self._tree(response).xpath(f"//*[contains(@class, '{css_class}')]"))

    def test_39_access(self):
        """R48, R55 (test 39): the token opens the page; anything else gets
        the "link not valid" page, even after unpublishing for the right one
        it still opens."""
        other = self._website_book(local(self.day_d, 11))
        for url in (
            self.manage,
            f"{self.manage}?token=wrong",
            f"{self.manage}?token={other.access_token}",
            f"/booking/manage/{self.booking.id + 1000}?token={self.token}",
        ):
            response = self._get(url)
            self.assertEqual(response.status_code, 404, url)
            self.assertTrue(self._has(response, "o_wrb_invalid_link"), url)
            self.assertIn('href="/booking"', response.text)
        for suffix in ("/booking.ics", "/reschedule", "/cancel"):
            response = self._get(f"{self.manage}{suffix}?token=wrong")
            self.assertEqual(response.status_code, 404, suffix)
        self.demo.is_published = False
        response = self._get(self._url())
        self.assertEqual(response.status_code, 200)

    def test_40_content(self):
        """R49 (test 40): what the manage page shows."""
        response = self._get(self._url())
        self.assertEqual(response.status_code, 200)
        text = response.text
        self.assertIn("Product demo", text)
        tree = self._tree(response)
        when = tree.xpath("string(//*[contains(@class, 'o_wrb_when')])")
        self.assertIn("10:00", when)
        self.assertIn(SANTO_DOMINGO.zone, when)
        self.assertIn(self.day_d.strftime("%m/%d/%Y"), when)
        self.assertIn("30 minutes", text)
        self.assertIn("Ana Pérez", text)
        self.assertIn("Ejemplo Muebles SRL", text)
        self.assertIn("11-50", text)
        self.assertTrue(self._has(response, "o_wrb_reschedule"))
        self.assertTrue(self._has(response, "o_wrb_cancel"))
        self.assertTrue(self._has(response, "o_wrb_add_to_calendar"))
        self.assertFalse(self._has(response, "o_wrb_confirmed_heading"))
        self.assertFalse(self._has(response, "o_wrb_changes_closed"))
        response = self._get(self._url(tz="UTC"))
        when = self._tree(response).xpath("string(//*[contains(@class, 'o_wrb_when')])")
        self.assertIn("14:00", when)
        self.assertIn("UTC", when)
        self.demo.public_after_text = "<p>Bring your questions.</p>"
        response = self._get(self._url(new=1))
        self.assertTrue(self._has(response, "o_wrb_confirmed_heading"))
        self.assertIn("Bring your questions.", response.text)

    def test_41_ics(self):
        """R50, R58 (test 41): the calendar file of the manage page."""
        response = self._get(self._url("/booking.ics"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("text/calendar"))
        cal = vobject.readOne(response.text)
        self.assertEqual(cal.method.value, "PUBLISH")
        event = cal.vevent
        uuid = self.env["ir.config_parameter"].sudo().get_param("database.uuid")
        self.assertTrue(
            event.uid.value.startswith(f"resource-booking-{self.booking.id}-{uuid}@")
        )
        self.assertEqual(int(event.sequence.value), 0)
        self.assertEqual(
            event.dtstart.value.replace(tzinfo=None), local(self.day_d, 10)
        )
        self.assertEqual(
            event.dtend.value.replace(tzinfo=None), local(self.day_d, 10, 30)
        )
        self.assertIn("ana@example.com", event.organizer.value)
        self.assertNotIn("attendee", event.contents)
        self.assertEqual(event.status.value, "CONFIRMED")
        self.booking.action_unschedule()
        self.assertEqual(self._get(self._url("/booking.ics")).status_code, 404)

    def test_43_reschedule_page(self):
        """R51 (test 43): the current time is marked and not offered; a post
        with it is refused."""
        response = self._get(self._url("/reschedule", day=self.day_d.isoformat()))
        self.assertEqual(response.status_code, 200)
        current = self._tree(response).xpath(
            "//*[contains(@class, 'o_wrb_slot_current')]"
        )
        self.assertEqual(len(current), 1)
        self.assertIn("10:00", current[0].text_content())
        self.assertNotIn("10:00", self._slot_times(response, day=self.day_d))
        self.assertIn("10:30", self._slot_times(response, day=self.day_d))
        csrf = self._csrf(self._url("/reschedule"))
        response = self.url_open(
            f"{self.manage}/reschedule",
            data={
                "token": self.token,
                "start": local(self.day_d, 10).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "csrf_token": csrf,
            },
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 303)
        self.assertIn("/reschedule", response.headers["Location"])
        self.assertIn("error=slot_taken", response.headers["Location"])
        self.assertEqual(self.booking.start, local(self.day_d, 10))

    def test_52_reschedule_post(self):
        """R52, R59, R66: a valid post moves the booking, raises the sequence
        and tells the staff."""
        new_day = self.day_d + timedelta(days=1)
        csrf = self._csrf(self._url("/reschedule"))
        response = self.url_open(
            f"{self.manage}/reschedule",
            data={
                "token": self.token,
                "start": local(new_day, 11).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "csrf_token": csrf,
            },
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 303)
        self.assertTrue(response.headers["Location"].endswith(self._url()))
        self.assertEqual(self.booking.start, local(new_day, 11))
        self.assertEqual(self.booking.meeting_id.start, local(new_day, 11))
        self.assertEqual(self.booking.ics_sequence, 1)
        subtype = self.env.ref("website_resource_booking.mt_booking_moved_by_customer")
        self.assertTrue(
            self.booking.message_ids.filtered(lambda m: m.subtype_id == subtype)
        )

    def test_53_cancel(self):
        """R53, R60, R66, R55: the GET changes nothing; the POST cancels and
        shows the cancelled page; the old links stop working."""
        response = self._get(self._url("/cancel", extra="1", confirm="1"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.booking.active)
        self.assertTrue(self.booking.meeting_id)
        csrf = self._csrf(self._url("/cancel"))
        response = self.url_open(
            f"{self.manage}/cancel",
            data={"token": self.token, "csrf_token": csrf},
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self._has(response, "o_wrb_cancelled"))
        self.assertIn('href="/booking/product-demo"', response.text)
        self.assertFalse(self.booking.active)
        self.assertEqual(self.booking.state, "canceled")
        self.assertFalse(self.booking.meeting_id)
        self.assertFalse(self.booking.access_token)
        response = self._get(self._url())
        self.assertEqual(response.status_code, 404)

    def test_45_deadline(self):
        """R54 (test 45): after the change deadline the page shows no button
        and the organiser's contact; posts change nothing."""
        maria = self.booking.partner_id
        with freeze_time("2027-03-09 18:00:00"):
            booking = self._backend_book(
                local(date(2027, 3, 10), 10), maria, user=self.marta
            )
            booking._portal_ensure_token()
            url = f"/booking/manage/{booking.id}?token={booking.access_token}"
            response = self._get(url)
            self.assertEqual(response.status_code, 200)
            self.assertFalse(self._has(response, "o_wrb_reschedule"))
            self.assertFalse(self._has(response, "o_wrb_cancel"))
            closed = self._tree(response).xpath(
                "string(//*[contains(@class, 'o_wrb_changes_closed')])"
            )
            self.assertIn("Ana Pérez", closed)
            self.assertIn("ana@example.com", closed)
            csrf = self._csrf(url)
            for suffix, data in (
                ("/reschedule", {"start": "2027-03-11T14:00:00Z"}),
                ("/cancel", {}),
            ):
                response = self.url_open(
                    f"/booking/manage/{booking.id}{suffix}",
                    data={"token": booking.access_token, "csrf_token": csrf, **data},
                    allow_redirects=False,
                )
                self.assertEqual(response.status_code, 200, suffix)
                self.assertTrue(self._has(response, "o_wrb_changes_closed"), suffix)
            self.assertTrue(booking.active)
            self.assertEqual(booking.start, local(date(2027, 3, 10), 10))
            response = self._get(
                f"/booking/manage/{booking.id}/reschedule?token={booking.access_token}"
            )
            self.assertTrue(self._has(response, "o_wrb_changes_closed"))
            self.assertFalse(self._slot_starts(response))

    @mute_logger("odoo.http")
    def test_46_methods(self):
        """R83 (test 46): a GET never cancels; a POST without CSRF token is
        refused and cancels nothing."""
        response = self._get(
            self._url("/cancel", confirm="1", submit="1", csrf_token="x")
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.booking.active)
        response = self.url_open(
            f"{self.manage}/cancel",
            data={"token": self.token},
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(self.booking.active)
        response = self.url_open(
            f"{self.manage}/reschedule",
            data={"token": self.token, "start": "2027-03-11T14:00:00Z"},
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 400)

    def test_65_page_escapes(self):
        """R84 (test 65): what the booker typed is escaped on the page."""
        booking = self._website_book(
            local(self.day_d, 11),
            name="<script>alert(1)</script>",
            email="xss@example.com",
            answers={
                self.q1.id: "Ejemplo Muebles SRL",
                self.q2.id: [self.opt_11_50.id],
                self.q3.id: "<img src=x onerror=alert(1)>",
            },
        )
        response = self._get(
            f"/booking/manage/{booking.id}?token={booking.access_token}&new=1"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("&lt;img", response.text)
        self.assertNotIn("<img src=x", response.text)
        self.assertNotIn("<script>alert(1)", response.text)

    def test_49_state_words(self):
        """R49: the state in words."""
        response = self._get(self._url())
        state = self._tree(response).xpath(
            "string(//*[contains(@class, 'o_wrb_state')])"
        )
        self.assertEqual(state.strip(), "Confirmed")
        self.booking.meeting_id.attendee_ids.filtered(
            lambda att: att.partner_id == self.booking.partner_id
        ).state = "needsAction"
        response = self._get(self._url())
        state = self._tree(response).xpath(
            "string(//*[contains(@class, 'o_wrb_state')])"
        )
        self.assertEqual(state.strip(), "Waiting for confirmation")
