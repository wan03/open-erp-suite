# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of the screens of rental_return (standards/testing.md).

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
        cls.gen = cls.env["product.product"].create(
            {
                "name": "Generador de tour",
                "type": "consu",
                "is_storable": True,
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
            {
                "rental_tax_treatment_damage": "service",
                "rental_tax_treatment_loss": "compensation",
                "rental_compensation_tax_none": True,
            }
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

    def _delivered_order(self, customer_name, start_days, end_days, qty=2, user=None):
        today = fields.Date.context_today(self.env.user)
        start = today + timedelta(days=start_days)
        end = today + timedelta(days=end_days)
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

    def test_tour_return_wizard(self):
        """T3, T15 (R14): a salesperson records 1 item back in good condition
        and 1 damaged from the rental order."""
        order, rental = self._delivered_order("Cliente de Tour", -3, 0)
        self.start_tour(
            f"/odoo/action-rental_base.action_rental_orders/{order.id}",
            "rental_return_wizard_tour",
            login="tour_sal",
        )
        self.assertEqual(rental.qty_returned, 2)
        self.assertEqual(rental.qty_pending, 0)
        charge = rental.charge_ids
        self.assertEqual(charge.kind, "damage")
        self.assertEqual(charge.amount, 500.0)
        self.assertEqual(charge.state, "draft")

    def test_tour_overdue_list(self):
        """T2 (R15): the overdue list, and the return wizard opened from a row
        and closed without recording anything."""
        _order, rental = self._delivered_order("Cliente de Tour Atrasado", -5, -2)
        self.start_tour(
            "/odoo/rental_overdue_returns",
            "rental_return_overdue_tour",
            login="tour_sal",
        )
        self.assertEqual(rental.qty_pending, 2)

    def test_tour_charge(self):
        """T11, T12 (R23 to R25): a manager confirms a charge, reduces it and
        invoices it."""
        _order, rental = self._delivered_order("Cliente de Tour Cargos", -5, -2)
        charge = self.env["rental.charge"]._rental_create_charge(
            rental, "damage", 1, 1600.0, "Daño de tour"
        )
        self.start_tour(
            f"/odoo/rental_charges/{charge.id}",
            "rental_return_charge_tour",
            login="tour_mgr",
        )
        self.assertEqual(charge.amount, 800.0)
        self.assertEqual(charge.amount_original, 1600.0)
        self.assertEqual(charge.waive_category, "goodwill")
        self.assertEqual(charge.state, "confirmed")
        self.assertEqual(charge.invoice_id.state, "draft")
        self.assertEqual(charge.invoice_line_id.price_unit, 800.0)

    def test_tour_extend(self):
        """T13 (R18): an extension agreed after the due date, from the rental
        form, with the banner on the quotation."""
        order, rental = self._delivered_order("Cliente de Tour Extensión", -5, -2)
        self.start_tour(
            f"/odoo/action-sale_rental.sale_rental_action/{rental.id}",
            "rental_return_extend_tour",
            login="tour_sal",
        )
        line = self.env["sale.order.line"].search(
            [("extension_rental_id", "=", rental.id)]
        )
        self.assertEqual(len(line), 1)
        self.assertEqual(str(line.end_date), "2099-12-31")
        self.assertEqual(line.order_id.state, "draft")
        self.assertEqual(line.order_id.partner_id, order.partner_id)

    def test_tour_legal_settings(self):
        """T24 (R30 to R33): an accounting administrator chooses legal
        settings; each choice is logged with their name."""
        before = self.env["rental.legal.choice"].search([])
        self.company.sudo().write(
            {
                "rental_tax_treatment_deposit": False,
                "rental_compensation_tax_none": False,
            }
        )
        self.start_tour(
            "/odoo/rental_legal_settings",
            "rental_return_legal_tour",
            login="tour_acc",
        )
        self.assertEqual(self.company.rental_tax_treatment_deposit, "guarantee")
        self.assertTrue(self.company.rental_compensation_tax_none)
        new = self.env["rental.legal.choice"].search([]) - before
        self.assertEqual(
            set(new.filtered(lambda c: c.user_id == self.user_acc).mapped("setting")),
            {"deposit", "compensation_tax"},
        )

    def test_tour_settings(self):
        """R10, R16, R17: the rental settings show the cut-off time and both
        kinds of reminders."""
        self.start_tour(
            "/odoo/action-rental_base.action_rental_configuration",
            "rental_return_settings_tour",
            login="admin",
        )
        self.assertEqual(self.company.rental_return_cutoff, 17.5)
