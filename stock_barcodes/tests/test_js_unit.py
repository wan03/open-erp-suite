# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
from odoo.tests import HttpCase, no_retry, tagged


def _hoot_job_id(name):
    """Hoot's id for a suite or test name, as the /web/tests URL filter expects."""
    value = 0
    for char in name:
        value = ((value << 5) - value + ord(char)) & 0xFFFFFFFF
    return f"{value:08x}"


@tagged("post_install", "-at_install")
class TestStockBarcodesJsUnit(HttpCase):
    """Run this module's hoot unit tests (static/tests/*.test.js) in a browser.

    Issue #78 (specs/oca-replacements.md P1, R15): the port's JS tests must run
    and pass in our CI, not only its Python tests. Without this case nothing
    runs them, because Odoo's own web suite only runs in the `web` module's
    tests.
    """

    def test_hoot_id(self):
        """The filter id is the one hoot computes (values from web's own test)."""
        self.assertEqual(_hoot_job_id("@web/core"), "e39ce9ba")
        self.assertEqual(_hoot_job_id("@web/core/autocomplete"), "69a6561d")

    @no_retry
    def test_unit_desktop(self):
        """Every hoot test under @stock_barcodes passes (desktop preset)."""
        suite_id = _hoot_job_id("@stock_barcodes")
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
