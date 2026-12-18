# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 23: the plan journey in the browser (R30, R39, R40)."""

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestTour(HttpCase):
    def test_23_tour(self):
        """Test 23 (R30, R39, R40): Marta creates and confirms a plan."""
        payout = self.env.ref(
            "sale_commission_oca_target.commission_target_plan_payout"
        )
        marta = new_test_user(
            self.env,
            login="marta_tour",
            name="Marta Díaz",
            groups="base.group_user,sales_team.group_sale_salesman,"
            "commission_oca.group_commission_manager",
        )
        ana = new_test_user(
            self.env,
            login="ana_tour",
            name="Ana Pérez",
            groups="base.group_user,sales_team.group_sale_salesman",
        )
        (marta.partner_id | ana.partner_id).write(
            {"agent": True, "agent_type": "agent", "commission_id": payout.id}
        )
        marta.company_ids = [Command.set(self.env.company.ids)]
        self.start_tour(
            "/odoo", "sale_commission_oca_target_plan_tour", login="marta_tour"
        )
        plan = self.env["commission.target.plan"].search([("name", "=", "Tour plan")])
        self.assertEqual(plan.state, "confirmed")
        self.assertEqual(plan.result_ids.mapped("payee_id"), ana.partner_id)
        self.assertEqual(len(plan.result_ids), 4)
        self.assertEqual(set(plan.period_ids.mapped("target")), {100000.0})
        self.assertEqual(plan.full_payout, 10000.0)
        self.assertEqual(plan.credit_rule, "salesperson")
