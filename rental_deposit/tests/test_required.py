# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import RentalDepositCommon


@tagged("post_install", "-at_install")
class TestRequiredDeposit(RentalDepositCommon):
    def test_t17_products(self):
        """T17 (R85, R86, R3): SO-A asks 10,000.00 (2 x 5,000) and its total
        stays 9,000.00; SO-B asks 1,200.00 (20 % of 6,000)."""
        so_a = self._quotation()
        self.assertEqual(so_a.rental_deposit_mode, "products")
        self.assertEqual(so_a.rental_deposit_required, 10000.0)
        self.assertEqual(so_a.amount_total, 9000.0)
        self.assertEqual(so_a.amount_untaxed, 9000.0)
        so_b = self._quotation(
            service=self.s_scaffold, rental_qty=10, start="2027-03-01", end="2027-03-02"
        )
        self.assertEqual(so_b.amount_untaxed, 6000.0)
        self.assertEqual(so_b.rental_deposit_required, 1200.0)
        self.assertEqual(so_b.amount_total, 6000.0)

    def test_t17_order_modes(self):
        """T17 (R87): SO-A in mode fixed 7,500 asks 7,500.00, in mode
        percent 10 % asks 900.00."""
        so_a = self._quotation()
        so_a.write({"rental_deposit_mode": "fixed", "rental_deposit_fixed": 7500.0})
        self.assertEqual(so_a.rental_deposit_required, 7500.0)
        so_a.write({"rental_deposit_mode": "percent", "rental_deposit_percent": 10.0})
        self.assertEqual(so_a.rental_deposit_required, 900.0)
        self.assertEqual(so_a.amount_total, 9000.0)

    def test_t17_mixed_order(self):
        """T17 (R86, R87): SO-M (1 GEN for 4,500.00 + 1 CAB for 500.00):
        products -> 5,000.00; percent 10 % -> 450.00, CAB not counted."""
        so_m = self._quotation(
            rental_qty=1,
            extra_lines=[
                Command.create(
                    {
                        "product_id": self.cable.id,
                        "product_uom_qty": 1,
                        "price_unit": 500,
                    }
                )
            ],
        )
        self.assertEqual(so_m.amount_untaxed, 5000.0)
        self.assertEqual(so_m.rental_deposit_required, 5000.0)
        so_m.write({"rental_deposit_mode": "percent", "rental_deposit_percent": 10.0})
        self.assertEqual(so_m.rental_deposit_required, 450.0)

    def test_r86_percent_of_value(self):
        """R86, R21: percent of the replacement value per item."""
        self._set_deposit_rule(self.gen, "percent_value", 10.0)
        so_a = self._quotation()
        self.assertEqual(so_a.rental_deposit_required, 12000.0)  # 10% x 60,000 x 2

    def test_r86_rule_values(self):
        """R86: a deposit value must be above 0, a percent at most 1000."""
        with self.assertRaises(ValidationError):
            self._set_deposit_rule(self.gen, "fixed", 0.0)
        with self.assertRaises(ValidationError):
            self._set_deposit_rule(self.gen, "percent_rental", 1000.5)
        self._set_deposit_rule(self.gen, "percent_rental", 1000.0)

    def test_r87_recomputed_on_quotation(self):
        """R87: the deposit follows the quotation's lines."""
        so_a = self._quotation()
        so_a.order_line.write({"rental_qty": 3, "product_uom_qty": 9})
        self.assertEqual(so_a.rental_deposit_required, 15000.0)

    def test_t17_partner_without_deposit(self):
        """T17 (R87): P1 marked "No deposit" by U-MGR: a new order has mode
        none, deposit 0, and no deposit record on confirmation."""
        self.customer.with_user(self.user_mgr).write(
            {
                "rental_no_deposit": True,
                "rental_no_deposit_reason": "Cliente con contrato marco",
            }
        )
        order = self._quotation(user=self.user_sal)
        self.assertEqual(order.rental_deposit_mode, "none")
        self.assertEqual(order.rental_deposit_mode_reason, "Cliente con contrato marco")
        self.assertEqual(order.rental_deposit_required, 0.0)
        self._confirm(order, user=self.user_sal)
        self.assertEqual(order.state, "sale")
        self.assertFalse(order.rental_deposit_id)
        self.assertFalse(
            self.env["rental.deposit"].search([("order_id", "=", order.id)])
        )

    def test_t17_salesperson_cannot_choose_none(self):
        """T17 (R87, R5): U-SAL cannot set mode none, nor exempt a customer;
        U-MGR can, with a reason logged in the chatter."""
        order = self._quotation()
        with self.assertRaises(AccessError):
            order.with_user(self.user_sal).write(
                {"rental_deposit_mode": "none", "rental_deposit_mode_reason": "x"}
            )
        with self.assertRaises(AccessError):
            self.customer.with_user(self.user_sal).write(
                {"rental_no_deposit": True, "rental_no_deposit_reason": "x"}
            )
        with self.assertRaises(ValidationError):
            order.with_user(self.user_mgr).write({"rental_deposit_mode": "none"})
        order.with_user(self.user_mgr).write(
            {
                "rental_deposit_mode": "none",
                "rental_deposit_mode_reason": "Evento benéfico",
            }
        )
        self.assertEqual(order.rental_deposit_required, 0.0)
        self.assertIn("Evento benéfico", order.message_ids[0].body)

    def test_r87_change_after_confirmation(self):
        """R5, R89: only a manager changes the deposit of a confirmed order;
        the deposit record follows."""
        order = self._so_a()
        with self.assertRaises(AccessError):
            order.with_user(self.user_sal).write(
                {"rental_deposit_mode": "fixed", "rental_deposit_fixed": 1.0}
            )
        order.with_user(self.user_mgr).write(
            {"rental_deposit_mode": "fixed", "rental_deposit_fixed": 7000.0}
        )
        self.assertEqual(order.rental_deposit_id.amount_required, 7000.0)

    def test_r85_extension_has_no_deposit(self):
        """R85: an extension order asks no deposit."""
        order = self._so_a()
        self._register(order.rental_deposit_id)
        rental = self._rental(order)
        extension = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "warehouse_id": self.warehouse.id,
                "type_id": self.env.ref("rental_base.rental_sale_type").id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.s_gen.id,
                            "rental": True,
                            "rental_type": "rental_extension",
                            "extension_rental_id": rental.id,
                            "rental_qty": 2,
                            "start_date": "2027-03-04",
                            "end_date": "2027-03-05",
                            "product_uom_qty": 4,
                        }
                    )
                ],
            }
        )
        self.assertFalse(extension.rental_deposit_applies)
        self.assertEqual(extension.rental_deposit_required, 0.0)
