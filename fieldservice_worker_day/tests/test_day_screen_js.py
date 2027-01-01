# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import HttpCase, no_retry, tagged


def _hoot_job_id(name):
    """Hoot's id for a suite or test name, as the /web/tests URL filter expects."""
    value = 0
    for char in name:
        value = ((value << 5) - value + ord(char)) & 0xFFFFFFFF
    return f"{value:08x}"


@tagged("post_install", "-at_install")
class TestDayScreenJs(HttpCase):
    """The day screen's JavaScript unit tests (spec tests 46-48 and the cases
    that lose data on a real phone), run in a browser with a fake server:
    static/tests/*.test.js. Odoo's own web suite runs them only in `web`'s
    tests, so this case runs them for this module."""

    def test_hoot_id(self):
        """The filter id is the one hoot computes (values from web's own test)."""
        self.assertEqual(_hoot_job_id("@web/core"), "e39ce9ba")

    @no_retry
    def test_day_screen_units(self):
        """Every hoot test under @fieldservice_worker_day passes."""
        suite_id = _hoot_job_id("@fieldservice_worker_day")
        self.browser_js(
            "/web/tests?headless&loglevel=2&preset=desktop&timeout=15000"
            f"&id={suite_id}",
            "",
            "",
            login="admin",
            timeout=1200,
            success_signal="[HOOT] Test suite succeeded",
            error_checker=lambda message: "[HOOT]" not in message,
        )
