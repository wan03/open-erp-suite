# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of specs/website_resource_booking.md: acceptance tests
30, 42, 44 and 64."""

from datetime import timedelta

import vobject

from odoo.tests import tagged

from .common import SANTO_DOMINGO, BookingHttpCase, local

TZ_READY = (
    "odoo.isTourReady('website_resource_booking_timezone') && ("
    "new URLSearchParams(window.location.search).has('tz') || "
    "Intl.DateTimeFormat().resolvedOptions().timeZone === 'America/Santo_Domingo')"
)


@tagged("post_install", "-at_install")
class TestBookingTours(BookingHttpCase):
    def _ours(self, partner, subject_start):
        return self._mails_to(partner).filtered(
            lambda mail: mail.model == "resource.booking"
            and (mail.subject or "").startswith(subject_start)
        )

    def _calendar(self, mail):
        attachment = mail.attachment_ids.filtered(
            lambda att: att.mimetype.startswith("text/calendar")
        )
        self.assertEqual(len(attachment), 1)
        return vobject.readOne(attachment.raw.decode())

    def test_30_book_a_demo(self):
        """R35, R37, R41, R42, R44, R19 (test 30): a visitor books a demo in
        the browser."""
        partners = self.env["res.partner"].search([])
        self.start_tour(
            f"/booking/product-demo?tz=America/Santo_Domingo&day={self.day_d}",
            "website_resource_booking_book",
        )
        partner = self.env["res.partner"].search([]) - partners
        self.assertEqual(len(partner), 1)
        self.assertEqual(partner.name, "María Rodríguez")
        self.assertEqual(partner.email, "maria@example.com")
        self.assertEqual(partner.tz, SANTO_DOMINGO.zone)
        self.assertEqual(partner.company_id, self.company)
        booking = self.env["resource.booking"].search(
            [("partner_ids", "in", partner.ids)]
        )
        self.assertEqual(len(booking), 1)
        self.assertEqual(booking.state, "confirmed")
        self.assertEqual(booking.combination_id, self.c_ana)
        self.assertEqual(booking.user_id, self.ana)
        self.assertEqual(booking.start, local(self.day_d, 10))
        self.assertEqual(booking.seat_count, 1)
        self.assertEqual(booking.booking_channel, "website")
        self.assertEqual(booking.booker_tz, SANTO_DOMINGO.zone)
        self.assertEqual(booking.booker_phone, "+1 809 555 0101")
        self.assertEqual(len(booking.answer_ids), 2)
        meeting = booking.meeting_id
        self.assertEqual(meeting.partner_ids, self.ana.partner_id | partner)
        self.assertEqual(meeting.user_id, self.ana)
        public = self.env.ref("base.public_user")
        self.assertNotEqual(booking.user_id, public)
        self.assertNotEqual(meeting.user_id, public)

    def test_42_move_my_booking(self):
        """R51, R52, R59 (test 42): the booker moves the booking in the
        browser."""
        maria = self._maria()
        booking = self._website_book(local(self.day_d, 10))
        first = self._calendar(self._ours(maria, "Your booking is confirmed"))
        meeting = booking.meeting_id
        new_day = self.day_d + timedelta(days=1)
        self.start_tour(
            f"/booking/manage/{booking.id}?token={booking.access_token}"
            f"&tour_day={new_day}&tour_tz={SANTO_DOMINGO.zone}",
            "website_resource_booking_move",
        )
        self.assertEqual(booking.start, local(new_day, 11))
        self.assertEqual(booking.ics_sequence, 1)
        self.assertEqual(booking.meeting_id, meeting)
        self.assertEqual(meeting.start, local(new_day, 11))
        moved = self._ours(maria, "Your booking has moved")
        self.assertEqual(len(moved), 1)
        cal = self._calendar(moved)
        self.assertEqual(int(cal.vevent.sequence.value), 1)
        self.assertEqual(cal.vevent.uid.value, first.vevent.uid.value)
        community = self._mails_to(maria).filtered(
            lambda mail: mail.model == "calendar.event"
        )
        self.assertFalse(community)
        subtype = self.env.ref("website_resource_booking.mt_booking_moved_by_customer")
        self.assertTrue(
            booking.message_ids.filtered(lambda message: message.subtype_id == subtype)
        )

    def test_44_cancel_my_booking(self):
        """R53, R60, R66 (test 44): the booker cancels in the browser."""
        maria = self._maria()
        booking = self._website_book(local(self.day_d, 10))
        sequence = booking.ics_sequence
        uid = self._calendar(self._ours(maria, "Your booking is confirmed")).vevent.uid
        url = f"/booking/manage/{booking.id}/cancel?token={booking.access_token}"
        # The GET alone changes nothing.
        response = self._get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(booking.active)
        self.assertTrue(booking.meeting_id)
        self.start_tour(url, "website_resource_booking_cancel")
        self.assertFalse(booking.active)
        self.assertEqual(booking.state, "canceled")
        self.assertFalse(booking.meeting_id)
        self.assertFalse(booking.access_token)
        cancelled = self._ours(maria, "Your booking is cancelled")
        self.assertEqual(len(cancelled), 1)
        cal = self._calendar(cancelled)
        self.assertEqual(cal.method.value, "CANCEL")
        self.assertEqual(cal.vevent.status.value, "CANCELLED")
        self.assertEqual(cal.vevent.uid.value, uid.value)
        self.assertEqual(int(cal.vevent.sequence.value), sequence + 1)
        subtype = self.env.ref(
            "website_resource_booking.mt_booking_cancelled_by_customer"
        )
        message = booking.with_context(active_test=False).message_ids.filtered(
            lambda message: message.subtype_id == subtype
        )
        self.assertEqual(len(message), 1)
        self.assertIn(self.ana.partner_id, message.notified_partner_ids)

    def test_64_time_zone(self):
        """R30 (test 64): the page follows the browser's zone, and the
        selector changes it."""
        self.start_tour(
            "/booking/product-demo",
            "website_resource_booking_timezone",
            ready=TZ_READY,
        )
