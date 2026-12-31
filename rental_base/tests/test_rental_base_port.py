# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Tests added by the 19.0 port (issue #87): bugs found in the vendored code,
orders that have nothing to do with rentals, and multi-company behaviour."""

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestRentalBasePort(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.uom_day = cls.env.ref("uom.product_uom_day")
        cls.rental_type = cls.env.ref("rental_base.rental_sale_type")
        cls.customer = cls.env["res.partner"].create({"name": "Cliente Ficticio"})
        cls.other_customer = cls.env["res.partner"].create(
            {"name": "Otro Cliente Ficticio"}
        )
        cls.tent = cls.env["product.product"].create(
            {"name": "Carpa de prueba", "type": "consu", "is_storable": True}
        )
        cls.tent_rental = cls.env["product.product"].create(
            {
                "name": "Alquiler de carpa de prueba",
                "type": "service",
                "uom_id": cls.uom_day.id,
                "list_price": 25.0,
                "taxes_id": [Command.clear()],
                "must_have_dates": True,
                "rented_product_id": cls.tent.id,
            }
        )
        # A service sold with start and end dates, that is not a rental.
        cls.maintenance = cls.env["product.product"].create(
            {
                "name": "Mantenimiento de prueba",
                "type": "service",
                "list_price": 40.0,
                "taxes_id": [Command.clear()],
                "must_have_dates": True,
            }
        )

    def _rental_order(self, company=None, **vals):
        company = company or self.env.company
        order_model = self.env["sale.order"].with_company(company)
        return order_model.with_context(default_type_id=self.rental_type.id).create(
            {
                "partner_id": self.customer.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.tent_rental.id,
                            "rental": True,
                            "rental_type": "new_rental",
                            "rental_qty": 1,
                            "start_date": "2026-05-04",
                            "end_date": "2026-05-06",
                            "product_uom_qty": 3,
                        }
                    )
                ],
                **vals,
            }
        )

    def test_normal_order_type_follows_customer(self):
        """Bug: rental_base kept the order type of every order fixed once set,
        so a normal order did not take the type of a new customer any more
        (sale_order_type's behaviour)."""
        type_a = self.env["sale.order.type"].create({"name": "Mostrador"})
        type_b = self.env["sale.order.type"].create({"name": "Mayorista"})
        self.customer.sale_type = type_a
        self.other_customer.sale_type = type_b
        order_form = Form(self.env["sale.order"])
        order_form.partner_id = self.customer
        self.assertEqual(order_form.type_id, type_a)
        order_form.partner_id = self.other_customer
        self.assertEqual(order_form.type_id, type_b)

    def test_rental_order_type_is_sticky(self):
        """Orders started from the rental menus keep the rental type when the
        customer has another type."""
        type_a = self.env["sale.order.type"].create({"name": "Mostrador"})
        self.other_customer.sale_type = type_a
        order_form = Form(
            self.env["sale.order"].with_context(default_type_id=self.rental_type.id)
        )
        order_form.partner_id = self.customer
        self.assertEqual(order_form.type_id, self.rental_type)
        order_form.partner_id = self.other_customer
        self.assertEqual(order_form.type_id, self.rental_type)

    def test_dates_of_other_lines_stay_editable(self):
        """Bug: on a confirmed order, rental_base refused to change the dates
        of every line, also of services that are not rentals."""
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.maintenance.id,
                            "start_date": "2026-05-01",
                            "end_date": "2026-05-31",
                        }
                    )
                ],
            }
        )
        order.action_confirm()
        self.assertFalse(order.is_rental_order)
        order.order_line.end_date = "2026-06-30"
        self.assertEqual(order.order_line.end_date, fields.Date.to_date("2026-06-30"))

    def test_default_dates_of_other_orders_unchanged(self):
        """Bug: rental_base replaced the default dates of every order by the
        first start date and last end date of its lines, so on an order that
        is not a rental the default period set by the user shrank to the
        dates of the last line edited."""
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "default_start_date": "2026-05-01",
                "default_end_date": "2026-05-31",
            }
        )
        order.order_line = [
            Command.create(
                {
                    "product_id": self.maintenance.id,
                    "start_date": "2026-05-01",
                    "end_date": "2026-05-15",
                }
            )
        ]
        self.assertEqual(order.default_end_date, fields.Date.to_date("2026-05-31"))

    def test_default_dates_of_rental_orders_follow_lines(self):
        order = self._rental_order()
        self.assertEqual(order.default_start_date, fields.Date.to_date("2026-05-04"))
        self.assertEqual(order.default_end_date, fields.Date.to_date("2026-05-06"))

    def test_rental_dates_locked_after_confirmation(self):
        order = self._rental_order()
        order.action_confirm()
        with self.assertRaisesRegex(UserError, "Update Times"):
            order.order_line.end_date = "2026-05-07"

    def _update_times(self, order, start, end):
        wizard = (
            self.env["update.sale.line.date"]
            .with_context(active_id=order.id, active_model="sale.order")
            .create({"date_start": start, "date_end": end})
        )
        wizard.action_confirm()
        return wizard

    def test_update_times_before_delivery(self):
        """Bug: the Update Times wizard failed on a confirmed rental whose
        items have not left yet, because the return move only exists once
        they are delivered."""
        order = self._rental_order()
        order.action_confirm()
        self._update_times(order, "2026-05-05", "2026-05-08")
        line = order.order_line
        self.assertEqual(line.start_date, fields.Date.to_date("2026-05-05"))
        self.assertEqual(line.end_date, fields.Date.to_date("2026-05-08"))
        out_move = line.move_ids.filtered(lambda m: m.state != "cancel")
        self.assertEqual(out_move.date.date(), fields.Date.to_date("2026-05-05"))

    def test_update_times_after_delivery(self):
        """Once the items have left, the end date moves the return, and the
        start date can no longer change."""
        order = self._rental_order()
        order.action_confirm()
        tent_quant = self.env["stock.quant"].with_context(inventory_mode=True)
        tent_quant.create(
            {
                "product_id": self.tent.id,
                "inventory_quantity": 1,
                "location_id": order.warehouse_id.rental_in_location_id.id,
            }
        ).action_apply_inventory()
        picking = order.picking_ids
        picking.action_assign()
        picking.move_ids.write({"quantity": 1, "picked": True})
        picking.button_validate()
        rental = self.env["sale.rental"].search(
            [("start_order_line_id", "=", order.order_line.id)]
        )
        self.assertEqual(rental.state, "out")
        self._update_times(order, "2026-05-04", "2026-05-09")
        self.assertEqual(
            rental.in_move_id.date.date(), fields.Date.to_date("2026-05-09")
        )
        with self.assertRaises(UserError):
            self._update_times(order, "2026-05-05", "2026-05-09")

    def test_update_times_message_is_html(self):
        """Bug: the note the wizard posts was a plain string with HTML tags,
        which the chatter shows escaped (the tags appear as text)."""
        order = self._rental_order()
        order.action_confirm()
        self._update_times(order, "2026-05-05", "2026-05-08")
        message = order.message_ids.filtered(
            lambda m: "Update Date of Sale Order Lines" in (m.subject or "")
        )
        self.assertEqual(len(message), 1)
        self.assertIn("<li>", message.body)
        self.assertNotIn("&lt;li&gt;", message.body)

    def test_sales_menus_unchanged(self):
        """Bug: rental_base rewrote Sales' own Quotations and Orders actions
        (their names, a default order type, and a list limited to some
        states), which changed the Sales app for orders that are not
        rentals."""
        quotations = self.env.ref("sale.action_quotations")
        orders = self.env.ref("sale.action_orders")
        self.assertNotIn("default_type_id", quotations.context)
        self.assertNotIn("default_type_id", orders.context)
        self.assertNotIn("is_rental_order", str(quotations.domain or ""))
        self.assertNotIn("is_rental_order", str(orders.domain or ""))

    def test_week_and_month_units(self):
        """19.0 units: a week is 7 days and a month 30 days."""
        week = self.env.ref("rental_base.product_uom_week")
        month = self.env.ref("rental_base.product_uom_month")
        self.assertAlmostEqual(week._compute_quantity(1, self.uom_day), 7)
        self.assertAlmostEqual(month._compute_quantity(1, self.uom_day), 30)
        time_uoms = self.env["sale.order.line"]._get_time_uom()
        self.assertEqual(time_uoms["week"], week)
        self.assertEqual(time_uoms["month"], month)

    def test_rental_order_in_other_company(self):
        """Bug: the rental order type belonged to the company that installed
        the module, with that company's warehouse, so a rental quotation of
        another company failed on company consistency."""
        company = self.env["res.company"].create({"name": "Alquileres del Este"})
        self.env.user.company_ids = [Command.link(company.id)]
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", company.id)], limit=1
        )
        warehouse.rental_allowed = True
        order = self._rental_order(
            company=company,
            company_id=company.id,
        ).with_context(allowed_company_ids=company.ids)
        self.assertEqual(order.type_id, self.rental_type)
        self.assertTrue(order.is_rental_order)
        self.assertEqual(order.warehouse_id, warehouse)
        order.action_confirm()
        out_move = order.order_line.move_ids
        self.assertEqual(out_move.location_id, warehouse.rental_in_location_id)

    def _monthly_rental_order(self, start, end, qty):
        month = self.env["sale.order.line"]._get_time_uom()["month"]
        tent_monthly = self.env["product.product"].create(
            {
                # sale_rental only accepts services in days (rental_pricelist
                # lifts that): the line is in months, of 30 days.
                "name": "Alquiler mensual de carpa de prueba",
                "type": "service",
                "uom_id": self.uom_day.id,
                "list_price": 20.0,
                "taxes_id": [Command.clear()],
                "must_have_dates": True,
                "rented_product_id": self.tent.id,
            }
        )
        return (
            self.env["sale.order"]
            .with_context(default_type_id=self.rental_type.id)
            .create(
                {
                    "partner_id": self.customer.id,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": tent_monthly.id,
                                "product_uom_id": month.id,
                                "rental": True,
                                "rental_type": "new_rental",
                                "rental_qty": 1,
                                "start_date": start,
                                "end_date": end,
                                "product_uom_qty": qty,
                            }
                        )
                    ],
                }
            )
        )

    def test_short_monthly_rental_is_charged_one_month(self):
        """Bug (maintainer review, round 2, point 4): a rental of 14 days in
        months counted 0 months, so its quantity and price were 0, and the
        check of the quantity ignored 0. At least one month is charged."""
        order = self._monthly_rental_order("2026-05-04", "2026-05-17", 1)
        self.assertEqual(order.order_line._get_number_of_time_unit(), 1)
        self.assertEqual(order.amount_untaxed, 600.0)
        # A single day too.
        order = self._monthly_rental_order("2026-05-04", "2026-05-04", 1)
        self.assertEqual(order.order_line._get_number_of_time_unit(), 1)
        # Longer rentals still count rounded months.
        order = self._monthly_rental_order("2026-05-01", "2026-07-30", 3)
        self.assertEqual(order.order_line._get_number_of_time_unit(), 3)


