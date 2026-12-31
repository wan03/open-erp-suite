from unittest.mock import patch

from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import Form
from odoo.tests.common import TransactionCase

from .common import order_lines_as_cards_view


class TestSaleRental(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.test_partner = cls.env["res.partner"].create({"name": "Foo"})
        cls.rental_in_loc = cls.env.ref("stock.warehouse0").rental_in_location_id
        cls.rental_out_loc = cls.env.ref("stock.warehouse0").rental_out_location_id

        base_product = cls.env["product.product"].create(
            {
                "name": "Test Sofa",
                "type": "consu",
                "is_storable": True,
            }
        )

        cls.test_rental_prod = cls.env["product.product"].create(
            {
                "name": "Rental of Test Sofa",
                "categ_id": cls.env.ref("product.product_category_goods").id,
                "sale_ok": True,
                "purchase_ok": False,
                "list_price": 60,
                "type": "service",
                "uom_id": cls.env.ref("uom.product_uom_day").id,
                "must_have_dates": True,
                "rented_product_id": base_product.id,
            }
        )

        cls.env["ir.config_parameter"].sudo().set_param(
            "sale_rental.send_return_reminder", "True"
        )

        cls.env["ir.config_parameter"].sudo().set_param(
            "sale_rental.reminder_days", "3"
        )

    def _create_rental_order(self, **line_vals):
        return self.env["sale.order"].create(
            {
                "partner_id": self.test_partner.id,
                "order_line": [
                    fields.Command.create(
                        {
                            "product_id": self.test_rental_prod.id,
                            "start_date": "2022-01-01",
                            "end_date": "2022-01-10",
                            "rental_qty": 1,
                            "rental": True,
                            "rental_type": "new_rental",
                            "product_uom_qty": 10,
                            "number_of_days": 10,
                            **line_vals,
                        }
                    )
                ],
            }
        )

    def test_default_rental_route(self):
        so = self._create_rental_order()
        so.action_confirm()
        self.assertEqual(
            so.picking_ids.move_ids.rule_id.route_id,
            so.warehouse_id.rental_route_id,
        )

    def test_route_from_order_line(self):
        warehouse = self.env.ref("stock.warehouse0")
        route = warehouse.rental_route_id.copy(
            {"name": "Custom Rental Route", "sale_selectable": True}
        )
        so = self._create_rental_order(route_ids=[fields.Command.set(route.ids)])
        so.action_confirm()
        self.assertEqual(so.picking_ids.move_ids.rule_id.route_id, route)

    def test_procurement_error_message(self):
        so = self._create_rental_order()
        with (
            patch.object(
                type(self.env["stock.rule"]),
                "run",
                side_effect=UserError("No rule found"),
            ),
            self.assertRaisesRegex(UserError, "No rule found"),
        ):
            so.action_confirm()

    def test_clear_rented_product_on_template(self):
        template = self.test_rental_prod.product_tmpl_id
        self.assertTrue(template.rented_product_tmpl_id)
        template.rented_product_tmpl_id = False
        self.assertFalse(self.test_rental_prod.rented_product_id)

    def test_main(self):
        # Rent a product
        so_form = Form(self.env["sale.order"])
        so_form.partner_id = self.test_partner
        line_vals = {
            "product_id": self.test_rental_prod.id,
            "start_date": "2022-01-01",
            "end_date": "2022-01-10",
            "rental_qty": 1,
            "rental": True,
            "rental_type": "new_rental",
            "product_uom_qty": 10,
            "number_of_days": 10,
        }
        so = so_form.save()
        so.write({"order_line": [(0, 0, line_vals)]})
        sol = so.order_line[0]
        self.assertEqual(sol.price_subtotal, 600)
        so.action_confirm()

        self.assertEqual(len(so.picking_ids), 1)
        rental_out_pick = so.picking_ids.filtered(
            lambda p: p.location_id == self.rental_in_loc
            and p.location_dest_id == self.rental_out_loc
        )
        self.assertTrue(rental_out_pick)

        rental_out_pick.move_ids.write({"quantity": 1, "picked": True})
        rental_out_pick.action_confirm()
        rental_out_pick.action_assign()
        rental_out_pick.button_validate()

        self.assertEqual(len(so.picking_ids), 2)

        rental_in_pick = so.picking_ids.filtered(
            lambda p: p.location_id == self.rental_out_loc
            and p.location_dest_id == self.rental_in_loc
        )
        self.assertTrue(rental_in_pick)
        rental = self.env["sale.rental"].search([("start_order_line_id", "=", sol.id)])
        self.assertTrue(rental)

        # Sell the same product/rental. "Rental to Sell" is in the line form,
        # not in the editable list: enter the line in the line form.
        so_form = Form(self.env["sale.order"], view=order_lines_as_cards_view(self.env))
        so_form.partner_id = self.test_partner
        with so_form.order_line.new() as line:
            line.product_id = self.test_rental_prod.rented_product_id
            line.product_uom_qty = 1
            line.sell_rental_id = rental
        so2 = so_form.save()
        line_vals = {
            "product_id": self.test_rental_prod.rented_product_id.id,
            "name": "Test",
            "display_type": False,
            "product_uom_qty": 1,
            "sell_rental_id": rental.id,
        }
        so2.write({"order_line": [(0, 0, line_vals)]})
        so2.action_confirm()
        self.assertEqual(rental_in_pick.state, "cancel")

    def test_reminder_sent_for_matching_rental(self):
        reminder_days = 3
        self.env["ir.config_parameter"].sudo().set_param(
            "sale_rental.reminder_days", str(reminder_days)
        )

        today = fields.Date.today()
        target_date = today + relativedelta(days=reminder_days)

        so = self.env["sale.order"].create({"partner_id": self.test_partner.id})
        self.env["sale.order.line"].create(
            {
                "order_id": so.id,
                "product_id": self.test_rental_prod.id,
                "start_date": today,
                "end_date": target_date,
                "rental_qty": 1,
                "rental": True,
                "rental_type": "new_rental",
                "product_uom_qty": reminder_days,
                "number_of_days": reminder_days,
            }
        )
        so.action_confirm()

        rented_product = self.test_rental_prod.rented_product_id
        self.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": rented_product.id,
                "inventory_quantity": 10,
                "location_id": self.rental_in_loc.id,
            }
        ).action_apply_inventory()

        rental_out_pick = so.picking_ids.filtered(
            lambda p: p.location_id == self.rental_in_loc
            and p.location_dest_id == self.rental_out_loc
        )
        rental_out_pick.action_assign()
        for move in rental_out_pick.move_ids:
            move.write({"quantity": move.product_uom_qty, "picked": True})
        rental_out_pick.button_validate()

        rental = self.env["sale.rental"].search(
            [("start_order_line_id", "in", so.order_line.ids)], limit=1
        )
        self.assertEqual(rental.state, "out")
        self.assertTrue(rental.end_date, "Rental should have an end_date")

        template = self.env.ref(
            "sale_rental.mail_template_rental_return_reminder", raise_if_not_found=False
        )
        self.assertTrue(template, "Mail template not found")

        mocked_today = rental.end_date - relativedelta(days=reminder_days)
        with patch.object(fields.Date, "today", return_value=mocked_today):
            with patch.object(type(template), "send_mail") as mock_send:
                self.env["sale.rental"].cron_send_return_reminders()
                mock_send.assert_called_once_with(rental.id, force_send=True)
