# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/automation_oca_phase2.md, acceptance tests "E: campaign
templates".

All data is fictional: example.com addresses and made-up names. Fixture F1
(leads L1 to L3, MT1, ST1) and automation A1 come from
automation_oca_mass_mailing's tests; MT5 is the second template of the A/B
tests (test 10).
"""

from odoo import Command

from odoo.addons.automation_oca_mass_mailing.tests.common import (
    DAY,
    HOUR,
    T0,
    AutomationMassMailingCase,
)

__all__ = ["DAY", "HOUR", "T0", "TemplateCase"]

NEW_LEAD = "automation_oca_template.template_new_lead_follow_up"
QUIET_CONTACTS = "automation_oca_template.template_bring_back_quiet_contacts"
QUOTATION = "automation_oca_template.template_quotation_follow_up"


class TemplateCase(AutomationMassMailingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = "UTC"
        cls.user_automation.tz = "UTC"
        cls.new_lead = cls.env.ref(NEW_LEAD)
        cls.quiet_contacts = cls.env.ref(QUIET_CONTACTS)
        cls.quotation = cls.env.ref(QUOTATION)
        cls.mt5 = cls.env["mail.template"].create(
            {
                "name": "MT5",
                "model_id": cls.model_lead.id,
                "subject": "Welcome, take two",
                "body_html": cls.mail_template.body_html,
            }
        )

    # ------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------

    def _create_a1_ab(self):
        """A1 with test 10's A/B option on S1 (B uses MT5) and a sending
        window on S2 (test 31)."""
        a1, s1, s2, s3, s4, s5 = self._create_a1()
        s1.write(
            {
                "ab_enabled": True,
                "ab_mode": "winner",
                "ab_test_share": 20,
                "ab_decision": "auto",
                "ab_period": 24,
                "ab_period_type": "hours",
                "ab_metric": "open_rate",
                "ab_variant_ids": [Command.create({"mail_template_id": self.mt5.id})],
            }
        )
        s2.write(
            {
                "send_time_mode": "window",
                "send_hour_from": 8.0,
                "send_hour_to": 18.0,
                "send_saturday": True,
                "send_tz_source": "fixed",
                "send_tz": "America/Santo_Domingo",
            }
        )
        return a1, s1, s2, s3, s4, s5

    # ------------------------------------------------------------
    # Tools
    # ------------------------------------------------------------

    def step_named(self, automation, name):
        step = automation.automation_step_ids.filtered(lambda s: s.name == name)
        self.assertEqual(len(step), 1, f"one step {name!r} expected")
        return step

    def tree(self, automation):
        """The steps of an automation as comparable tuples, parents first."""
        return sorted(
            (
                step.name,
                step.step_type,
                step.parent_id.name or False,
                step.trigger_type,
                step.trigger_interval,
                step.trigger_interval_type,
            )
            for step in automation.automation_step_ids
        )

    def sale_installed(self):
        return bool(
            self.env["ir.module.module"].search_count(
                [("name", "=", "sale"), ("state", "=", "installed")]
            )
        )
