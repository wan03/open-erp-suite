# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.web.tests.test_js import HOOTCommon, unit_test_error_checker


def run_hoot_suite(case, suite):
    """Run the hoot unit tests of `suite` (a module prefix) in the browser."""
    job = HOOTCommon._generate_hash(case, suite)
    case.browser_js(
        "/web/tests?headless&loglevel=2&preset=desktop&timeout=15000" f"&id={job}",
        "",
        "",
        login="admin",
        timeout=1800,
        success_signal="[HOOT] Test suite succeeded",
        error_checker=unit_test_error_checker,
    )


@tagged("post_install", "-at_install")
class TestCallLogJs(HttpCase):
    @no_retry
    def test_js_unit_tests(self):
        """JS unit tests 23-27 of specs/voip_oca_crm.md (R5, R6, R8, R13,
        R18, R21, R23, R24, R26, R36), against the fake SIP agent."""
        run_hoot_suite(self, "@voip_oca_call_log")
