# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import RentalReturnCommon


@tagged("post_install", "-at_install")
class TestMultiCompany(RentalReturnCommon):
    def test_t25_other_company_sees_nothing(self):
        """T25 (R4): a user allowed only in C2 does not see C1's rentals,
        charges, losses, reminder steps or logs."""
        order, rental = self._rental_ra()
        self.env["rental.charge"]._rental_create_charge(
            rental, "damage", 1, 500.0, "Daño de prueba"
        )
        company2 = self.env["res.company"].create({"name": "Segunda Ficticia SRL"})
        outsider = self._create_user(
            "u_c2",
            "Usuario de C2",
            "rental_return.group_rental_charge_manager,stock.group_stock_user,"
            "account.group_account_manager",
            company=company2,
        )
        env = self.env(user=outsider, context={"allowed_company_ids": company2.ids})
        for model in (
            "sale.rental",
            "rental.charge",
            "rental.loss",
            "rental.reminder.log",
            "rental.legal.choice",
        ):
            self.assertFalse(
                env[model].search([("company_id", "=", self.company.id)]), model
            )
        steps = env["rental.reminder.step"].search([])
        self.assertEqual(steps.company_id, company2)

    def test_r4_check_company(self):
        """R4: a charge product of another company is refused."""
        company2 = self.env["res.company"].create({"name": "Segunda Ficticia SRL"})
        with self.assertRaises(UserError):
            self.company.rental_charge_product_damage_id = (
                company2.rental_charge_product_damage_id
            )

    def test_r26_products_per_company(self):
        """R26: each company gets its four service products, sellable, with no
        tax."""
        company2 = self.env["res.company"].create({"name": "Segunda Ficticia SRL"})
        products = (
            company2.rental_charge_product_late_id
            | company2.rental_charge_product_damage_id
            | company2.rental_charge_product_loss_id
            | company2.rental_charge_product_other_id
        )
        self.assertEqual(len(products), 4)
        self.assertEqual(set(products.mapped("type")), {"service"})
        self.assertTrue(all(products.mapped("sale_ok")))
        self.assertFalse(products.taxes_id)
        self.assertEqual(products.company_id, company2)
        self.assertEqual(
            company2.rental_charge_product_late_id.with_context(lang="en_US").name,
            "Late return charge",
        )
