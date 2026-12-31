# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of the screens of rental_deposit (standards/testing.md).

The browser's clock is not frozen: these rentals are dated around today."""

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
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.warehouse.rental_allowed = True
        cls.deposit_account = (
            cls.env["account.account"]
            .with_company(cls.company)
            .create(
                {
                    "code": "21059888",
                    "name": "Depósitos de clientes (tour)",
                    "account_type": "liability_current",
                    "reconcile": True,
                    "company_ids": [Command.set(cls.company.ids)],
                }
            )
        )
        cls.gen = cls.env["product.product"].create(
            {
                "name": "Generador de tour",
                "type": "consu",
                "is_storable": True,
                "company_id": cls.company.id,
            }
        )
        cls.gen.product_tmpl_id.with_company(cls.company).write(
            {"rental_deposit_type": "fixed", "rental_deposit_value": 5000.0}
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
        groups = "base.group_user,rental_base.group_rental_menu,"
        cls.user_mgr = cls._user(
            "tour_dep_mgr",
            groups + "rental_return.group_rental_charge_manager,"
            "account.group_account_invoice,stock.group_stock_user",
        )
        cls.user_acc = cls._user(
            "tour_dep_acc", groups + "account.group_account_manager"
        )
        cls.company.with_user(cls.user_acc).sudo().write(
            {
                "rental_tax_treatment_deposit": "guarantee",
                "rental_deposit_account_id": cls.deposit_account.id,
                "rental_deposit_due_default": "before_pickup",
            }
        )
        cls.cash = cls.env["account.journal"].search(
            [("company_id", "=", cls.company.id), ("type", "in", ("cash", "bank"))],
            order="type desc",
            limit=1,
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
            user.group_ids += cls.env.ref("mrp.group_mrp_user")
        return user

    def _order(self, customer, start_days=-3, end_days=-1):
        today = fields.Date.context_today(self.env.user)
        start = today + timedelta(days=start_days)
        end = today + timedelta(days=end_days)
        order = self.env["sale.order"].create(
            {
                "partner_id": customer.id,
                "warehouse_id": self.warehouse.id,
                "type_id": self.env.ref("rental_base.rental_sale_type").id,
                "user_id": self.user_mgr.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.s_gen.id,
                            "rental": True,
                            "rental_type": "new_rental",
                            "rental_qty": 2,
                            "start_date": start,
                            "end_date": end,
                            "product_uom_qty": 2 * ((end - start).days + 1),
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        return order

    def _register(self, deposit, amount):
        deposit._rental_deposit_register_payment(
            self.cash,
            self.cash.inbound_payment_method_line_ids[:1],
            amount,
            fields.Date.context_today(self.env.user),
        )

    def _deliver_and_return(self, order):
        picking = order.picking_ids.filtered(
            lambda p: p.picking_type_code == "outgoing"
        )
        picking.action_assign()
        for move in picking.move_ids:
            move.write({"quantity": move.product_uom_qty, "picked": True})
        picking.button_validate()
        back = order.picking_ids.filtered(
            lambda p: p.state not in ("done", "cancel")
        )
        for move in back.move_ids:
            move.write({"quantity": move.product_uom_qty, "picked": True})
        back.with_context(skip_backorder=True).button_validate()

    def test_tour_register(self):
        """T17, T20 (R87, R91): the deposit next to the totals of the order,
        and a manager registers part of it."""
        customer = self.env["res.partner"].create({"name": "Cliente Depósito Tour"})
        order = self._order(customer)
        self.start_tour(
            f"/odoo/action-rental_base.action_rental_orders/{order.id}",
            "rental_deposit_register_tour",
            login="tour_dep_mgr",
        )
        deposit = order.rental_deposit_id
        self.assertEqual(deposit.amount_received, 4000.0)
        self.assertEqual(deposit.state, "partial")

    def test_tour_override(self):
        """T19 (R88): a manager authorises the handover without the
        deposit."""
        customer = self.env["res.partner"].create({"name": "Cliente Sin Depósito Tour"})
        order = self._order(customer)
        self.start_tour(
            f"/odoo/action-rental_base.action_rental_orders/{order.id}",
            "rental_deposit_override_tour",
            login="tour_dep_mgr",
        )
        self.assertEqual(order.rental_deposit_override_user_id, self.user_mgr)

    def test_tour_settle(self):
        """T21 (R101): a manager settles a deposit after the return: the
        charge invoice is paid from it and the rest is returned."""
        customer = self.env["res.partner"].create({"name": "Cliente Liquidación Tour"})
        order = self._order(customer)
        deposit = order.rental_deposit_id
        self._register(deposit, 10000.0)
        self._deliver_and_return(order)
        rental = self.env["sale.rental"].search([("start_order_id", "=", order.id)])
        self.company.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_damage": "service"}
        )
        charge = self.env["rental.charge"]._rental_create_charge(
            rental, "other", 1, 1600.0, "Cargo de tour"
        )
        charge.action_confirm()
        charge.action_invoice()
        charge.invoice_line_id.move_id.action_post()
        self.start_tour(
            f"/odoo/rental_deposits/{deposit.id}",
            "rental_deposit_settle_tour",
            login="tour_dep_mgr",
        )
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(deposit.amount_applied, 1600.0)
        self.assertEqual(deposit.amount_refunded, 8400.0)

    def test_tour_settings(self):
        """R92: "Create account" in the rental settings."""
        self.company.rental_deposit_account_id = False
        self.start_tour(
            "/odoo/action-rental_base.action_rental_configuration",
            "rental_deposit_settings_tour",
            login="admin",
        )
        account = self.company.rental_deposit_account_id
        self.assertEqual(account.with_company(self.company).code, "21059777")
        self.assertEqual(account.account_type, "liability_current")

    def test_tour_portal(self):
        """R87, R94, R98: the customer sees the deposit of their order in the
        portal, downloads the receipt and opens the payment page."""
        portal = mail_new_test_user(
            self.env,
            login="tour_dep_portal",
            name="Cliente Portal Tour",
            email="cliente.portal@example.com",
            groups="base.group_portal",
        )
        order = self._order(portal.partner_id, start_days=1, end_days=3)
        self._register(order.rental_deposit_id, 4000.0)
        self.start_tour(
            order.get_portal_url(),
            "rental_deposit_portal_tour",
            login="tour_dep_portal",
        )
