# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Measures, credit, payout curve and results (spec sections B to E)."""

from datetime import date, datetime

from odoo import Command
from odoo.tests import freeze_time, tagged

from .common import TargetPlanCommon


@tagged("post_install", "-at_install")
class TestAchievement(TargetPlanCommon):
    def assertResult(self, result, **expected):
        for field, value in expected.items():
            if isinstance(value, float):
                self.assertAlmostEqual(result[field], value, places=4, msg=field)
            else:
                self.assertEqual(result[field], value, field)

    def _test5_documents(self):
        """Documents of acceptance test 5."""
        inv1 = self.create_invoice(
            date(2027, 2, 10), [(self.widget_a, 900, 1000.0)], user=self.user_ana
        )
        rinv1 = self.create_invoice(
            date(2027, 3, 5),
            [(self.widget_a, 100, 1000.0)],
            user=self.user_ana,
            move_type="out_refund",
        )
        self.invoice_amount(date(2027, 4, 2), 300000, self.user_ana)
        self.create_invoice(
            date(2027, 3, 20),
            [(self.widget_a, 500, 1000.0)],
            user=self.user_ana,
            post=False,
        )
        cancelled = self.create_invoice(
            date(2027, 3, 21),
            [(self.widget_a, 400, 1000.0)],
            user=self.user_ana,
            post=False,
        )
        cancelled.button_cancel()
        return inv1, rinv1

    def test_05_results(self):
        """Test 5 (R14, R15, R17, R21, R22, R23, R24): Q1 and Q2 results."""
        inv1, _rinv1 = self._test5_documents()
        self.assertEqual(inv1.amount_tax, 162000.0)
        with freeze_time("2027-04-05"):
            self.plan_pq.action_confirm()
        ana_q1 = self.result(self.plan_pq, self.ana, "2027 Q1")
        self.assertResult(
            ana_q1,
            achieved=800000.0,
            target=1000000.0,
            completion=80.0,
            payout_rate=70.0,
            payout_amount=21000.0,
            state="to_settle",
            payee_id=self.ana,
            date_start=date(2027, 1, 1),
            date_end=date(2027, 3, 31),
            currency_id=self.dop,
            company_id=self.company,
        )
        ana_q2 = self.result(self.plan_pq, self.ana, "2027 Q2")
        self.assertResult(
            ana_q2,
            achieved=300000.0,
            payout_rate=15.0,
            payout_amount=4500.0,
            state="in_progress",
        )
        luis_q1 = self.result(self.plan_pq, self.luis, "2027 Q1")
        self.assertResult(luis_q1, achieved=0.0, payout_amount=0.0, state="nothing_due")
        # R25: periods that have not started show 0
        ana_q3 = self.result(self.plan_pq, self.ana, "2027 Q3")
        self.assertResult(ana_q3, achieved=0.0, payout_amount=0.0)

    def test_06_curve(self):
        """Test 6 (R21, R22): payout along the curve, flat after the last point."""
        with freeze_time("2027-04-05"):
            self.plan_pq.action_confirm()
            ana_q1 = self.result(self.plan_pq, self.ana, "2027 Q1")
            for amount, total, rate, payout in (
                (400000, 400000, 20.0, 6000.0),
                (100000, 500000, 25.0, 7500.0),
                (750000, 1250000, 125.0, 37500.0),
                (750000, 2000000, 150.0, 45000.0),
            ):
                self.invoice_amount(date(2027, 2, 10), amount, self.user_ana)
                self.plan_pq.action_update_results()
                self.assertResult(
                    ana_q1, achieved=total, payout_rate=rate, payout_amount=payout
                )
            self.invoice_amount(
                date(2027, 2, 10), 50000, self.user_luis, move_type="out_refund"
            )
            self.plan_pq.action_update_results()
            luis_q1 = self.result(self.plan_pq, self.luis, "2027 Q1")
            self.assertResult(
                luis_q1,
                achieved=-50000.0,
                completion=-5.0,
                payout_rate=0.0,
                payout_amount=0.0,
                state="nothing_due",
            )

    def test_07_curve_unrounded(self):
        """Test 7 (R21, R23): below the first point, and unrounded completion."""
        plan = self.create_plan_pq()
        plan.level_ids = [Command.clear()] + [
            Command.create({"completion": 20, "payout_rate": 10}),
            Command.create({"completion": 100, "payout_rate": 100}),
        ]
        self.invoice_amount(date(2027, 2, 10), 150000, self.user_luis)
        self.create_invoice(
            date(2027, 2, 10), [(self.setup_b, 1, 333333.33)], user=self.user_ana
        )
        with freeze_time("2027-04-05"):
            plan.action_confirm()
        self.assertResult(
            self.result(plan, self.luis, "2027 Q1"),
            achieved=150000.0,
            completion=15.0,
            payout_rate=0.0,
            payout_amount=0.0,
        )
        self.assertResult(
            self.result(plan, self.ana, "2027 Q1"),
            achieved=333333.33,
            completion=33.33,
            payout_rate=25.0,
            payout_amount=7500.0,
        )

    def test_08_foreign_currency(self):
        """Test 8 (R15): amounts count in company currency."""
        self.create_invoice(
            date(2027, 2, 1),
            [(self.widget_a, 10, 1000.0)],
            user=self.user_ana,
            currency=self.usd,
        )
        with freeze_time("2027-04-05"):
            self.plan_pq.action_confirm()
        self.assertResult(
            self.result(self.plan_pq, self.ana, "2027 Q1"), achieved=600000.0
        )

    def test_09_measures_filters(self):
        """Test 9 (R15, R17): quantity, margin, filters and factors."""
        plan = self.create_plan_pq(participants=self.ana)
        plan.measure_ids = [Command.clear()] + [
            Command.create(
                {
                    "kind": "invoiced_qty",
                    "categ_ids": [Command.set(self.categ_hardware.ids)],
                }
            ),
            Command.create({"kind": "invoiced_margin"}),
            Command.create(
                {
                    "kind": "invoiced_amount",
                    "factor": 0.5,
                    "product_ids": [Command.set(self.setup_b.ids)],
                }
            ),
        ]
        self.create_invoice(
            date(2027, 2, 10),
            [
                (self.widget_a, 2, 12000.0, self.uom_dozen),
                (self.cable_c, 10, 100.0),
                (self.setup_b, 1, 2000.0),
            ],
            user=self.user_ana,
        )
        with freeze_time("2027-04-05"):
            plan.action_confirm()
        self.assertResult(self.result(plan, self.ana, "2027 Q1"), achieved=13234.0)

    def test_10_agent_lines(self):
        """Test 10 (R14): agent-line credit; each agent counts the whole line."""
        plan = self.create_plan_pq(participants=self.agencia, credit_rule="agent_line")
        plan2 = self.create_plan_pq(
            participants=self.ana | self.agencia, credit_rule="agent_line"
        )
        self.create_invoice(
            date(2027, 2, 10),
            [
                (self.widget_a, 10, 1000.0, None, self.agencia | self.ana),
                (self.setup_b, 1, 2000.0, None, self.ana),
            ],
            user=self.user_luis,
        )
        with freeze_time("2027-04-05"):
            (plan | plan2).action_confirm()
        self.assertResult(self.result(plan, self.agencia, "2027 Q1"), achieved=10000.0)
        self.assertResult(self.result(plan2, self.ana, "2027 Q1"), achieved=12000.0)
        self.assertResult(self.result(plan2, self.agencia, "2027 Q1"), achieved=10000.0)

    def test_11_team(self):
        """Test 11 (R14, R18): team credit, payee from the team leader."""
        plan = self.create_plan(
            name="Equipo", participant_kind="team", full_payout=50000.0
        )
        self.set_targets(plan, [1000000] * 4)
        plan.write(
            {
                "measure_ids": [Command.create({"kind": "invoiced_amount"})],
                "participant_ids": [Command.create({"team_id": self.team.id})],
            }
        )
        participant = plan.participant_ids
        self.assertEqual(participant.payee_id, self.marta)
        inv_team = self.create_invoice(
            date(2027, 2, 11),
            [(self.widget_a, 100, 1000.0)],
            user=self.user_ana,
            team=self.team,
        )
        self.assertEqual(inv_team.team_id, self.team)
        self.create_invoice(
            date(2027, 2, 12), [(self.widget_a, 80, 1000.0)], user=self.user_ana
        )
        self.create_invoice(
            date(2027, 2, 13),
            [(self.widget_a, 70, 1000.0)],
            user=self.user_ana,
            team=self.team,
            company=self.other_company,
        )
        with freeze_time("2027-04-05"):
            plan.action_confirm()
        result = plan.result_ids.filtered(lambda r: r.period_name == "2027 Q1")
        self.assertResult(
            result, achieved=100000.0, payee_id=self.marta, participant_id=participant
        )

    def _create_order(self, when, lines, currency=None, confirm=True):
        vals = {
            "partner_id": self.cliente.id,
            "user_id": self.user_ana.id,
            "order_line": [
                Command.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": qty,
                        "product_uom_id": (uom or product.uom_id).id,
                        "price_unit": price,
                    }
                )
                for product, qty, price, uom in lines
            ],
        }
        if currency:
            vals["pricelist_id"] = (
                self.env["product.pricelist"]
                .create({"name": "USD", "currency_id": currency.id})
                .id
            )
        with freeze_time(when):
            order = self.env["sale.order"].create(vals)
            if confirm:
                order.action_confirm()
        return order

    def test_12_orders(self):
        """Test 12 (R15, R16): ordered amount and quantity, local order date."""
        plan = self.create_plan_pq(participants=self.ana)
        plan.measure_ids = [Command.clear()] + [
            Command.create({"kind": "ordered_amount"}),
            Command.create({"kind": "ordered_qty"}),
        ]
        so1 = self._create_order(
            datetime(2027, 4, 1, 3, 30), [(self.widget_a, 5, 1000.0, None)]
        )
        self.assertEqual(so1.date_order, datetime(2027, 4, 1, 3, 30))
        so2 = self._create_order(
            datetime(2027, 2, 2, 12, 0),
            [(self.cable_c, 1, 120.0, self.uom_dozen)],
            currency=self.usd,
        )
        self.assertEqual(so2.currency_id, self.usd)
        self._create_order(
            datetime(2027, 2, 3, 12, 0),
            [(self.widget_a, 9, 1000.0, None)],
            confirm=False,
        )
        so4 = self._create_order(
            datetime(2027, 2, 4, 12, 0), [(self.widget_a, 4, 1000.0, None)]
        )
        so4._action_cancel()
        with freeze_time("2027-04-05"):
            plan.action_confirm()
        self.assertResult(self.result(plan, self.ana, "2027 Q1"), achieved=12217.0)
        self.assertResult(self.result(plan, self.ana, "2027 Q2"), achieved=0.0)

    def test_13_participant_dates(self):
        """Test 13 (R19): participant dates limit documents and periods."""
        plan = self.create_plan_pq(participants=self.luis)
        plan.participant_ids.write(
            {"date_start": date(2027, 2, 15), "date_end": date(2027, 3, 31)}
        )
        self.invoice_amount(date(2027, 2, 1), 200000, self.user_luis)
        self.invoice_amount(date(2027, 3, 1), 300000, self.user_luis)
        with freeze_time("2027-04-05"):
            plan.action_confirm()
        self.assertEqual(plan.result_ids.mapped("period_name"), ["2027 Q1"])
        self.assertResult(plan.result_ids, achieved=300000.0, target=1000000.0)

    def test_20_scheduled_update(self):
        """Test 20 (R25): the daily action updates started periods only."""
        with freeze_time("2027-02-15"):
            self.plan_pq.action_confirm()
            self.invoice_amount(date(2027, 2, 10), 100000, self.user_ana)
            self.invoice_amount(date(2027, 5, 10), 100000, self.user_ana)
            ana_q1 = self.result(self.plan_pq, self.ana, "2027 Q1")
            self.assertEqual(ana_q1.achieved, 0.0)
            cron = self.env.ref("sale_commission_oca_target.ir_cron_update_results")
            self.assertEqual(cron.model_id.model, "commission.target.plan")
            self.env["commission.target.plan"]._cron_update_results()
        self.assertEqual(ana_q1.achieved, 100000.0)
        others = (
            self.plan_pq.result_ids.filtered(
                lambda r: r.participant_id.agent_id == self.ana
            )
            - ana_q1
        )
        self.assertEqual(set(others.mapped("achieved")), {0.0})

    def test_21_show_documents(self):
        """Test 21 (R29): Show documents lists the lines that counted."""
        inv1, rinv1 = self._test5_documents()
        with freeze_time("2027-04-05"):
            self.plan_pq.action_confirm()
        ana_q1 = self.result(self.plan_pq, self.ana, "2027 Q1")
        action = ana_q1.action_show_invoice_lines()
        self.assertEqual(action["res_model"], "account.move.line")
        lines = self.env["account.move.line"].search(action["domain"])
        self.assertEqual(lines, inv1.invoice_line_ids | rinv1.invoice_line_ids)
        action = ana_q1.action_show_order_lines()
        self.assertEqual(action["res_model"], "sale.order.line")
        self.assertFalse(self.env["sale.order.line"].search(action["domain"]))
