# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Access rights and companies (spec section G)."""

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import TargetPlanCommon


@tagged("post_install", "-at_install")
class TestAccess(TargetPlanCommon):
    def test_22_access(self):
        """Test 22 (R37, R38): commission groups and company rules."""
        self.plan_pq.action_confirm()
        commission_user = new_test_user(
            self.env,
            login="target_reader",
            groups="base.group_user,commission_oca.group_commission_user",
            company_id=self.company.id,
        )
        plan = self.plan_pq.with_user(commission_user)
        self.assertEqual(plan.name, "PQ")
        with self.assertRaises(AccessError):
            plan.write({"name": "No"})
        results = self.env["commission.target.result"].with_user(commission_user)
        self.assertEqual(results.search_count([("plan_id", "=", plan.id)]), 8)
        self.assertTrue(plan.period_ids.mapped("target"))
        with self.assertRaises(AccessError):
            results.search([("plan_id", "=", plan.id)])[0].achieved = 1.0
        internal = new_test_user(
            self.env,
            login="target_nobody",
            groups="base.group_user",
            company_id=self.company.id,
        )
        with self.assertRaises(AccessError):
            self.env["commission.target.result"].with_user(internal).search([])
        with self.assertRaises(AccessError):
            self.env["commission.target.plan"].with_user(internal).search([])
        # Company rules
        other_plan = self.create_plan(name="Otra", company_id=self.other_company.id)
        Plan = self.env["commission.target.plan"].with_user(self.user_marta)
        visible = Plan.search([])
        self.assertIn(self.plan_pq, visible)
        self.assertNotIn(other_plan, visible)
        both = self.env["commission.target.plan"].search([])
        self.assertIn(other_plan, both)
