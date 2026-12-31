# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of the screens of rental_late_fee (standards/testing.md).

The browser's clock is not frozen: these rentals are dated around today. The
policy caps the fee at 100.00 per item, so the amounts do not depend on the
time of day the tests run."""

from datetime import timedelta

from odoo import Command, fields
from odoo.tests import HttpCase, tagged

from odoo.addons.mail.tests.common import mail_new_test_user


@tagged("post_install", "-at_install")
class TestTours(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env.company
        cls.company.rental_tz = "UTC"
        cls.company.rental_return_cutoff = 18.0
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.warehouse.rental_allowed = True
        cls.categ = cls.env["product.category"].create({"name": "Categoría de tour"})
        cls.gen = cls.env["product.product"].create(
            {
                "name": "Generador de tour",
                "type": "consu",
                "is_storable": True,
                "categ_id": cls.categ.id,
                "company_id": cls.company.id,
            }
        )
        cls.s_gen = cls.env["product.product"].create(
            {
                "name": "Alquiler de generador de tour (día)",
                "type": "service",
                "uom_id": cls.env.ref("uom.product_uom_day").id,
                "list_price": 1500.0,
                "taxes_id": [Command.clear()],
                "must_have_dates": True,
                "rented_product_id": cls.gen.id,
                "company_id": cls.company.id,
            }
        )
        cls.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": cls.gen.id,
                "inventory_quantity": 10,
                "location_id": cls.warehouse.rental_in_location_id.id,
            }
        ).action_apply_inventory()
        cls.policy = cls.env["rental.late.fee.policy"].create(
            {
                "name": "Política de tour",
                "company_id": cls.company.id,
                "period": "day",
                "rate": 800.0,
                "cap_type": "amount",
                "cap_value": 100.0,
            }
        )
        cls.gen.product_tmpl_id.with_company(
            cls.company
        ).rental_late_fee_policy_id = cls.policy
        groups = "base.group_user,rental_base.group_rental_menu,"
        cls.user_sal = cls._user(
            "tour_sal", groups + "sales_team.group_sale_salesman,stock.group_stock_user"
        )
        cls.user_mgr = cls._user(
            "tour_mgr",
            groups + "rental_return.group_rental_charge_manager,"
            "account.group_account_invoice,stock.group_stock_user",
        )
        cls.user_acc = cls._user("tour_acc", groups + "account.group_account_manager")
        cls.company.with_user(cls.user_acc).sudo().write(
            {"rental_tax_treatment_late": "additional_rent"}
        )

    @classmethod
    def _user(cls, login, groups):
        user = mail_new_test_user(
            cls.env,
            login=login,
            name=login.replace("_", " ").title(),
            email=f"{login}@example.com",
            groups=groups,
            tz="UTC",
        )
        if "mrp.bom" in cls.env:
            # confirming an order looks for kits (sale_mrp is not installed)
            user.group_ids += cls.env.ref("mrp.group_mrp_user")
        return user

    def _late_order(self, customer_name, qty=2, user=None):
        """A rental of ``qty`` items, delivered, that ended two days ago."""
        today = fields.Date.context_today(self.env.user)
        start = today - timedelta(days=5)
        end = today - timedelta(days=2)
        customer = self.env["res.partner"].create({"name": customer_name})
        order = self.env["sale.order"].create(
            {
                "partner_id": customer.id,
                "warehouse_id": self.warehouse.id,
                "type_id": self.env.ref("rental_base.rental_sale_type").id,
                "user_id": (user or self.user_sal).id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.s_gen.id,
                            "rental": True,
                            "rental_type": "new_rental",
                            "rental_qty": qty,
                            "start_date": start,
                            "end_date": end,
                            "product_uom_qty": qty * ((end - start).days + 1),
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        picking = order.picking_ids
        picking.action_assign()
        for move in picking.move_ids:
            move.write({"quantity": move.product_uom_qty, "picked": True})
        picking.button_validate()
        rental = self.env["sale.rental"].search([("start_order_id", "=", order.id)])
        return order, rental

    def test_tour_policy(self):
        """R65, R5: a charges manager creates a policy with a cap."""
        self.start_tour(
            "/odoo/rental_late_fee_policies",
            "rental_late_fee_policy_tour",
            login="tour_mgr",
        )
        policy = self.env["rental.late.fee.policy"].search(
            [("name", "=", "Andamios de tour por hora")]
        )
        self.assertEqual(policy.period, "hour")
        self.assertEqual(policy.rate, 100.0)
        self.assertEqual(policy.cap_type, "amount")
        self.assertEqual(policy.cap_value, 1000.0)
        self.assertEqual(policy.company_id, self.company)

    def test_tour_category(self):
        """R67: a policy set on a product category."""
        categ = self.env["product.category"].create({"name": "Andamios de tour"})
        self.start_tour(
            f"/odoo/action-product.product_category_action_form/{categ.id}",
            "rental_late_fee_category_tour",
            login="admin",
        )
        self.assertEqual(
            categ.with_company(self.company).rental_late_fee_policy_id, self.policy
        )

    def test_tour_return_wizard(self):
        """T4, T10 (R14, R67, R76): the return wizard shows the policy and
        the estimate before confirming; the charge is then created."""
        order, rental = self._late_order("Cliente de Tour Retraso")
        self.start_tour(
            f"/odoo/action-rental_base.action_rental_orders/{order.id}",
            "rental_late_fee_wizard_tour",
            login="tour_sal",
        )
        charge = rental.charge_ids
        self.assertEqual(charge.kind, "late")
        self.assertEqual(charge.amount, 200.0)
        self.assertEqual(charge.state, "draft")

    def test_tour_waive_in_wizard(self):
        """T11 (R77): a manager ticks "do not charge lateness" in the
        wizard: the charge is created waived."""
        # salespeople see their own orders only
        order, rental = self._late_order(
            "Cliente de Tour Condonado", user=self.user_mgr
        )
        self.start_tour(
            f"/odoo/action-rental_base.action_rental_orders/{order.id}",
            "rental_late_fee_waive_tour",
            login="tour_mgr",
        )
        charge = rental.charge_ids
        self.assertEqual(charge.state, "waived")
        self.assertEqual(charge.amount_computed, 200.0)

    def test_tour_overdue_list(self):
        """T2, T10 (R15, R67, R76): the overdue list and the rental form
        show the estimated charge to date and where the policy comes
        from."""
        self._late_order("Cliente de Tour Lista")
        self.start_tour(
            "/odoo/rental_overdue_returns",
            "rental_late_fee_overdue_tour",
            login="tour_sal",
        )

    def test_tour_charge_details(self):
        """T4 (R74): the charge form shows the details of the computation."""
        order, rental = self._late_order("Cliente de Tour Detalle")
        wizard_action = order.action_rental_return()
        wizard = (
            self.env["rental.return.wizard"]
            .with_context(**wizard_action["context"])
            .create({})
        )
        wizard.line_ids.qty_good = 2
        wizard.action_confirm()
        charge = rental.charge_ids
        self.start_tour(
            f"/odoo/rental_charges/{charge.id}",
            "rental_late_fee_charge_tour",
            login="tour_mgr",
        )

    def test_tour_settings(self):
        """R66, R76: the company's default policy and the estimate in
        reminders, in the rental settings."""
        self.start_tour(
            "/odoo/action-rental_base.action_rental_configuration",
            "rental_late_fee_settings_tour",
            login="admin",
        )
        self.assertEqual(self.company.rental_late_fee_policy_id, self.policy)
        self.assertTrue(self.company.rental_reminder_show_estimate)
