# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance test 15 of specs/website_resource_booking.md, section A."""

from datetime import date, datetime

from lxml.html import fromstring

from odoo.tests import HttpCase, freeze_time, tagged

from .common import SANTO_DOMINGO, T0, PolicyMixin


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestPortalSchedule(PolicyMixin, HttpCase):
    def test_15_portal_schedule_uses_policy(self):
        """R16 (test 15): the invited requester's scheduling page offers slots
        from the minimum notice up to the horizon."""
        booking = self._pending(self.demo)
        response = self.url_open(booking.get_portal_url(suffix="/schedule/2027/3"))
        self.assertEqual(response.status_code, 200)
        slots = [
            datetime.fromisoformat(value).astimezone(SANTO_DOMINGO)
            for value in fromstring(response.content).xpath(
                "//form//input[@name='when']/@value"
            )
        ]
        self.assertTrue(slots)
        self.assertEqual(min(slots), SANTO_DOMINGO.localize(datetime(2027, 3, 8, 10)))
        self.assertEqual(max(slots).date(), date(2027, 3, 22))
