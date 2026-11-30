# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 1-7, 12 and 14 of specs/website_resource_booking.md, section A."""

from datetime import date

import psycopg2

from odoo.exceptions import ValidationError
from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import T0, PolicyCase, local


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestPolicy(PolicyCase):
    def test_01_minimum_notice_lists_slots(self):
        """R1 (test 1): slot listing uses the minimum notice, not the change
        deadline."""
        self.assertEqual(
            self._slot_times(self.demo, date(2027, 3, 8)),
            [
                "10:00",
                "10:30",
                "11:00",
                "11:30",
                "13:00",
                "13:30",
                "14:00",
                "14:30",
                "15:00",
                "15:30",
                "16:00",
                "16:30",
            ],
        )
        self.demo.booking_notice = 24.0
        self.assertEqual(self._slot_times(self.demo, date(2027, 3, 8)), [])
        self.assertEqual(self._slot_times(self.demo, date(2027, 3, 9))[0], "09:00")

    def test_02_minimum_notice_enforced(self):
        """R2 (test 2): a booking user cannot book inside the notice; a manager
        can."""
        start = local(2027, 3, 8, 9)  # 2027-03-08 13:00 UTC, one hour away
        with self.assertRaises(ValidationError) as error:
            self._book(self.demo, start, user=self.ana)
        self.assertIn("Diego Test", str(error.exception))
        booking = self._book(self.demo, start, user=self.marta)
        self.assertTrue(booking.meeting_id)
        self.assertEqual(booking.start, start)
        # Manager context needs no "using_portal": with it, Marta is refused too.
        with self.assertRaises(ValidationError):
            self.env["resource.booking"].with_user(self.marta).with_context(
                using_portal=True
            ).create(
                {
                    "type_id": self.demo.id,
                    "partner_ids": [(6, 0, self.alice.ids)],
                    "start": local(2027, 3, 8, 9, 30),
                }
            )

    def test_02b_notice_on_calendar_move(self):
        """R2: moving a booking's meeting in the calendar respects the notice
        too, outside manager context."""
        # No change deadline, so that only the minimum notice can refuse.
        self.demo.modifications_deadline = 0
        booking = self._book(self.demo, local(2027, 3, 9, 10), user=self.ana)
        meeting = booking.meeting_id.with_user(self.ana)
        with self.assertRaises(ValidationError):
            meeting.write(
                {"start": local(2027, 3, 8, 9), "stop": local(2027, 3, 8, 9, 30)}
            )
        meeting.with_user(self.marta).write(
            {"start": local(2027, 3, 8, 9), "stop": local(2027, 3, 8, 9, 30)}
        )
        self.assertEqual(booking.start, local(2027, 3, 8, 9))

    def test_03_horizon(self):
        """R3, R4 (test 3): no slot after the horizon; writing a start after it
        is refused outside manager context."""
        self.assertTrue(self._slot_times(self.demo, date(2027, 3, 22)))
        self.assertFalse(self._slot_times(self.demo, date(2027, 3, 23)))
        booking = self._pending(self.demo, partner=self.ana.partner_id)
        with self.assertRaises(ValidationError):
            booking.with_user(self.ana).write({"start": local(2027, 3, 23, 9)})
        booking.with_user(self.marta).write({"start": local(2027, 3, 23, 9)})
        self.assertTrue(booking.meeting_id)
        self.demo.booking_horizon_days = 0
        self.assertTrue(self._slot_times(self.demo, date(2027, 4, 30)))

    def _consultation_with_event(self):
        """State of test 4: Luis's 09:00 Consultation and a personal event."""
        self._book(self.consultation, local(2027, 3, 9, 9), partner=self.alice)
        self._busy_event(self.luis, local(2027, 3, 9, 15), local(2027, 3, 9, 16))

    def test_04_buffers(self):
        """R5, R6, R7 (test 4): padded intervals of bookings and events; buffers
        may fall outside working time."""
        self._consultation_with_event()
        self.assertEqual(
            self._slot_times(self.consultation, date(2027, 3, 9)),
            ["10:30", "11:00", "13:00", "13:30", "16:00"],
        )

    def test_05_buffer_of_other_type(self):
        """R6 (test 5): another type's buffer blocks the shared resource."""
        self._consultation_with_event()
        slots = self._slot_times(
            self.demo,
            date(2027, 3, 9),
            combination_auto_assign=False,
            combination_id=self.c_luis.id,
        )
        self.assertNotIn("10:00", slots)
        self.assertIn("10:30", slots)

    def test_06_buffer_before(self):
        """R5, R6 (test 6): the buffer before meets a personal event."""
        self.consultation.write({"buffer_before": 0.5, "buffer_after": 0.0})
        self._busy_event(self.luis, local(2027, 3, 10, 13), local(2027, 3, 10, 13, 30))
        slots = self._slot_times(self.consultation, date(2027, 3, 10))
        self.assertNotIn("13:30", slots)
        self.assertIn("14:00", slots)

    def test_06b_buffer_refused_on_save(self):
        """R6: the scheduling check refuses a booking whose padded interval
        overlaps another booking of the same resource."""
        self._book(self.consultation, local(2027, 3, 9, 9), partner=self.alice)
        with self.assertRaises(ValidationError):
            self._book(
                self.demo,
                local(2027, 3, 9, 10),
                combination_auto_assign=False,
                combination_id=self.c_luis.id,
            )
        # Half-open intervals: a booking starting at the padded end fits.
        booking = self._book(
            self.consultation, local(2027, 3, 9, 10, 30), partner=self.bob
        )
        self.assertTrue(booking.meeting_id)

    def test_06c_auto_assign_skips_buffer_conflict(self):
        """R6: automatic assignment picks a combination that fits with buffers."""
        self.demo.buffer_after = 0.25
        self._book(self.demo, local(2027, 3, 9, 9, 30), partner=self.alice)
        # Ana took 09:30-10:00 (padded to 10:15): 10:00 goes to Luis.
        booking = self._book(self.demo, local(2027, 3, 9, 10), partner=self.bob)
        self.assertEqual(booking.combination_id, self.c_luis)

    def test_07_seat_configuration(self):
        """R8 (test 7): seats per booking cannot exceed seats per slot, and seats
        per slot must be at least 1."""
        with self.assertRaises(ValidationError):
            self.workshop.max_seats_per_booking = 9
        with (
            mute_logger("odoo.sql_db"),
            self.assertRaises(psycopg2.errors.CheckViolation) as error,
            self.env.cr.savepoint(),
        ):
            self.env.cr.execute(
                "UPDATE resource_booking_type SET seats_per_slot = 0 WHERE id = %s",
                [self.workshop.id],
            )
        self.assertIn("seats_per_slot", error.exception.diag.constraint_name)

    def test_07b_policy_sql_checks(self):
        """Data section: notice, horizon and buffers are never negative; seats of
        a booking are at least 1."""
        checks = [
            ("resource_booking_type", "booking_notice", -1, self.demo.id),
            ("resource_booking_type", "booking_horizon_days", -1, self.demo.id),
            ("resource_booking_type", "buffer_before", -1, self.demo.id),
            ("resource_booking_type", "buffer_after", -1, self.demo.id),
            ("resource_booking_type", "max_seats_per_booking", 0, self.demo.id),
            ("resource_booking", "seat_count", 0, self._pending(self.demo).id),
        ]
        for table, column, value, record_id in checks:
            with (
                self.subTest(column=column),
                mute_logger("odoo.sql_db"),
                self.assertRaises(psycopg2.errors.CheckViolation),
                self.env.cr.savepoint(),
            ):
                self.env.cr.execute(
                    f"UPDATE {table} SET {column} = %s WHERE id = %s",  # noqa: S608
                    [value, record_id],
                )

    def test_12_lock_counter(self):
        """R14 (test 12): booking bumps the lock counter of every resource it may
        use, once; other writes do not."""
        resources = self.res_ana | self.res_luis | self.res_room1
        before = {res: res.booking_lock_seq for res in resources}
        booking = self._book(self.demo, local(2027, 3, 9, 10))
        resources.invalidate_recordset(["booking_lock_seq"])
        self.assertEqual(self.res_ana.booking_lock_seq, before[self.res_ana] + 1)
        self.assertEqual(self.res_luis.booking_lock_seq, before[self.res_luis] + 1)
        self.assertEqual(self.res_room1.booking_lock_seq, before[self.res_room1])
        booking.name = "Renamed demo"
        resources.invalidate_recordset(["booking_lock_seq"])
        self.assertEqual(self.res_ana.booking_lock_seq, before[self.res_ana] + 1)
        self.assertEqual(self.res_luis.booking_lock_seq, before[self.res_luis] + 1)
        # A chosen combination locks only its own resources.
        self._book(
            self.demo,
            local(2027, 3, 9, 11),
            combination_auto_assign=False,
            combination_id=self.c_luis.id,
        )
        resources.invalidate_recordset(["booking_lock_seq"])
        self.assertEqual(self.res_ana.booking_lock_seq, before[self.res_ana] + 1)
        self.assertEqual(self.res_luis.booking_lock_seq, before[self.res_luis] + 2)

    def test_14_install_copies_deadline(self):
        """R15 (test 14): on install, the minimum notice of existing types is
        their change deadline."""
        from ..hooks import post_init_hook

        old_type = self.demo.copy({"name": "Older type", "modifications_deadline": 48})
        # The state right after the column is added: every row has the default.
        self.env.cr.execute(
            "UPDATE resource_booking_type SET booking_notice = 24 WHERE id = %s",
            [old_type.id],
        )
        old_type.invalidate_recordset(["booking_notice"])
        post_init_hook(self.env)
        self.assertEqual(old_type.booking_notice, 48)
