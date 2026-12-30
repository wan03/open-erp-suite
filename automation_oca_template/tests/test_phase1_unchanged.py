# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R1, R2 of specs/automation_oca_phase2.md: with this module installed, an
automation that uses no template runs as in phase 1."""

from odoo.tests import tagged

from odoo.addons.automation_oca_mass_mailing.tests import test_scenario, test_sms_steps


@tagged("post_install", "-at_install")
class TestPhase1Unchanged(test_scenario.TestScenario):
    """Odoo's test loader runs only the test methods a class defines itself,
    so this class runs phase 1 test 4 and none of the other inherited ones."""

    def test_r2_phase1_test_4(self):
        """R2: phase 1 acceptance test 4 passes unchanged."""
        self.test_at04_emails_traces_and_links()


@tagged("post_install", "-at_install")
class TestPhase1ExportUnchanged(test_sms_steps.TestSmsSteps):
    """R2, R4: phase 1's export and import passes unchanged."""

    def test_r2_phase1_test_22(self):
        """R2, R4: phase 1 acceptance test 22 (export and import)."""
        self.test_at22_export_import()
