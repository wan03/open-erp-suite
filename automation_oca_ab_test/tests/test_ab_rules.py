# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Rules of specs/automation_oca_phase2.md section C that the acceptance
tests do not show on their own, and acceptance test 19 (export and import).
Messages go through the mocked gateways only."""

import json

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import DAY, HELD, HOUR, T0, ABTestCase


@tagged("post_install", "-at_install")
class TestABRules(ABTestCase):
    # ------------------------------------------------------------
    # R40, R41: turning a test on, variants and settings
    # ------------------------------------------------------------

    def test_r40_turning_on_creates_a_and_b(self):
        """R40: turning the option on gives the step variant A (the step's own
        template and step mailing) and an empty variant B with its own step
        mailing; R41 defaults."""
        conf = self._create_configuration("Defaults")
        step = self._create_step(conf, "Hello", "mail")
        self.assertFalse(step.ab_enabled)
        self.assertFalse(step.ab_variant_ids)
        step.with_user(self.user_automation).ab_enabled = True
        self.assertEqual(step.ab_variant_ids.mapped("code"), ["A", "B"])
        variant_a = self.variant(step, "A")
        variant_b = self.variant(step, "B")
        self.assertEqual(variant_a.mail_template_id, self.mail_template)
        self.assertEqual(variant_a.mailing_id, step.mailing_id)
        self.assertFalse(variant_b.mail_template_id)
        self.assertTrue(variant_b.mailing_id)
        self.assertEqual(variant_b.mailing_id.subject, "Hello [B]")
        self.assertRecordValues(
            step,
            [
                {
                    "ab_mode": "winner",
                    "ab_test_share": 20,
                    "ab_decision": "auto",
                    "ab_period": 24,
                    "ab_period_type": "hours",
                    "ab_metric": "open_rate",
                }
            ],
        )
        # The variant's template of A is the step's own.
        variant_a.mail_template_id = self.mt5
        self.assertEqual(step.mail_template_id, self.mt5)

    def test_r40_variant_codes_and_limit(self):
        """R40: variants B to E, at most four besides A."""
        conf = self._create_configuration("Five versions")
        step = self._create_step(
            conf,
            "Hello",
            "mail",
            ab_enabled=True,
            ab_variant_ids=[
                Command.create({"mail_template_id": self.mt5.id}) for _i in range(4)
            ],
        )
        self.assertEqual(step.ab_variant_ids.mapped("code"), ["A", "B", "C", "D", "E"])
        self.assertEqual(
            step.ab_variant_ids.mapped("mailing_id.subject")[1:],
            [
                "Hello [B]",
                "Hello [C]",
                "Hello [D]",
                "Hello [E]",
            ],
        )
        with self.assertRaises(ValidationError):
            step.write(
                {"ab_variant_ids": [Command.create({"mail_template_id": self.mt5.id})]}
            )

    def test_r40_start_needs_every_template(self):
        """R40: starting with a variant that has no template raises a user
        error naming the step and the variant."""
        conf = self._create_configuration("Missing template")
        self._create_step(conf, "Hello", "mail", ab_enabled=True)
        with self.assertRaisesRegex(UserError, r"Hello.*\bB\b"):
            conf.start_automation()
        self.assertEqual(conf.state, "draft")

    def test_r40_only_email_and_sms_steps(self):
        """R40: server action and activity steps have no A/B option."""
        conf = self._create_configuration("Actions")
        with self.assertRaises(ValidationError):
            self._create_step(
                conf,
                "Mark",
                "action",
                server_action_id=self.action_mark.id,
                ab_enabled=True,
            )

    def test_r40_turning_off_before_start(self):
        """R40, R48: before the test starts, turning the option off removes
        the variants and their unused step mailings."""
        conf = self._create_configuration("Off again")
        step = self._create_step(conf, "Hello", "mail", ab_enabled=True)
        mailing_b = self.variant(step, "B").mailing_id
        step.ab_enabled = False
        self.assertFalse(step.ab_variant_ids)
        self.assertFalse(mailing_b.exists())
        self.assertTrue(step.mailing_id.exists())

    def test_r41_split_shares(self):
        """R41: equal shares by default, the remainder to A; split shares
        are 1 to 99 and sum to 100; the test share is 2 to 100."""
        conf = self._create_configuration("Shares")
        step = self._create_step(
            conf,
            "Hello",
            "mail",
            ab_enabled=True,
            ab_mode="split",
            ab_variant_ids=[
                Command.create({"mail_template_id": self.mt5.id}) for _i in range(2)
            ],
        )
        self.assertEqual(step.ab_variant_ids.mapped("share"), [34, 33, 33])
        variant_a, variant_b, variant_c = step.ab_variant_ids
        step.write(
            {
                "ab_variant_ids": [
                    Command.update(variant_a.id, {"share": 50}),
                    Command.update(variant_b.id, {"share": 25}),
                    Command.update(variant_c.id, {"share": 25}),
                ]
            }
        )
        self.assertEqual(step.ab_variant_ids.mapped("share"), [50, 25, 25])
        with self.assertRaises(ValidationError):
            step.write(
                {"ab_variant_ids": [Command.update(variant_a.id, {"share": 60})]}
            )
        with self.assertRaises(ValidationError):
            step.write(
                {
                    "ab_variant_ids": [
                        Command.update(variant_a.id, {"share": 100}),
                        Command.update(variant_b.id, {"share": 0}),
                        Command.update(variant_c.id, {"share": 0}),
                    ]
                }
            )
        for share in (1, 101):
            with self.assertRaises(ValidationError):
                step.ab_test_share = share
        with self.assertRaises(ValidationError):
            step.ab_period = 0

    def test_r50_metrics_offered(self):
        """R50: open and reply rates are for email steps; conversion rate and
        revenue need a goal."""
        conf = self._create_configuration("Metrics")
        sms_step = self._create_step(conf, "Text", "sms", ab_enabled=True)
        self.assertEqual(sms_step.ab_metric, "click_rate")
        for metric in ("open_rate", "reply_rate", "conversion_rate", "revenue"):
            with self.assertRaises(ValidationError):
                sms_step.ab_metric = metric
        conf.write(self._document_goal())
        sms_step.ab_metric = "revenue"
        sms_step.ab_metric = "conversion_rate"
        self.assertEqual(sms_step.ab_metric, "conversion_rate")

    # ------------------------------------------------------------
    # R43, R45, R47
    # ------------------------------------------------------------

    def test_r43_test_participants(self):
        """R43: test participants always get variant A and are not counted;
        they do not start the test."""
        with self.mock_mail_gateway():
            ab1, x1, _x2 = self._create_ab1()
            with self.at(T0):
                ab1.start_automation()
                test_record = ab1._create_record(self.lead(1), is_test=True)
            self.run_steps_at(T0)
            test_step = test_record.automation_step_ids.filtered(
                lambda s: s.configuration_step_id == x1
            )
            self.assertEqual(test_step.state, "done")
            self.assertEqual(test_step.ab_variant_id, self.variant(x1, "A"))
            self.assertFalse(test_step.ab_held)
            self.assertFalse(x1.ab_started_on)
            self.assertFalse(x1.ab_assigned_count)
            with self.at(T0 + HOUR):
                ab1.run_automation()
            self.run_steps_at(T0 + HOUR)
            # The first real participant is the first of the sequence: held.
            self.assertEqual(x1.ab_started_on, T0 + HOUR)
            self.assertEqual(self.group_of(self.record_step(x1, self.lead(1))), HELD)
            self.assertEqual(self.group_counts(x1), {"A": 10, "B": 10, HELD: 80})

    def test_r45_held_indicator(self):
        """R45: a held step says so on the participant form."""
        with self.mock_mail_gateway():
            ab1, x1, _x2 = self._create_ab1()
            self.enrol(ab1, T0)
            self.run_steps_at(T0)
        held = self.record_step(x1, self.lead(1))
        self.assertTrue(held.ab_held)
        self.assertIn(
            {
                "icon": "fa fa-pause",
                "name": "Held for the A/B test",
                "done": True,
                "color": "text-warning",
            },
            held.step_actions,
        )
        sent = self.record_step(x1, self.lead(4))
        self.assertNotIn("Held for the A/B test", str(sent.step_actions))
        self.assertEqual(sent.ab_variant_id.display_name, "Welcome [A]")

    def test_r47_manual_winner(self):
        """R47: only managers pick a winner, once; picking before the start
        sends the winner to everyone."""
        with self.mock_mail_gateway():
            ab1, x1, _x2 = self._create_ab1()
            variant_b = self.variant(x1, "B")
            user = self.env["res.users"].create(
                {
                    "name": "Uma Reader",
                    "login": "automation_reader",
                    "email": "uma.reader@example.com",
                    "group_ids": [
                        Command.set(
                            [
                                self.env.ref("base.group_user").id,
                                self.env.ref("automation_oca.group_automation_user").id,
                            ]
                        )
                    ],
                }
            )
            with self.assertRaises(AccessError):
                variant_b.with_user(user).action_ab_use_variant()
            with self.at(T0 - HOUR):
                variant_b.with_user(self.user_automation).action_ab_use_variant()
            with self.assertRaisesRegex(UserError, "already"):
                self.variant(x1, "A").action_ab_use_variant()
            self.enrol(ab1, T0)
            self.run_steps_at(T0)
        self.assertEqual(self.group_counts(x1), {"B": 100})
        self.assertEqual(len(self.mailing_traces(variant_b.mailing_id)), 100)
        self.assertEqual(x1.ab_decided_by, "manual")
        # R48: once decided, the period and the metric are locked.
        with self.assertRaisesRegex(UserError, "decided"):
            x1.ab_period = 48

    def test_r48_winner_choice_until_decision(self):
        """R45, R48: the winner choice can change until the decision; the held
        steps follow it (question 2 of issue #204)."""
        with self.mock_mail_gateway():
            ab1, x1, _x2 = self._create_ab1()
            self.enrol(ab1, T0)
            self.run_steps_at(T0)
        held = self.env["automation.record.step"].search(
            [("configuration_step_id", "=", x1.id), ("ab_held", "=", True)]
        )
        self.assertEqual(len(held), 80)
        x1.ab_decision = "manual"
        self.assertFalse(x1.ab_decision_date)
        self.assertEqual(set(held.mapped("scheduled_date")), {False})
        with self.at(T0 + HOUR):
            x1.write({"ab_decision": "auto", "ab_period": 2})
        self.assertEqual(x1.ab_decision_date, T0 + 2 * HOUR)
        self.assertEqual(set(held.mapped("scheduled_date")), {T0 + 2 * HOUR})
        self.assertTrue(self.step_job_triggers(call_at=T0 + 2 * HOUR))

    # ------------------------------------------------------------
    # R58, R4: acceptance test 19
    # ------------------------------------------------------------

    def test_ab19_export_import(self):
        """Test 19 (R58, R4): the copy has the same A/B settings and a variant
        B using MT5, with no test start and no winner."""
        with self.mock_mail_gateway():
            ab1, x1, _x2 = self._create_ab1(ab_period=2, ab_period_type="days")
            self.enrol(ab1, T0)
            self.run_steps_at(T0)
            self.run_steps_at(T0 + 2 * DAY)
        self.assertTrue(x1.ab_winner_id)
        data = json.loads(json.dumps(ab1._export_configuration()))
        copy = self.env["automation.configuration"]._create_document_from_data(data)
        step = copy.automation_step_ids.filtered(lambda s: s.name == "Welcome")
        self.assertRecordValues(
            step,
            [
                {
                    "ab_enabled": True,
                    "ab_mode": "winner",
                    "ab_test_share": 20,
                    "ab_decision": "auto",
                    "ab_period": 2,
                    "ab_period_type": "days",
                    "ab_metric": "open_rate",
                    "ab_started_on": False,
                    "ab_decision_date": False,
                    "ab_winner_id": False,
                    "ab_decided_by": False,
                    "ab_assigned_count": 0,
                    "mail_template_id": self.mail_template.id,
                }
            ],
        )
        self.assertEqual(step.ab_variant_ids.mapped("code"), ["A", "B"])
        variant_b = self.variant(step, "B")
        self.assertEqual(variant_b.mail_template_id, self.mt5)
        self.assertTrue(variant_b.mailing_id)
        self.assertNotEqual(variant_b.mailing_id, self.variant(x1, "B").mailing_id)
        self.assertEqual(variant_b.mailing_id.campaign_id, copy.campaign_id)
        self.assertFalse(variant_b.metric_values)

        # R4: an export without A/B keys imports as phase 1 does.
        for step_data in data["steps"]:
            step_data.pop("ab_test", None)
        plain = self.env["automation.configuration"]._create_document_from_data(data)
        welcome = plain.automation_step_ids.filtered(lambda s: s.name == "Welcome")
        self.assertFalse(welcome.ab_enabled)
        self.assertFalse(welcome.ab_variant_ids)

    def test_r58_export_sms_variant_templates(self):
        """R58: SMS variants export their templates as phase 1 exports SMS
        templates."""
        conf = self._create_configuration("SMS export")
        self._create_step(
            conf,
            "Text",
            "sms",
            ab_enabled=True,
            ab_mode="split",
            ab_variant_ids=[Command.create({"sms_template_id": self.st2.id})],
        )
        data = json.loads(json.dumps(conf._export_configuration()))
        st2_xmlid = self.st2.get_external_id()[self.st2.id]
        self.assertIn(st2_xmlid, data["sms_templates"])
        variants = data["steps"][0]["ab_test"]["variants"]
        self.assertEqual(
            [(v["code"], v["share"], v["sms_template_id"]) for v in variants],
            [("A", 50, False), ("B", 50, st2_xmlid)],
        )
        copy = self.env["automation.configuration"]._create_document_from_data(data)
        step = copy.automation_step_ids
        self.assertEqual(step.ab_mode, "split")
        self.assertEqual(self.variant(step, "B").sms_template_id, self.st2)
        self.assertEqual(step.ab_variant_ids.mapped("share"), [50, 50])
