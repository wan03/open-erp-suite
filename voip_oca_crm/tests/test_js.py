# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.voip_oca_call_log.tests.test_js import run_hoot_suite


@tagged("post_install", "-at_install")
class TestCrmJs(HttpCase):
    @no_retry
    def test_js_unit_tests(self):
        """JS unit test 23 (lead form) and the lead pop-up (R23, R34, R36)."""
        run_hoot_suite(self, "@voip_oca_crm")
