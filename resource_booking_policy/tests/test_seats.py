# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 8-11 of specs/website_resource_booking.md, section A."""

from datetime import date

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import freeze_time, tagged

from .common import T0, PolicyCase, local

WORKSHOP_DAY = date(2027, 3, 9)  # a Tuesday
WORKSHOP_START = local(2027, 3, 9, 14)  # 18:00 UTC


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestSeats(PolicyCase):
    def _book_seats(self, partner, seats, user=None, start=WORKSHOP_START, **vals):
        """A booking user books Workshop seats.

        The booking user acts through sudo(), as the public pages will: the
        requester is someone else, and `resource_booking`'s record rules would
        otherwise hide the new booking from its creator. The policy still sees
        the booking user (not a manager).
        """
        Booking = self.env["resource.booking"].with_user(user or self.luis).sudo()
        return Booking.create(
            {
                "type_id": self.workshop.id,
                "partner_ids": [Command.set(partner.ids)],
                "start": start,
                "seat_count": seats,
                **vals,
            }
        )

    def _full_session(self):
        b1 = self._book_seats(self.alice, 3)
        b2 = self._book_seats(self.bob, 3)
        b3 = self._book_seats(self.carla, 2)
        return b1, b2, b3

    def test_08_seats(self):
        """R9, R10, R11 (test 8): bookings share a slot until its seats run
        out; each keeps its own meeting."""
        self.assertEqual(self._seats(self.workshop, WORKSHOP_DAY), {"14:00": 8})
        b1 = self._book_seats(self.alice, 3)
        self.assertEqual(self._seats(self.workshop, WORKSHOP_DAY), {"14:00": 5})
        b2 = self._book_seats(self.bob, 3)
        self.assertEqual(self._seats(self.workshop, WORKSHOP_DAY), {"14:00": 2})
        with self.assertRaises(ValidationError) as error:
            self._book_seats(self.carla, 3)
        self.assertIn("only 2 seats are left", str(error.exception))
        b3 = self._book_seats(self.carla, 2)
        self.assertEqual(self._seats(self.workshop, WORKSHOP_DAY), {})
        self.assertNotIn("14:00", self._slot_times(self.workshop, WORKSHOP_DAY))
        meetings = (b1 | b2 | b3).mapped("meeting_id")
        self.assertEqual(len(meetings), 3)
        self.assertEqual(b1.combination_id, b2.combination_id)
        self.assertIn(self.bob, b2.meeting_id.partner_ids)
        self.assertNotIn(self.alice, b2.meeting_id.partner_ids)
        self.assertNotIn(self.carla, b2.meeting_id.partner_ids)
        next_week = local(2027, 3, 16, 14)
        with self.assertRaises(ValidationError):
            self._book_seats(self.diego, 4, start=next_week)
        b4 = self._book_seats(self.diego, 4, user=self.marta, start=next_week)
        self.assertTrue(b4.meeting_id)

    def test_08b_seats_never_above_slot(self):
        """R9: even a manager cannot book more seats than the slot has."""
        with self.assertRaises(ValidationError):
            self._book_seats(self.diego, 9, user=self.marta)

    def test_08c_calendar_move_onto_full_session(self):
        """R10: a meeting moved in the calendar onto a session must find a seat
        there."""
        self._full_session()
        other = self._book_seats(self.diego, 1, start=local(2027, 3, 16, 14))
        with self.assertRaises(ValidationError) as error:
            other.meeting_id.write(
                {"start": WORKSHOP_START, "stop": local(2027, 3, 9, 16)}
            )
        self.assertIn("only 0 seats are left", str(error.exception))

    def test_09_session_blocks_other_types(self):
        """R10 (test 9): a session uses its resources for other types."""
        self._full_session()
        slots = self._slot_times(self.room_hire, WORKSHOP_DAY)
        self.assertNotIn("14:00", slots)
        self.assertNotIn("15:00", slots)
        self.assertIn("13:00", slots)
        self.assertIn("16:00", slots)

    def test_10_fill_sessions_first(self):
        """R12 (test 10): automatic assignment fills an open session before a
        free combination."""
        room2 = self.env["resource.resource"].create(
            {
                "name": "Room 2",
                "resource_type": "material",
                "calendar_id": self.office_hours.id,
                "company_id": self.company.id,
            }
        )
        c_room2 = self.env["resource.booking.combination"].create(
            {"resource_ids": [Command.set(room2.ids)]}
        )
        self.workshop.write(
            {
                "combination_assignment": "sorted",
                "combination_rel_ids": [
                    Command.create({"sequence": 0, "combination_id": c_room2.id})
                ],
            }
        )
        self.assertEqual(self.workshop._get_combinations_priorized()[0], c_room2)
        self._book_seats(
            self.alice,
            3,
            combination_auto_assign=False,
            combination_id=self.c_room.id,
        )
        booking = self._book_seats(self.bob, 2)
        self.assertEqual(booking.combination_id, self.c_room)
        # With the session full for this request, the free combination is used.
        booking = self._book_seats(self.carla, 3, user=self.marta)
        self.assertEqual(booking.combination_id, self.c_room)
        booking = self._book_seats(self.diego, 3, user=self.marta)
        self.assertEqual(booking.combination_id, c_room2)

    def test_11_lowering_seats(self):
        """R13 (test 11): lowering the seats keeps the bookings valid; the
        session offers no seat and cannot grow."""
        b1, b2, b3 = self._full_session()
        self.workshop.seats_per_slot = 5
        sessions = b1 | b2 | b3
        sessions._check_scheduling()
        b2.action_confirm()
        self.assertEqual(b2.state, "confirmed")
        b3.name = "Carla's seats"
        self.assertTrue(all(sessions.mapped("meeting_id")))
        self.assertEqual(self._seats(self.workshop, WORKSHOP_DAY), {})
        with self.assertRaises(ValidationError):
            b1.with_user(self.marta).seat_count = 4
