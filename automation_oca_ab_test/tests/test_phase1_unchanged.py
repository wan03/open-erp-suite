# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 20 of specs/automation_oca_phase2.md (R2): with this
module installed, an email step without A/B test runs as in phase 1."""

from odoo.tests import tagged

from odoo.addons.automation_oca_mass_mailing.tests import test_scenario


@tagged("post_install", "-at_install")
class TestPhase1Unchanged(test_scenario.TestScenario):
    """Odoo's test loader runs only the test methods a class defines itself,
    so this class runs phase 1 test 4 and none of the other inherited ones."""

    def test_ab20_phase1_test_4(self):
        """Test 20 (R2): phase 1 acceptance test 4 passes unchanged."""
        self.assertFalse(self.s1.ab_enabled)
        self.test_at04_emails_traces_and_links()
        self.assertFalse(self.s1.ab_variant_ids)
        self.assertFalse(
            self.env["automation.record.step"].search_count(
                [
                    ("configuration_step_id", "=", self.s1.id),
                    "|",
                    ("ab_variant_id", "!=", False),
                    ("ab_held", "=", True),
                ]
            )
        )
