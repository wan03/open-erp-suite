# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Plans: dates, periods, curve, life cycle (spec section A and D)."""

from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import freeze_time, tagged

from .common import TargetPlanCommon


@tagged("post_install", "-at_install")
class TestPlan(TargetPlanCommon):
    def test_01_plan_dates(self):
        """Test 1 (R2): plan dates follow calendar periods of the frequency."""
        with self.assertRaisesRegex(ValidationError, "first day"):
            self.create_plan(date_start=date(2027, 2, 1))
        with self.assertRaisesRegex(ValidationError, "last day"):
            self.create_plan(date_end=date(2027, 11, 30))
        plan = self.create_plan()
        self.assertEqual(plan.date_end, date(2027, 12, 31))
        monthly = self.create_plan(
            frequency="monthly",
            date_start=date(2027, 2, 1),
            date_end=date(2027, 2, 28),
        )
        self.assertEqual(len(monthly.period_ids), 1)
        with self.assertRaisesRegex(ValidationError, "first day"):
            self.create_plan(frequency="yearly", date_start=date(2027, 4, 1))
        with self.assertRaisesRegex(ValidationError, "on or after"):
            self.create_plan(
                frequency="monthly",
                date_start=date(2027, 3, 1),
                date_end=date(2027, 2, 28),
            )

    def test_02_periods(self):
        """Test 2 (R3): periods are generated, and regenerated keeping targets."""
        plan = self.create_plan()
        periods = plan.period_ids.sorted("date_start")
        self.assertEqual(
            periods.mapped("name"), ["2027 Q1", "2027 Q2", "2027 Q3", "2027 Q4"]
        )
        self.assertEqual(
            periods.mapped("date_end"),
            [
                date(2027, 3, 31),
                date(2027, 6, 30),
                date(2027, 9, 30),
                date(2027, 12, 31),
            ],
        )
        periods[0].target = 500000
        plan.frequency = "monthly"
        self.assertEqual(len(plan.period_ids), 12)
        self.assertEqual(set(plan.period_ids.mapped("target")), {0.0})
        self.assertEqual(plan.period_ids.sorted("date_start")[2].name, "2027-03")
        plan.write({"date_end": date(2027, 6, 30), "frequency": "quarterly"})
        self.assertEqual(len(plan.period_ids), 2)
        plan.period_ids.sorted("date_start")[0].target = 700000
        plan.date_end = date(2027, 9, 30)
        periods = plan.period_ids.sorted("date_start")
        self.assertEqual(periods.mapped("target"), [700000, 0, 0])
        plan.write({"frequency": "yearly", "date_end": date(2028, 12, 31)})
        self.assertEqual(plan.period_ids.mapped("name"), ["2027", "2028"])

    def test_03_confirm_checks(self):
        """Test 3 (R5, R6): default curve, and confirmation checks."""
        plan = self.create_plan()
        self.assertEqual(
            [(lvl.completion, lvl.payout_rate) for lvl in plan.level_ids],
            [(0.0, 0.0), (100.0, 100.0)],
        )
        self.set_targets(plan, [100, 100, 0, 100])
        with self.assertRaises(UserError) as error:
            plan.action_confirm()
        message = str(error.exception)
        self.assertIn("measure", message)
        self.assertIn("2027 Q3", message)
        self.assertIn("participant", message)
        self.assertEqual(plan.state, "draft")
        # Team plan without payee
        team_plan = self.create_plan(participant_kind="team")
        self.set_targets(team_plan, [100, 100, 100, 100])
        team_plan.write(
            {
                "measure_ids": [Command.create({"kind": "invoiced_amount"})],
                "participant_ids": [Command.create({"team_id": self.team.id})],
            }
        )
        self.assertEqual(team_plan.participant_ids.payee_id, self.marta)
        team_plan.participant_ids.payee_id = False
        with self.assertRaisesRegex(UserError, "payee"):
            team_plan.action_confirm()
        # Salesperson credit with an agent that is no user's partner
        sp_plan = self.create_plan_pq(participants=self.agencia)
        with self.assertRaisesRegex(UserError, "Agencia Norte"):
            sp_plan.action_confirm()
        # The same plan is fine with agent-line credit
        sp_plan.credit_rule = "agent_line"
        sp_plan.action_confirm()
        self.assertEqual(sp_plan.state, "confirmed")

    def test_04_confirm_lock_draft(self):
        """Test 4 (R1, R7, R8, R9, R13): confirm, lock, back to draft."""
        plan = self.plan_pq.with_context(tracking_disable=False, mail_notrack=False)
        self.assertEqual(plan.state, "draft")
        self.assertEqual(plan.company_id, self.company)
        self.assertEqual(plan.settlement_commission_id, self.payout_commission)
        # Records created in this transaction are only tracked once the pending
        # tracking data is flushed, as mail's own tests do (flush_tracking).
        self.env.flush_all()
        self.env.cr.precommit.run()
        with freeze_time("2027-02-15"):
            plan.action_confirm()
            self.env.flush_all()
            self.env.cr.precommit.run()
        self.assertEqual(plan.state, "confirmed")
        self.assertEqual(plan.result_count, 8)
        self.assertEqual(set(plan.result_ids.mapped("state")), {"in_progress"})
        tracking = (
            self.env["mail.tracking.value"]
            .sudo()
            .search(
                [
                    ("mail_message_id.model", "=", plan._name),
                    ("mail_message_id.res_id", "=", plan.id),
                    ("field_id.name", "=", "state"),
                ]
            )
        )
        self.assertEqual(len(tracking), 1)
        self.assertEqual(tracking.old_value_char, "Draft")
        self.assertEqual(tracking.new_value_char, "Confirmed")
        q2 = plan.period_ids.sorted("date_start")[1]
        with self.assertRaises(ValidationError):
            q2.target = 900000
        with self.assertRaises(ValidationError):
            plan.full_payout = 1.0
        with self.assertRaises(ValidationError):
            plan.participant_ids[0].date_start = date(2027, 3, 1)
        with self.assertRaises(ValidationError):
            plan.write({"measure_ids": [Command.create({"kind": "invoiced_qty"})]})
        plan.name = "PQ renamed"
        self.assertEqual(plan.name, "PQ renamed")
        plan.action_draft()
        self.assertEqual(plan.state, "draft")
        self.assertFalse(plan.result_ids)
        q2.target = 900000
        self.assertEqual(q2.target, 900000)

    def test_17_close_cancel(self):
        """Test 17 (R10, R11): closing and cancelling."""
        plan = self.plan_pq
        self.invoice_amount(date(2027, 11, 10), 1500000, self.user_ana)
        with freeze_time("2027-12-15"):
            plan.action_confirm()
            with self.assertRaisesRegex(UserError, "end date"):
                plan.action_close()
        with freeze_time("2028-01-05"):
            plan.action_update_results()
            ana_q4 = self.result(plan, self.ana, "2027 Q4")
            self.assertEqual(ana_q4.state, "to_settle")
            self.assertEqual(ana_q4.payout_amount, 30000.0)
            others = plan.result_ids - ana_q4
            self.assertEqual(set(others.mapped("state")), {"nothing_due"})
            with self.assertRaisesRegex(UserError, "to settle"):
                plan.action_close()
            plan.action_settle()
            self.assertEqual(ana_q4.state, "settled")
            with self.assertRaisesRegex(UserError, "settled"):
                plan.action_cancel()
            plan.action_close()
            self.assertEqual(plan.state, "closed")
            # Closed plans are not updated by the scheduled action
            self.invoice_amount(date(2027, 12, 1), 900000, self.user_luis)
            self.env["commission.target.plan"]._cron_update_results()
            self.assertEqual(self.result(plan, self.luis, "2027 Q4").achieved, 0.0)
        draft_plan = self.create_plan()
        draft_plan.action_cancel()
        self.assertEqual(draft_plan.state, "cancelled")
        draft_plan.action_draft()
        self.assertEqual(draft_plan.state, "draft")

    def test_18_copy(self):
        """Test 18 (R12): duplicating a plan copies its configuration only."""
        with freeze_time("2027-02-15"):
            self.plan_pq.action_confirm()
        copy = self.plan_pq.copy()
        self.assertEqual(copy.name, "PQ (copy)")
        self.assertEqual(copy.state, "draft")
        self.assertEqual(
            copy.period_ids.sorted("date_start").mapped("target"),
            [1000000, 1000000, 1200000, 1500000],
        )
        self.assertEqual(len(copy.measure_ids), 1)
        self.assertEqual(len(copy.level_ids), 4)
        self.assertEqual(copy.participant_ids.mapped("agent_id"), self.ana | self.luis)
        self.assertFalse(copy.result_ids)
        self.assertEqual(len(self.plan_pq.period_ids), 4)

    def test_19_curve_points(self):
        """Test 19 (R20): curve points are unique per plan and not negative."""
        plan = self.create_plan()
        with self.assertRaises(ValidationError):
            plan.write(
                {"level_ids": [Command.create({"completion": 100, "payout_rate": 80})]}
            )
        with self.assertRaises(ValidationError):
            plan.write(
                {"level_ids": [Command.create({"completion": -10, "payout_rate": 0})]}
            )
        with self.assertRaises(ValidationError):
            plan.write(
                {"level_ids": [Command.create({"completion": 10, "payout_rate": -1})]}
            )
