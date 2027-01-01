# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date, datetime

from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged

from .common import DayCase


@tagged("post_install", "-at_install")
class TestTime(DayCase):
    """Section L: timer, phone clock and timesheet lines (tests 29-31)."""

    def timer(self, kind, order, device_time, user=None, sent=None, **extra):
        answer = self.sync(
            [self.change(kind, order, device_time=device_time, **extra)],
            user=user,
            device_time=sent or device_time,
        )
        result = answer["results"][0]
        self.assertEqual(result["state"], "applied", result)
        return result

    def intervals(self, order, user=None):
        return order.fsm_day_interval_ids.filtered(
            lambda r: r.user_id == (user or self.user_ana)
        ).sorted("start")

    def test_29_phone_clock_behind(self):
        """Test 29 (R57, R60, R61): a phone ten minutes behind has its
        times corrected; the timesheet line follows R61."""
        answer = self.sync(
            [self.change("timer_start", self.o1, device_time="2027-03-15T11:50:00Z")],
            device_time="2027-03-15T11:50:00Z",
        )
        self.assertEqual(answer["offset_seconds"], 600)
        self.assertEqual(answer["server_time"], "2027-03-15T12:00:00Z")
        with freeze_time("2027-03-15 12:45:00"):
            self.timer("timer_stop", self.o1, "2027-03-15T12:35:00Z")
        interval = self.intervals(self.o1)
        self.assertEqual(
            (interval.start, interval.stop, interval.state),
            (datetime(2027, 3, 15, 12, 0), datetime(2027, 3, 15, 12, 45), "logged"),
        )
        self.assertEqual(interval.start_device, datetime(2027, 3, 15, 11, 50))
        self.assertEqual(interval.stop_device, datetime(2027, 3, 15, 12, 35))
        line = self.o1.timesheet_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line, interval.timesheet_id)
        self.assertEqual(
            (
                line.fsm_order_id,
                line.project_id,
                line.employee_id,
                line.date,
                line.unit_amount,
                line.name,
            ),
            (
                self.o1,
                self.project,
                self.e_ana,
                date(2027, 3, 15),
                0.75,
                "Tiempo en sitio OS-0101",
            ),
        )
        self.assertEqual(self.o1.date_start, datetime(2027, 3, 15, 12, 0))
        change = self.env["fsm.day.change"].search(
            [("kind", "=", "timer_start"), ("user_id", "=", self.user_ana.id)]
        )
        self.assertEqual(change.offset_seconds, 600)
        self.assertEqual(change.device_time, datetime(2027, 3, 15, 11, 50))

    def test_29_small_offset_used_as_sent(self):
        """Test 29 (R60): 90 seconds behind is within tolerance."""
        self.timer("timer_start", self.o1, "2027-03-15T11:58:30Z")
        self.assertEqual(
            self.intervals(self.o1).start, datetime(2027, 3, 15, 11, 58, 30)
        )

    def test_29_phone_clock_hours_ahead(self):
        """R60: a phone three hours ahead; a time after the moment the
        server received it is never kept."""
        answer = self.sync(
            [
                self.change("timer_start", self.o1, device_time="2027-03-15T14:30:00Z"),
                self.change("timer_stop", self.o1, device_time="2027-03-15T14:59:00Z"),
            ],
            device_time="2027-03-15T15:00:00Z",
        )
        self.assertEqual(answer["offset_seconds"], -10800)
        interval = self.intervals(self.o1)
        self.assertEqual(interval.start, datetime(2027, 3, 15, 11, 30))
        self.assertEqual(interval.stop, datetime(2027, 3, 15, 11, 59))
        self.sync(
            [self.change("timer_start", self.o2, device_time="2027-03-15T18:00:00Z")],
            device_time="2027-03-15T12:00:00Z",
        )
        self.assertEqual(self.intervals(self.o2).start, datetime(2027, 3, 15, 12, 0))

    def test_30_not_logged(self):
        """Test 30 (R62, R63, R103): the reasons an interval is not logged;
        the office corrects and logs it."""
        # LUIS has no employee.
        self.timer("timer_start", self.o3, "2027-03-15T12:00:00Z", user=self.user_luis)
        with freeze_time("2027-03-15 12:30:00"):
            self.timer(
                "timer_stop", self.o3, "2027-03-15T12:30:00Z", user=self.user_luis
            )
        luis = self.intervals(self.o3, self.user_luis)
        self.assertEqual(luis.state, "to_review")
        self.assertEqual(
            luis.review_reason,
            "El técnico no tiene empleado en Climatización Ejemplo SRL.",
        )
        self.assertFalse(self.o3.timesheet_ids)
        # 13 hours on O1.
        self.timer(
            "timer_start", self.o1, "2027-03-14T23:00:00Z", sent="2027-03-15T12:00:00Z"
        )
        self.timer("timer_stop", self.o1, "2027-03-15T12:00:00Z")
        long = self.intervals(self.o1)
        self.assertEqual(long.state, "to_review")
        self.assertEqual(long.review_reason, "Intervalo de más de 12 horas.")
        # 40 seconds.
        self.timer(
            "timer_start", self.o1, "2027-03-15T11:59:00Z", sent="2027-03-15T12:00:00Z"
        )
        self.timer(
            "timer_stop", self.o1, "2027-03-15T11:59:40Z", sent="2027-03-15T12:00:00Z"
        )
        short = self.intervals(self.o1) - long
        self.assertEqual(short.state, "too_short")
        self.assertFalse(self.o1.timesheet_ids)
        # O2 without a project.
        self.o2.project_id = False
        self.timer(
            "timer_start", self.o2, "2027-03-15T11:00:00Z", sent="2027-03-15T12:00:00Z"
        )
        self.timer("timer_stop", self.o2, "2027-03-15T12:00:00Z")
        self.assertEqual(
            self.intervals(self.o2).review_reason, "La orden no tiene proyecto."
        )
        # The office (R63).
        Order = self.env["fsm.order"].with_user(self.user_marta)
        self.assertIn(self.o3, Order.search([("fsm_day_has_review", "=", True)]))
        self.assertNotIn(self.o4, Order.search([("fsm_day_has_review", "=", True)]))
        office = long.with_user(self.user_marta)
        office.write({"start": datetime(2027, 3, 15, 10, 0)})
        office.action_fsm_day_log()
        self.assertEqual(long.state, "logged")
        self.assertEqual(long.timesheet_id.unit_amount, 2.0)
        self.assertEqual(self.o1.timesheet_ids, long.timesheet_id)
        with self.assertRaises(UserError):
            office.write({"stop": datetime(2027, 3, 15, 13, 0)})
        with self.assertRaises(UserError):
            luis.with_user(self.user_marta).write({"state": "logged"})
        with self.assertRaisesText(UserError, "no tiene empleado"):
            luis.with_user(self.user_marta).action_fsm_day_log()
        with self.assertRaises(UserError):
            luis.with_user(self.user_ana).write({"start": datetime(2027, 3, 15, 11, 0)})

    def test_31_one_at_a_time(self):
        """Test 31 (R58, R59): starting another order stops the running
        interval at the same instant; pause and resume."""
        with freeze_time("2027-03-15 12:45:00"):
            answer = self.sync(
                [
                    self.change(
                        "timer_start", self.o1, device_time="2027-03-15T12:00:00Z"
                    ),
                    self.change(
                        "timer_start", self.o2, device_time="2027-03-15T12:20:00Z"
                    ),
                    self.change(
                        "timer_stop", self.o2, device_time="2027-03-15T12:30:00Z"
                    ),
                    self.change(
                        "timer_start", self.o2, device_time="2027-03-15T12:40:00Z"
                    ),
                ],
                device_time="2027-03-15T12:45:00Z",
            )
        self.assertEqual({r["state"] for r in answer["results"]}, {"applied"})
        o1 = self.intervals(self.o1)
        self.assertEqual(
            (o1.start, o1.stop, o1.state),
            (datetime(2027, 3, 15, 12, 0), datetime(2027, 3, 15, 12, 20), "logged"),
        )
        first, second = self.intervals(self.o2)
        self.assertEqual(
            (first.start, first.stop, first.state),
            (datetime(2027, 3, 15, 12, 20), datetime(2027, 3, 15, 12, 30), "logged"),
        )
        self.assertEqual(
            (second.start, second.stop, second.state),
            (datetime(2027, 3, 15, 12, 40), False, "running"),
        )
        self.assertEqual(
            len(self.env["fsm.day.interval"].search([("state", "=", "running")])), 1
        )

    def test_31_out_of_order(self):
        """R82, R85: a stop received before its start closes the interval
        when the start arrives; a start sent twice makes one interval."""
        start = self.change(
            "timer_start", self.o1, device_time="2027-03-15T11:00:00Z", seq=501
        )
        stop = self.change(
            "timer_stop", self.o1, device_time="2027-03-15T11:30:00Z", seq=502
        )
        self.sync([stop])
        results = self.results(self.sync([start, start]))
        self.assertEqual(results[start["id"]]["state"], "duplicate")
        interval = self.intervals(self.o1)
        self.assertEqual(len(interval), 1)
        self.assertEqual(
            (interval.start, interval.stop, interval.state),
            (datetime(2027, 3, 15, 11, 0), datetime(2027, 3, 15, 11, 30), "logged"),
        )
