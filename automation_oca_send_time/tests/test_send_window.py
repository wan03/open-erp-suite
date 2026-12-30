# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R61 and R63: the window arithmetic, including daylight saving changes."""

from datetime import datetime

import pytz

from odoo.tests import BaseCase, tagged

from odoo.addons.automation_oca_send_time.models import send_window

NEW_YORK = pytz.timezone("America/New_York")
WEEKDAYS = {0, 1, 2, 3, 4}


@tagged("post_install", "-at_install")
class TestSendWindow(BaseCase):
    def test_r61_inside_window_unchanged(self):
        """R61: a date inside the window is unchanged."""
        moment = datetime(2026, 3, 2, 15, 7, 30)
        self.assertEqual(
            send_window.first_in_window(moment, NEW_YORK, WEEKDAYS, 540, 1020),
            moment,
        )

    def test_r61_before_start_same_day(self):
        """R61: before the start hour of an allowed day: that day's start."""
        self.assertEqual(
            send_window.first_in_window(
                datetime(2026, 3, 2, 12, 0), NEW_YORK, WEEKDAYS, 540, 1020
            ),
            datetime(2026, 3, 2, 14, 0),
        )

    def test_r61_end_excluded(self):
        """R61: the end hour is outside the window: the next allowed day."""
        self.assertEqual(
            send_window.first_in_window(
                datetime(2026, 3, 2, 22, 0), NEW_YORK, WEEKDAYS, 540, 1020
            ),
            datetime(2026, 3, 3, 14, 0),
        )

    def test_r61_start_hour_in_gap(self):
        """R61: a start hour that does not exist (02:30 on 2026-03-08 in New
        York, where clocks jump from 02:00 to 03:00) is taken as the first
        valid moment after it, 03:00 EDT."""
        self.assertEqual(
            send_window.first_in_window(
                datetime(2026, 3, 8, 5, 0), NEW_YORK, {6}, 150, 600
            ),
            datetime(2026, 3, 8, 7, 0),
        )

    def test_r61_repeated_hour(self):
        """R61: a start hour that occurs twice (clocks go back on 2026-11-01)
        is its first occurrence."""
        self.assertEqual(
            send_window.first_in_window(
                datetime(2026, 11, 1, 4, 0), NEW_YORK, {6}, 90, 600
            ),
            datetime(2026, 11, 1, 5, 30),
        )

    def test_r61_end_of_day(self):
        """R61: a window may end at 24:00."""
        self.assertEqual(
            send_window.first_in_window(
                datetime(2026, 3, 2, 23, 59), pytz.utc, WEEKDAYS, 0, 1440
            ),
            datetime(2026, 3, 2, 23, 59),
        )

    def test_r61_no_day(self):
        """R61: no allowed day: no window."""
        self.assertIsNone(
            send_window.first_in_window(
                datetime(2026, 3, 2, 9, 0), pytz.utc, set(), 540, 1020
            )
        )

    def test_r63_best_hour_counting(self):
        """R63: interactions in the same local hour of the same day count
        once; at least three are needed; ties go to the earliest hour."""
        tz = pytz.timezone("America/Santo_Domingo")
        moments = [
            datetime(2026, 2, 23, 18, 10),
            datetime(2026, 2, 23, 18, 20),
            datetime(2026, 2, 24, 18, 40),
            datetime(2026, 2, 26, 14, 20),
        ]
        self.assertEqual(send_window.best_hour(moments, tz), (14, 3))
        self.assertEqual(send_window.best_hour(moments[:3], tz), (None, 2))
        tie = moments + [datetime(2026, 2, 27, 14, 0)]
        self.assertEqual(send_window.best_hour(tie, tz), (10, 4))
