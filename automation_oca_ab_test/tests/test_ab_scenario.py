# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 10 to 13, 15, 17 and 18 of specs/automation_oca_phase2.md
("C: A/B tests"), on fixture FAB and automation AB1. Every test runs inside
the mail gateway mock: no real email goes out."""

from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import DAY, HELD, HOUR, T0, ABTestCase

FIRST_TEN = [HELD, HELD, HELD, "A", HELD, HELD, "B", HELD, HELD, HELD]


@tagged("post_install", "-at_install")
class TestABScenario(ABTestCase):
    # ------------------------------------------------------------
    # Test 10, replayed by the tests that continue from it
    # ------------------------------------------------------------

    def _run_test_10(self, **ab_values):
        ab1, x1, x2 = self._create_ab1(**ab_values)
        self.enrol(ab1, T0)
        self.run_steps_at(T0)
        return ab1, x1, x2

    def _leads_of(self, step, group):
        return self.fab_leads.filtered(
            lambda lead: self.group_of(self.record_step(step, lead)) == group
        )

    def _check_test_10(self, ab1, x1, x2):
        variant_a = self.variant(x1, "A")
        variant_b = self.variant(x1, "B")
        # R40: B has its own step mailing, named and titled after the step.
        mailing_b = variant_b.mailing_id
        self.assertTrue(mailing_b)
        self.assertNotEqual(mailing_b, x1.mailing_id)
        self.assertEqual(variant_a.mailing_id, x1.mailing_id)
        self.assertEqual(variant_a.mail_template_id, self.mail_template)
        self.assertEqual(variant_b.mail_template_id, self.mt5)
        self.assertRecordValues(
            mailing_b,
            [
                {
                    "subject": "Welcome [B]",
                    "name": "Welcome [B]",
                    "mailing_type": "mail",
                    "campaign_id": ab1.campaign_id.id,
                    "automation_configuration_id": ab1.id,
                    "automation_variant_id": variant_b.id,
                    "state": "done",
                }
            ],
        )
        # R42: the test started at T0; automatic decision 24 hours later.
        self.assertEqual(x1.ab_started_on, T0)
        self.assertEqual(x1.ab_decision_date, T0 + DAY)
        # R43: the order of the assignment.
        self.assertEqual(self.groups_in_lead_order(x1, self.fab_leads[:10]), FIRST_TEN)
        self.assertEqual(self.group_counts(x1), {"A": 10, "B": 10, HELD: 80})
        # R44: each variant's template and step mailing.
        leads_a = self._leads_of(x1, "A")
        leads_b = self._leads_of(x1, "B")
        for lead in leads_a:
            self.assertEqual(self.subjects_of(lead)[lead], ["Welcome"])
            self.assertEqual(self.traces(x1, lead).mass_mailing_id, x1.mailing_id)
        for lead in leads_b:
            self.assertEqual(self.subjects_of(lead)[lead], ["Welcome, take two"])
            trace = self.mailing_traces(mailing_b, res_id=lead.id)
            self.assertEqual(len(trace), 1)
            self.assertEqual(
                trace.automation_record_step_id, self.record_step(x1, lead)
            )
        self.assertEqual(len(self.mailing_traces(x1.mailing_id)), 10)
        self.assertEqual(len(self.mailing_traces(mailing_b)), 10)
        # R45: held steps are scheduled at the decision time, with nothing sent.
        held = self.env["automation.record.step"].search(
            [("configuration_step_id", "=", x1.id), ("ab_held", "=", True)]
        )
        self.assertEqual(len(held), 80)
        self.assertEqual(set(held.mapped("state")), {"scheduled"})
        self.assertEqual(set(held.mapped("scheduled_date")), {T0 + DAY})
        self.assertFalse(held.mailing_trace_ids)
        self.assertFalse(held.ab_variant_id)
        for lead in self._leads_of(x1, HELD):
            self.assertFalse(self.emails_to(lead.email_from))
        self.assertEqual(x1.ab_held_count, 80)
        self.assertTrue(self.step_job_triggers(call_at=T0 + DAY))
        # Children only for the 20 sent.
        x2_steps = self.env["automation.record.step"].search(
            [("configuration_step_id", "=", x2.id)]
        )
        self.assertEqual(len(x2_steps), 20)
        self.assertEqual(
            set(x2_steps.parent_id.record_id.mapped("res_id")),
            set((leads_a | leads_b).ids),
        )
        return variant_a, variant_b

    def test_ab10_split_and_hold(self):
        """Test 10 (R40, R42, R43, R44, R45): ten emails of each variant,
        eighty held steps."""
        with self.mock_mail_gateway():
            ab1, x1, x2 = self._run_test_10()
            self._check_test_10(ab1, x1, x2)

    def test_ab11_automatic_decision(self):
        """Test 11 (R46, R50, R53, R54): B leads on open rate, wins at the
        decision time, and gets the held and later participants."""
        with self.mock_mail_gateway():
            ab1, x1, x2 = self._run_test_10()
            variant_a, variant_b = self._check_test_10(ab1, x1, x2)
            for lead in self._leads_of(x1, "A")[:3]:
                self.open_pixel(x1, lead, T0 + 2 * HOUR)
            for lead in self._leads_of(x1, "B")[:6]:
                self.open_pixel(x1, lead, T0 + 2 * HOUR)
            self.env.invalidate_all()
            # R53: the figures of the step form.
            self.assertRecordValues(
                variant_a | variant_b,
                [
                    {
                        "assigned_count": 10,
                        "mail_sent_count": 10,
                        "mail_opened_count": 3,
                        "mail_opened_rate": 30.0,
                        "is_leading": False,
                    },
                    {
                        "assigned_count": 10,
                        "mail_sent_count": 10,
                        "mail_opened_count": 6,
                        "mail_opened_rate": 60.0,
                        "is_leading": True,
                    },
                ],
            )
            self.assertFalse(x1.ab_winner_id)

            self.run_steps_at(T0 + DAY)
            self.assertRecordValues(
                x1,
                [
                    {
                        "ab_winner_id": variant_b.id,
                        "ab_decided_by": "auto",
                        "ab_decided_on": T0 + DAY,
                        "ab_held_count": 0,
                    }
                ],
            )
            self.assertEqual(variant_a.decision_value, 30.0)
            self.assertEqual(variant_b.decision_value, 60.0)
            self.assertEqual(
                variant_b.metric_values, {"metric": "open_rate", "value": 60.0}
            )
            self.assertEqual(len(self.mailing_traces(variant_b.mailing_id)), 90)
            self.assertEqual(len(self.mailing_traces(x1.mailing_id)), 10)
            for lead in self._leads_of(x1, "B"):
                self.assertEqual(self.subjects_of(lead)[lead], ["Welcome, take two"])
            self.assertEqual(len(self._leads_of(x1, "B")), 90)
            self.assertFalse(
                self.env["automation.record.step"].search_count(
                    [("configuration_step_id", "=", x1.id), ("ab_held", "=", True)]
                )
            )

            lead_101 = self.env["crm.lead"].create(
                {
                    "name": "AB 101",
                    "email_from": "ab101@example.com",
                    "type": "lead",
                    "country_id": self.country_us.id,
                }
            )
            with self.at(T0 + 25 * HOUR):
                ab1.run_automation()
            self.run_steps_at(T0 + 25 * HOUR)
            self.assertEqual(self.record_step(x1, lead_101).ab_variant_id, variant_b)
            self.assertEqual(
                self.subjects_of(lead_101)[lead_101], ["Welcome, take two"]
            )
        # R54: phase 1 figures of the automation and of the step.
        self.env.invalidate_all()
        self.assertEqual(ab1.mail_sent_count, 101)
        self.assertEqual(x1.mail_sent_count, 101)
        self.assertEqual(x1.mail_opened_count, 9)

    def test_ab12_tie(self):
        """Test 12 (R46 ties): no opens; A wins the tie at 0.00."""
        with self.mock_mail_gateway():
            ab1, x1, _x2 = self._run_test_10()
            self.run_steps_at(T0 + DAY)
        variant_a = self.variant(x1, "A")
        self.assertRecordValues(
            x1, [{"ab_winner_id": variant_a.id, "ab_decided_by": "auto"}]
        )
        self.assertEqual(variant_a.decision_value, 0.0)
        self.assertEqual(self.variant(x1, "B").decision_value, 0.0)
        self.assertEqual(len(self.mailing_traces(x1.mailing_id)), 90)

    def test_ab13_no_results(self):
        """Test 13 (R46 no results): the only email sent is blocklisted; A wins
        with the reason "no results"."""
        self.env["mail.blacklist"].create({"email": "ab002@example.com"})
        with self.mock_mail_gateway():
            ab2, x1, _x2 = self._create_ab1(
                name="Subject test 2",
                domain="[('name', 'in', ['AB 001', 'AB 002'])]",
                ab_test_share=50,
            )
            self.enrol(ab2, T0)
            self.run_steps_at(T0)
            self.assertEqual(
                self.groups_in_lead_order(x1, self.lead(1) | self.lead(2)),
                [HELD, "A"],
            )
            trace = self.traces(x1, self.lead(2))
            self.assertEqual(trace.trace_status, "cancel")
            self.assertEqual(trace.failure_type, "mail_bl")
            self.assertFalse(self.emails_to("ab001@example.com"))

            self.run_steps_at(T0 + DAY)
            self.assertRecordValues(
                x1,
                [
                    {
                        "ab_winner_id": self.variant(x1, "A").id,
                        "ab_decided_by": "no_results",
                        "ab_decided_on": T0 + DAY,
                    }
                ],
            )
            self.assertEqual(self.subjects_of(self.lead(1))[self.lead(1)], ["Welcome"])

    def test_ab15_manual_decision(self):
        """Test 15 (R45, R47 manual): held steps wait with no date until a
        manager picks A."""
        with self.mock_mail_gateway():
            ab4, x1, _x2 = self._run_test_10(ab_decision="manual")
            held = self.env["automation.record.step"].search(
                [("configuration_step_id", "=", x1.id), ("ab_held", "=", True)]
            )
            self.assertEqual(len(held), 80)
            self.assertEqual(set(held.mapped("scheduled_date")), {False})
            self.assertFalse(x1.ab_decision_date)

            variant_a = self.variant(x1, "A")
            with self.at(T0 + 3 * HOUR):
                variant_a.with_user(self.user_automation).action_ab_use_variant()
            self.assertRecordValues(
                x1,
                [
                    {
                        "ab_winner_id": variant_a.id,
                        "ab_decided_by": "manual",
                        "ab_decided_on": T0 + 3 * HOUR,
                    }
                ],
            )
            self.assertEqual(set(held.mapped("scheduled_date")), {T0 + 3 * HOUR})
            self.assertTrue(self.step_job_triggers(call_at=T0 + 3 * HOUR))
            self.run_steps_at(T0 + 3 * HOUR)
        self.assertEqual(len(self.mailing_traces(x1.mailing_id)), 90)
        self.assertEqual(len(self._leads_of(x1, "A")), 90)
        for lead in held.record_id.mapped("res_id"):
            lead = self.env["crm.lead"].browse(lead)
            self.assertEqual(self.subjects_of(lead)[lead], ["Welcome"])

    def test_r45_event_repeated_while_held(self):
        """R45: a held step in manual mode keeps waiting with no date when
        the event that activated it happens again; the step job does not take
        it up at every call."""
        lead = self.lead(1)
        automation = self._create_configuration(
            "Open test", domain=repr([("id", "=", lead.id)])
        )
        first = self._create_step(automation, "First", "mail")
        tested = self._create_step(
            automation,
            "Tested",
            "mail",
            parent=first,
            trigger_type="mail_open",
            **self._ab_values(ab_decision="manual"),
        )
        with self.mock_mail_gateway():
            self.enrol(automation, T0)
            self.run_steps_at(T0)
            parent = self.record_step(first, lead)
            held = self.record_step(tested, lead)
            for hours in (1, 2):
                with self.at(T0 + hours * HOUR):
                    parent._set_mail_open()
                self.run_steps_at(T0 + hours * HOUR)
                self.assertTrue(held.ab_held)
                self.assertEqual(held.state, "scheduled")
                self.assertFalse(held.scheduled_date)
            self.assertEqual(tested.ab_assigned_count, 1)
            with self.at(T0 + 3 * HOUR):
                self.variant(tested, "B").action_ab_use_variant()
            self.run_steps_at(T0 + 3 * HOUR)
        self.assertEqual(held.state, "done")
        self.assertEqual(self.group_of(held), "B")

    def test_ab17_locked_after_start(self):
        """Test 17 (R48): variants, test share and the option are locked once
        the test started; the period can change and moves the held steps."""
        with self.mock_mail_gateway():
            _ab1, x1, _x2 = self._run_test_10()
        variant_b = self.variant(x1, "B")
        manager_x1 = x1.with_user(self.user_automation)
        with self.assertRaisesRegex(UserError, "A/B test .* has started"):
            manager_x1.write({"ab_variant_ids": [Command.unlink(variant_b.id)]})
        with self.assertRaisesRegex(UserError, "A/B test .* has started"):
            manager_x1.write(
                {"ab_variant_ids": [Command.create({"mail_template_id": self.mt5.id})]}
            )
        with self.assertRaisesRegex(UserError, "A/B test .* has started"):
            manager_x1.write({"ab_test_share": 30})
        with self.assertRaisesRegex(UserError, "A/B test .* has started"):
            manager_x1.write({"ab_mode": "split"})
        with self.assertRaisesRegex(UserError, "A/B test .* has started"):
            variant_b.with_user(self.user_automation).write(
                {"mail_template_id": self.mail_template.id}
            )
        with self.assertRaisesRegex(UserError, "A/B test .* has started"):
            manager_x1.write({"mail_template_id": self.mt5.id})
        with self.assertRaisesRegex(UserError, "A/B test .* has started"):
            manager_x1.write({"ab_enabled": False})
        self.assertEqual(len(x1.ab_variant_ids), 2)

        manager_x1.write({"ab_period": 48})
        self.assertEqual(x1.ab_decision_date, T0 + 2 * DAY)
        held = self.env["automation.record.step"].search(
            [("configuration_step_id", "=", x1.id), ("ab_held", "=", True)]
        )
        self.assertEqual(len(held), 80)
        self.assertEqual(set(held.mapped("scheduled_date")), {T0 + 2 * DAY})
        # R48: the metric can change until the decision.
        manager_x1.write({"ab_metric": "click_rate"})
        self.assertEqual(x1.ab_metric, "click_rate")

    def test_ab18_retry_sends_the_same_variant(self):
        """Test 18, first part (R43 retry): a retried step sends its variant
        again."""
        with self.mock_mail_gateway():
            _ab1, x1, _x2 = self._run_test_10()
            step_004 = self.record_step(x1, self.lead(4))
            self.assertEqual(step_004.ab_variant_id.code, "A")
            step_004.write({"state": "error"})
            step_004.retry()
            self.run_steps_at(T0)
            self.assertEqual(step_004.state, "done")
            self.assertEqual(step_004.ab_variant_id.code, "A")
            self.assertEqual(
                self.subjects_of(self.lead(4))[self.lead(4)], ["Welcome", "Welcome"]
            )
            traces = self.traces(x1, self.lead(4))
            self.assertEqual(len(traces), 2)
            self.assertEqual(set(traces.mass_mailing_id.ids), {x1.mailing_id.id})
            self.assertEqual(self.group_counts(x1), {"A": 10, "B": 10, HELD: 80})

    @mute_logger(
        "odoo.addons.automation_oca_mass_mailing.models.automation_record_step"
    )
    def test_ab18_failed_step_keeps_no_variant(self):
        """Test 18, second part (R43, R3): a step whose rendering fails keeps
        no variant, and the next participant takes its place."""
        Composer = self.registry["mail.compose.message"]
        original = Composer._prepare_mail_values
        lead_007 = self.lead(7)

        def prepare_mail_values(composer, res_ids):
            if lead_007.id in res_ids:
                raise ValueError("rendering refused for AB 007")
            return original(composer, res_ids)

        with self.mock_mail_gateway():
            ab1, x1, _x2 = self._create_ab1()
            self.enrol(ab1, T0)
            with patch.object(Composer, "_prepare_mail_values", prepare_mail_values):
                self.run_steps_at(T0)
        step_007 = self.record_step(x1, lead_007)
        self.assertEqual(step_007.state, "error")
        self.assertFalse(step_007.ab_variant_id)
        self.assertFalse(step_007.ab_held)
        self.assertEqual(self.group_of(self.record_step(x1, self.lead(8))), "B")
        self.assertEqual(
            self.groups_in_lead_order(x1, self.fab_leads[:6]), FIRST_TEN[:6]
        )
        self.assertEqual(self.group_counts(x1), {"A": 10, "B": 10, HELD: 79, None: 1})
        self.assertFalse(self.emails_to(lead_007.email_from))

    def test_r43_participants_enrolled_oldest_first(self):
        """R43: the assignment follows the participants' ids, so documents are
        enrolled in the order of their ids, whatever order the database
        returns them in (here: their rows are stored in reverse)."""
        self.env.flush_all()
        for lead in reversed(self.fab_leads):
            self.env.cr.execute(
                "UPDATE crm_lead SET color = 7 WHERE id = %s", [lead.id]
            )
        self.env.cr.execute("SET LOCAL enable_indexscan = off")
        self.env.cr.execute("SET LOCAL enable_bitmapscan = off")
        self.env.cr.execute("SET LOCAL enable_hashjoin = off")
        self.env.cr.execute("SET LOCAL enable_mergejoin = off")
        ab1, _x1, _x2 = self._create_ab1()
        self.assertEqual(ab1._get_automation_records_to_create(), self.fab_leads)
        self.assertEqual(
            ab1._get_automation_records_to_create().ids, self.fab_leads.ids
        )