@tagged("post_install", "-at_install")
class TestOrderNumbers(BaseCommon):
    """The rental sequence has the code of ordinary orders ("sale.order"),
    because sale_order_type asks for it. Odoo takes the first sequence with the
    code, in no defined order, so an ordinary order could get a rental number."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rental_type = cls.env.ref("rental_base.rental_sale_type")
        cls.customer = cls.env["res.partner"].create({"name": "Cliente Ficticio"})
        # Rewriting the row of the ordinary sequence puts it after the rental
        # one on disk, so the database returns the rental one first.
        cls.sale_sequence = cls.env.ref("sale.seq_sale_order")
        cls.sale_sequence.name = "Pedido de venta de prueba"
        cls.env.flush_all()

    def _order(self, **context):
        return (
            self.env["sale.order"]
            .with_context(**context)
            .create({"partner_id": self.customer.id})
        )

    def test_ordinary_orders_never_get_a_rental_number(self):
        for _i in range(3):
            order = self._order()
            self.assertFalse(order.is_rental_order)
            self.assertTrue(order.name.startswith(self.sale_sequence.prefix))

    def test_rental_orders_keep_their_number(self):
        order = self._order(default_type_id=self.rental_type.id)
        self.assertTrue(order.is_rental_order)
        self.assertTrue(order.name.startswith("RO"))

    def test_ordinary_orders_when_no_rental_type_is_active(self):
        """An archived rental type still reserves its sequence."""
        if "active" in self.rental_type._fields:
            self.rental_type.active = False
        else:
            self.rental_type.is_rental_type = False
            self.rental_type.sequence_id = self.sale_sequence
        self.assertFalse(self._order().name.startswith("RO"))

    def test_rental_type_with_the_ordinary_sequence(self):
        """A business may number rentals with its ordinary orders."""
        self.rental_type.sequence_id = self.sale_sequence
        self.assertTrue(self._order().name.startswith(self.sale_sequence.prefix))
        rental = self._order(default_type_id=self.rental_type.id)
        self.assertTrue(rental.name.startswith(self.sale_sequence.prefix))

    def test_company_sequence(self):
        """A company's own sequence still comes first."""
        company_sequence = self.sale_sequence.copy(
            {"prefix": "CIA", "company_id": self.env.company.id}
        )
        self.assertTrue(self._order().name.startswith(company_sequence.prefix))
