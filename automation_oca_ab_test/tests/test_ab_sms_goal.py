# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 14 (split mode on an SMS step) and 16 (conversion rate
with a goal) of specs/automation_oca_phase2.md, "C: A/B tests". No real SMS
or email goes out: both gateways are mocked."""

from odoo import Command
from odoo.tests import tagged

from .common import DAY, HOUR, T0, ABTestCase


@tagged("post_install", "-at_install")
class TestABSmsAndGoal(ABTestCase):
    def _sms_of(self, trace):
        return self.env["sms.sms"].sudo().browse(trace.sms_id_int).exists()

    def test_ab14_split_sms(self):
        """Test 14 (R41 split, R43, R44, R47, SMS): two SMS versions shared
        50/50 with nothing held; "Use this version" on B ends the split."""
        four = ["AB 001", "AB 002", "AB 003", "AB 004"]
        # FAB has no numbers; these leads get fictional ones to receive SMS.
        # TODO(issue #204, question 1): confirm this reading of test 14, and
        # that "enrol AB 005" means widening AB3's filter to it.
        for number in range(1, 6):
            self.lead(number).phone = f"+1 201 555 01{10 + number}"
        ab3 = self._create_configuration(
            "SMS split", domain=f"[('name', 'in', {four!r})]"
        )
        y1 = self._create_step(
            ab3,
            "Text offer",
            "sms",
            ab_enabled=True,
            ab_mode="split",
            ab_variant_ids=[Command.create({"sms_template_id": self.st2.id})],
        )
        variant_a = self.variant(y1, "A")
        variant_b = self.variant(y1, "B")
        # R41: equal shares by default; SMS steps default to the click rate.
        self.assertEqual((variant_a.share, variant_b.share), (50, 50))
        self.assertEqual(y1.ab_metric, "click_rate")
        self.assertEqual(variant_a.sms_template_id, self.sms_template)
        self.assertEqual(variant_b.sms_template_id, self.st2)
        self.assertRecordValues(
            variant_b.mailing_id,
            [{"mailing_type": "sms", "subject": "Text offer [B]"}],
        )
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(ab3, T0)
            self.run_steps_at(T0)
            leads = self.lead(1) | self.lead(2) | self.lead(3) | self.lead(4)
            self.assertEqual(self.groups_in_lead_order(y1, leads), ["A", "B", "A", "B"])
            self.assertFalse(y1.ab_held_count)
            for lead, variant, text in (
                (self.lead(1), variant_a, "Hello, see"),
                (self.lead(2), variant_b, "Hi again, see"),
                (self.lead(3), variant_a, "Hello, see"),
                (self.lead(4), variant_b, "Hi again, see"),
            ):
                trace = self.mailing_traces(variant.mailing_id, res_id=lead.id)
                self.assertEqual(len(trace), 1)
                self.assertEqual(trace.trace_type, "sms")
                sms = self._sms_of(trace)
                self.assertTrue(sms.body.startswith(text), sms.body)
                self.assertEqual(sms.mailing_id, variant.mailing_id)
            self.assertEqual(variant_a.mailing_id, y1.mailing_id)

            with self.at(T0 + HOUR):
                variant_b.with_user(self.user_automation).action_ab_use_variant()
            self.assertRecordValues(
                y1, [{"ab_winner_id": variant_b.id, "ab_decided_by": "manual"}]
            )
            ab3.editable_domain = repr([("name", "in", [*four, "AB 005"])])
            with self.at(T0 + HOUR):
                ab3.run_automation()
            self.run_steps_at(T0 + HOUR)
            step_005 = self.record_step(y1, self.lead(5))
            self.assertEqual(step_005.ab_variant_id, variant_b)
            trace = self.mailing_traces(variant_b.mailing_id, res_id=self.lead(5).id)
            self.assertTrue(self._sms_of(trace).body.startswith("Hi again, see"))

    def test_ab16_conversion_rate(self):
        """Test 16 (R50 conversion): with a goal, B wins on conversion rate
        (50.00 % against 0.00 %)."""
        goal = self._document_goal()
        with self.mock_mail_gateway():
            ab5, x1, _x2 = self._create_ab1(
                name="Conversion test",
                domain="[('name', 'in', ['AB 001', 'AB 002', 'AB 003', 'AB 004'])]",
                goal=goal,
                ab_test_share=100,
                ab_metric="conversion_rate",
            )
            self.enrol(ab5, T0)
            self.run_steps_at(T0)
            leads = self.lead(1) | self.lead(2) | self.lead(3) | self.lead(4)
            self.assertEqual(self.groups_in_lead_order(x1, leads), ["A", "B", "A", "B"])
            self.lead(2).expected_revenue = 800
            self.set_won(self.lead(2), T0 + 2 * HOUR)
            self.run_goal_job(T0 + 3 * HOUR)
            hit = self.hits(ab5, self.lead(2))
            self.assertTrue(hit.attributed)
            variant_a = self.variant(x1, "A")
            variant_b = self.variant(x1, "B")
            self.env.invalidate_all()
            self.assertRecordValues(
                variant_a | variant_b,
                [
                    {"goal_conversion_count": 0, "goal_conversion_rate": 0.0},
                    {"goal_conversion_count": 1, "goal_conversion_rate": 50.0},
                ],
            )
            self.assertEqual(variant_b.goal_revenue, 800.0)
            self.run_steps_at(T0 + DAY)
        self.assertRecordValues(
            x1, [{"ab_winner_id": variant_b.id, "ab_decided_by": "auto"}]
        )
        self.assertEqual(variant_b.decision_value, 50.0)
        self.assertEqual(variant_a.decision_value, 0.0)
