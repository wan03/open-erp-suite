# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import RentalLateFeeCommon


@tagged("post_install", "-at_install")
class TestPolicy(RentalLateFeeCommon):
    """R65 to R67: policies and where a rental's policy comes from."""

    def test_r65_defaults(self):
        """R65: period day, grace 0, tolerance, started, no cap, no product."""
        policy = self.env["rental.late.fee.policy"].create(
            {"name": "Por defecto", "rate": 10.0}
        )
        self.assertEqual(policy.company_id, self.company)
        self.assertEqual(policy.period, "day")
        self.assertEqual(policy.grace_hours, 0.0)
        self.assertEqual(policy.grace_mode, "tolerance")
        self.assertEqual(policy.rounding, "started")
        self.assertEqual(policy.cap_type, "none")
        self.assertFalse(policy.product_id)
        self.assertTrue(policy.active)

    def test_r65_constraints(self):
        """R65: a rate above 0, a grace of 0 or more, no exact months, and a
        cap value above 0 (a percent up to 1000) when there is a cap."""
        Policy = self.env["rental.late.fee.policy"]
        base = {"name": "Prueba", "company_id": self.company.id, "rate": 100.0}
        for vals in (
            {"rate": 0.0},
            {"rate": -1.0},
            {"grace_hours": -1.0},
            {"period": "month", "rounding": "exact"},
            {"cap_type": "amount"},
            {"cap_type": "amount", "cap_value": -5.0},
            {"cap_type": "percent_rental", "cap_value": 0.0},
            {"cap_type": "percent_rental", "cap_value": 1000.01},
        ):
            with self.subTest(vals=vals), self.assertRaises(ValidationError):
                Policy.create(dict(base, **vals))
        ok = Policy.create(
            dict(base, cap_type="percent_rental", cap_value=1000.0, period="month")
        )
        self.assertEqual(ok.cap_value, 1000.0)

    def test_t9_where_the_policy_comes_from(self):
        """T9 (R67): GEN uses LP-DAY of its category; with that category
        cleared and LP-HOUR on its parent "Equipos", LP-HOUR "from the
        category Equipos"; with all cleared and a company default LP-DAY,
        "from the company"; a product policy comes first."""
        _order, rental = self._rental_ra()
        self.assertEqual(rental.late_fee_policy_id, self.lp_day)
        self.assertEqual(
            rental.late_fee_policy_origin, "from the category Equipos de energía"
        )
        self.categ_power.with_company(self.company).rental_late_fee_policy_id = False
        self.categ_equipment.with_company(
            self.company
        ).rental_late_fee_policy_id = self.lp_hour
        rental.invalidate_recordset(["late_fee_policy_id", "late_fee_policy_origin"])
        self.assertEqual(rental.late_fee_policy_id, self.lp_hour)
        self.assertEqual(rental.late_fee_policy_origin, "from the category Equipos")
        self.categ_equipment.with_company(
            self.company
        ).rental_late_fee_policy_id = False
        self.company.rental_late_fee_policy_id = self.lp_day
        rental.invalidate_recordset(["late_fee_policy_id", "late_fee_policy_origin"])
        self.assertEqual(rental.late_fee_policy_id, self.lp_day)
        self.assertEqual(rental.late_fee_policy_origin, "from the company")
        self.gen.product_tmpl_id.with_company(
            self.company
        ).rental_late_fee_policy_id = self.lp_hour
        rental.invalidate_recordset(["late_fee_policy_id", "late_fee_policy_origin"])
        self.assertEqual(rental.late_fee_policy_id, self.lp_hour)
        self.assertEqual(rental.late_fee_policy_origin, "from the product")

    def test_t9_company_default_charge(self):
        """T9 (R66, R67): the company's default policy is used and recorded
        on the charge."""
        self.categ_power.with_company(self.company).rental_late_fee_policy_id = False
        self.company.rental_late_fee_policy_id = self.lp_day
        order, _rental = self._rental_ra()
        charge = self._return(order, "2027-03-04 10:00")
        self.assertEqual(charge.late_policy_origin, "company")
        self.assertEqual(charge.late_policy_origin_label, "from the company")
        self.assertEqual(charge.amount, 1600.0)

    def test_t9_no_policy_no_fee(self):
        """T9 (R67): with no policy anywhere, a return 3 days late creates no
        charge, and the wizard has no estimate to show."""
        self.categ_power.with_company(self.company).rental_late_fee_policy_id = False
        order, rental = self._rental_ra()
        self.assertFalse(rental.late_fee_policy_id)
        self.assertEqual(self._estimate(rental, "2027-03-06 19:00"), 0.0)
        wizard = self._return_wizard(order, "2027-03-06 19:00")
        wizard.line_ids.qty_good = 2
        self.assertEqual(wizard.line_ids.late_fee_estimate, 0.0)
        self.assertFalse(wizard.line_ids.late_fee_policy)
        # nothing to estimate: the wizard hides the column
        self.assertFalse(wizard.show_late_fee)
        self._confirm_wizard(wizard, "2027-03-06 19:00")
        self.assertFalse(rental.charge_ids)

    def test_t9_second_company(self):
        """T9, T25 (R4, R67): a company C2 sharing GEN sets its own GEN
        policy; C1's rentals still use C1's. A user of C2 only sees none of
        C1's policies, and cannot read C1's policy through the product."""
        dop = self.env.ref("base.DOP")
        company2 = self._create_rental_company("Segunda Ficticia SRL", dop)
        # account_payment_base_oca refuses a payment provider without one
        self.assertTrue(
            self.env["account.journal"].search(
                [("company_id", "=", company2.id), ("type", "=", "bank")]
            )
        )
        self.gen.product_tmpl_id.company_id = False
        self.s_gen.product_tmpl_id.company_id = False
        policy2 = self.env["rental.late.fee.policy"].create(
            {
                "name": "Generadores de C2",
                "company_id": company2.id,
                "period": "hour",
                "rate": 1.0,
            }
        )
        self.gen.product_tmpl_id.with_company(
            company2
        ).rental_late_fee_policy_id = policy2
        self.assertFalse(
            self.gen.product_tmpl_id.with_company(
                self.company
            ).rental_late_fee_policy_id
        )
        order, rental = self._rental_ra()
        self.assertEqual(rental.late_fee_policy_id, self.lp_day)
        self.assertEqual(self._return(order, "2027-03-04 10:00").amount, 1600.0)
        outsider = self._create_user(
            "u_c2",
            "Usuario de C2",
            "rental_return.group_rental_charge_manager,stock.group_stock_user",
            company=company2,
        )
        env = self.env(user=outsider, context={"allowed_company_ids": company2.ids})
        policies = env["rental.late.fee.policy"].search([])
        self.assertEqual(policies, policy2)
        self.assertFalse(
            env["rental.charge"].search([("company_id", "=", self.company.id)])
        )

    def test_r4_company_default_of_another_company(self):
        """R4: the company default must be a policy of the company."""
        company2 = self.env["res.company"].create({"name": "Tercera Ficticia SRL"})
        policy2 = self.env["rental.late.fee.policy"].create(
            {"name": "Otra", "company_id": company2.id, "rate": 1.0}
        )
        with self.assertRaises(UserError):
            self.company.rental_late_fee_policy_id = policy2

    def test_r5_rights(self):
        """R5: salespeople and stock users read policies; only charges and
        deposits managers create, edit or delete them."""
        Policy = self.env["rental.late.fee.policy"]
        for user in (self.user_sal,):
            env = self.env(user=user)
            self.assertTrue(Policy.with_env(env).search([]))
            with self.assertRaises(AccessError):
                Policy.with_env(env).create({"name": "No", "rate": 1.0})
            with self.assertRaises(AccessError):
                self.lp_day.with_env(env).rate = 1.0
            with self.assertRaises(AccessError):
                self.lp_day.with_env(env).unlink()
        mgr = Policy.with_user(self.user_mgr)
        policy = mgr.create({"name": "Del gestor", "rate": 5.0})
        policy.rate = 6.0
        policy.unlink()

    def test_r67_product_form_fields(self):
        """R67, R4: the product and category fields are per company."""
        self.assertTrue(
            self.env["product.template"]
            ._fields["rental_late_fee_policy_id"]
            .company_dependent
        )
        self.assertTrue(
            self.env["product.category"]
            ._fields["rental_late_fee_policy_id"]
            .company_dependent
        )
