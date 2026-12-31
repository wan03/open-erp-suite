# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import RentalDepositCommon


@tagged("post_install", "-at_install")
class TestMultiCompany(RentalDepositCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company2 = cls._create_rental_company(
            "Segunda Compañía Ficticia SRL", cls.env.ref("base.DOP")
        )
        cls.env.user.company_ids = [Command.link(cls.company2.id)]
        cls.user_c2 = cls._create_user(
            "u_c2",
            "Usuario Segunda Compañía",
            "sales_team.group_sale_salesman,stock.group_stock_user,"
            "rental_return.group_rental_charge_manager,account.group_account_invoice",
            company=cls.company2,
        )

    def test_t25_isolation(self):
        """T25 (R4): a user allowed only in C2 does not see C1's deposits or
        their applications."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self._register(deposit)
        env_c2 = self.env(
            user=self.user_c2, context={"allowed_company_ids": self.company2.ids}
        )
        self.assertFalse(env_c2["rental.deposit"].search([]))
        self.assertFalse(env_c2["rental.deposit.application"].search([]))
        self.assertFalse(
            env_c2["account.payment"].search([("rental_deposit_id", "!=", False)])
        )
        self.assertEqual(
            self.env["rental.deposit"].search([("id", "=", deposit.id)]), deposit
        )

    def test_t25_account_of_other_company(self):
        """T25 (R4, R92): an account of C2 as C1's deposit account raises a
        company error."""
        account_c2 = (
            self.env["account.account"]
            .with_company(self.company2)
            .create(
                {
                    "code": "21059001",
                    "name": "Depósitos C2",
                    "account_type": "liability_current",
                    "reconcile": True,
                    "company_ids": [Command.set(self.company2.ids)],
                }
            )
        )
        with self.assertRaises(UserError):
            self.company.rental_deposit_account_id = account_c2

    def test_r86_rule_per_company(self):
        """R86, R4: GEN shared by both companies has its own deposit rule in
        each."""
        self.gen.product_tmpl_id.company_id = False
        self.s_gen.product_tmpl_id.company_id = False
        self._set_deposit_rule(self.gen, "fixed", 800.0, company=self.company2)
        template = self.gen.product_tmpl_id
        self.assertEqual(
            template.with_company(self.company).rental_deposit_value, 5000.0
        )
        self.assertEqual(
            template.with_company(self.company2).rental_deposit_value, 800.0
        )
        self.assertEqual(self._quotation().rental_deposit_required, 10000.0)

    def test_r87_partner_exemption_per_company(self):
        """R87, R4: a customer exempt in C2 still pays a deposit in C1."""
        self.customer.company_id = False
        self.customer.with_company(self.company2).with_user(self.user_mgr).sudo().write(
            {"rental_no_deposit": True, "rental_no_deposit_reason": "Solo en C2"}
        )
        self.assertEqual(self._quotation().rental_deposit_mode, "products")
