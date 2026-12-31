# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged

from .common import RentalLateFeeCommon, local


@tagged("post_install", "-at_install")
class TestLateFeeCharges(RentalLateFeeCommon):
    """When late-fee charges are created (R73, R75), their taxes and
    product (R65, R75), and their invoice (T12)."""

    def test_t16_loss_runs_until_declaration(self):
        """T16 (R20, R73, R75): 1 GEN back on time at 03-03 17:00, 1 GEN
        declared lost at 03-05 10:00: a loss charge of 60,000.00 and a
        late-fee charge of 1 item, 40 h, 2 periods, 1,600.00, linked to the
        declaration."""
        order, rental = self._rental_ra()
        self.assertFalse(self._return(order, "2027-03-03 17:00", good=1))
        late = self._return(order, "2027-03-05 10:00", good=0, lost=1)
        loss = rental.loss_ids
        self.assertEqual(rental.return_status, "closed_loss")
        self.assertEqual(
            rental.charge_ids.filtered(lambda c: c.kind == "loss").amount, 60000.0
        )
        self.assertEqual(late.loss_id, loss)
        self.assertFalse(late.picking_id)
        self.assertEqual(late.quantity, 1)
        self.assertEqual(late.late_returned_at, local("2027-03-05 10:00"))
        self.assertEqual(late.late_seconds, 40 * 3600)
        self.assertEqual(late.late_periods, 2)
        self.assertEqual(late.amount, 1600.0)

    def test_t16_sold_while_late(self):
        """T16 variant sale (R73, R75): the late GEN is sold by an order
        confirmed at 03-05 10:00: the same 1,600.00 late-fee charge, until
        the confirmation, and no loss charge."""
        order, rental = self._rental_ra()
        self._return(order, "2027-03-03 17:00", good=1)
        # sale_rental sells the whole rented quantity only: a rental of 1 GEN
        order_c = self._rental_order(rental_qty=1)
        self._deliver(order_c, "2027-03-01 09:00")
        rental_c = self._rental(order_c)
        with freeze_time(local("2027-03-05 10:00")):
            sale = self.env["sale.order"].create(
                {
                    "partner_id": self.customer.id,
                    "company_id": self.company.id,
                    "warehouse_id": self.warehouse.id,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": self.gen.id,
                                "product_uom_qty": 1,
                                "price_unit": 55000.0,
                                "sell_rental_id": rental_c.id,
                            }
                        )
                    ],
                }
            )
            sale.action_confirm()
        self.assertEqual(rental_c.qty_pending, 0)
        charge = rental_c.charge_ids
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.kind, "late")
        self.assertEqual(charge.late_sale_line_id, sale.order_line)
        self.assertEqual(charge.late_returned_at, local("2027-03-05 10:00"))
        self.assertEqual(charge.quantity, 1)
        self.assertEqual(charge.amount, 1600.0)
        self.assertEqual(charge.order_id, order_c)

    def test_r73_sold_on_time_creates_nothing(self):
        """R73, R2: an item sold before its due moment, and an ordinary
        sale, create no charge."""
        order_c = self._rental_order(rental_qty=1)
        self._deliver(order_c, "2027-03-01 09:00")
        rental_c = self._rental(order_c)
        with freeze_time(local("2027-03-02 10:00")):
            sale = self.env["sale.order"].create(
                {
                    "partner_id": self.customer.id,
                    "company_id": self.company.id,
                    "warehouse_id": self.warehouse.id,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": self.gen.id,
                                "product_uom_qty": 1,
                                "sell_rental_id": rental_c.id,
                            }
                        ),
                    ],
                }
            )
            sale.action_confirm()
            plain = self.env["sale.order"].create(
                {
                    "partner_id": self.customer.id,
                    "company_id": self.company.id,
                    "order_line": [Command.create({"product_id": self.cable.id})],
                }
            )
            plain.action_confirm()
        self.assertFalse(rental_c.charge_ids)
        self.assertFalse(plain.rental_charge_ids)
        self.assertFalse(plain.rental_late_fee_warning)

    def test_r75_needs_legal_setting(self):
        """R75, R30: without the legal setting L2, a late return is refused
        with R30's message naming "Late-return charges"; a return on time is
        not."""
        self.company.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_late": False}
        )
        order, rental = self._rental_ra()
        with self.assertRaises(UserError) as error:
            self._return(order, "2027-03-04 10:00")
        self.assertIn("Late-return charges", str(error.exception))
        self.assertIn(self.company.name, str(error.exception))
        self.assertEqual(rental.qty_pending, 2)
        self.assertFalse(self._return(order, "2027-03-03 17:00"))

    def test_r75_r12_taxes(self):
        """R75, T12 variant: under L2 additional_rent the charge carries the
        taxes of the rental service (S-GEN with 18 %): its invoice totals
        1,888.00; under L2 compensation with L5 "none", no tax."""
        tax = self.env["account.tax"].create(
            {
                "name": "ITBIS ficticio 18 %",
                "amount": 18.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "company_id": self.company.id,
            }
        )
        self.s_gen.taxes_id = [Command.set(tax.ids)]
        mgr = self.env(user=self.user_mgr)
        order, _rental = self._rental_ra()
        first = self._return(order, "2027-03-04 10:00")
        self.assertEqual(first.tax_treatment, "additional_rent")
        self.assertEqual(first.tax_ids, tax)
        first.with_env(mgr).action_confirm()
        first.with_env(mgr).action_invoice()
        self.assertEqual(first.invoice_id.amount_untaxed, 1600.0)
        self.assertEqual(first.invoice_id.amount_total, 1888.0)
        self.company.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_late": "compensation"}
        )
        order, _rental = self._rental_ra()
        second = self._return(order, "2027-03-04 10:00")
        self.assertEqual(second.tax_treatment, "compensation")
        self.assertFalse(second.tax_ids)
        second.with_env(mgr).action_confirm()
        second.with_env(mgr).action_invoice()
        self.assertEqual(second.invoice_id.amount_total, 1600.0)

    def test_t12_invoice(self):
        """T12 (R25, R3, R74): test 4's charge confirmed and invoiced: one
        draft invoice for P1, origin the order, one line labelled with the
        charge's description, price 1,600.00, no tax, account 41090000, no
        sale_line_ids. The order's figures do not move. Posted, the charge
        is "Invoiced"."""
        order, rental = self._rental_ra()
        before = (order.amount_total, order.invoice_status, order.invoice_ids)
        charge = self._return(order, "2027-03-04 10:00")
        mgr = self.env(user=self.user_mgr)
        charge.with_env(mgr).action_confirm()
        charge.with_env(mgr).action_invoice()
        invoice = charge.invoice_id
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.partner_id, order.partner_invoice_id)
        self.assertEqual(invoice.invoice_origin, order.name)
        line = invoice.invoice_line_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line.name, charge.description)
        self.assertTrue(line.name.startswith("Late return charge"))
        self.assertEqual(line.price_unit, 1600.0)
        self.assertFalse(line.tax_ids)
        self.assertEqual(line.account_id, self.income_account)
        self.assertFalse(line.sale_line_ids)
        order.invalidate_recordset()
        self.assertEqual(
            (order.amount_total, order.invoice_status, order.invoice_ids), before
        )
        self.assertEqual(order.amount_total, 9000.0)
        invoice.action_post()
        self.assertEqual(charge.state, "invoiced")

    def test_r65_policy_charge_product(self):
        """R65: a policy's own charge product is the product of its charges;
        the taxes still follow L2."""
        product = self.env["product.product"].create(
            {
                "name": "Recargo por retraso de generadores",
                "type": "service",
                "company_id": self.company.id,
                "taxes_id": [Command.clear()],
            }
        )
        self.lp_day.product_id = product
        order, _rental = self._rental_ra()
        charge = self._return(order, "2027-03-04 10:00")
        self.assertEqual(charge.product_id, product)
        self.assertEqual(charge.tax_treatment, "additional_rent")

    def test_r23_auto_confirm(self):
        """R23, R75: with "confirm late-return charges automatically", the
        late-fee charge is created confirmed."""
        self.company.rental_late_fee_auto_confirm = True
        order, _rental = self._rental_ra()
        charge = self._return(order, "2027-03-04 10:00")
        self.assertEqual(charge.state, "confirmed")

    def test_r75_damaged_items_are_late_too(self):
        """R75, R14: items returned damaged belong to the return event: one
        late-fee charge for good and damaged items, next to the damage
        charge."""
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-04 10:00")
        line = wizard.line_ids
        line.write(
            {
                "qty_good": 1,
                "qty_damaged": 1,
                "damage_amount": 3500.0,
                "damage_reason": "Panel de control roto",
            }
        )
        self.assertEqual(line.late_fee_estimate, 1600.0)
        self._confirm_wizard(wizard, "2027-03-04 10:00")
        late = self._late_charges(rental)
        self.assertEqual(late.quantity, 2)
        self.assertEqual(late.amount, 1600.0)
        self.assertEqual(
            rental.charge_ids.filtered(lambda c: c.kind == "damage").amount, 3500.0
        )

    def test_r8_order_in_another_currency(self):
        """R8, R72: policy amounts are in the company's currency and the
        charge in the order's: RA priced in a currency worth half the
        company's (3,000.00 a day, 18,000.00) is 1 period late: 800.00 per
        item, cap 50 % × 9,000.00 / 2 = 2,250.00 in the company's currency,
        charge 1,600.00 × 2 = 3,200.00 in the order's currency."""
        company_currency = self.company.currency_id
        other = (self.env.ref("base.EUR") | self.env.ref("base.CHF")).filtered(
            lambda c: c != company_currency
        )[:1]
        other.active = True
        Rate = self.env["res.currency.rate"]
        Rate.create(
            {
                "name": "2027-01-01",
                "currency_id": company_currency.id,
                "company_id": self.company.id,
                "rate": 1.0,
            }
        )
        Rate.create(
            {
                "name": "2027-01-01",
                "currency_id": other.id,
                "company_id": self.company.id,
                "rate": 2.0,
            }
        )
        pricelist = self.env["product.pricelist"].create(
            {
                "name": "Tarifa en otra moneda",
                "currency_id": other.id,
                "company_id": self.company.id,
            }
        )
        with freeze_time(local("2027-02-25 10:00")):
            order = self.env["sale.order"].create(
                {
                    "partner_id": self.customer.id,
                    "company_id": self.company.id,
                    "warehouse_id": self.warehouse.id,
                    "pricelist_id": pricelist.id,
                    "type_id": self.env.ref("rental_base.rental_sale_type").id,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": self.s_gen.id,
                                "rental": True,
                                "rental_type": "new_rental",
                                "rental_qty": 2,
                                "start_date": "2027-03-01",
                                "end_date": "2027-03-03",
                                "product_uom_qty": 6,
                                "price_unit": 3000.0,
                            }
                        )
                    ],
                }
            )
            order.action_confirm()
        self.assertEqual(order.currency_id, other)
        self.assertEqual(order.amount_untaxed, 18000.0)
        self._deliver(order, "2027-03-01 09:00")
        charge = self._return(order, "2027-03-04 10:00")
        self.assertEqual(charge.currency_id, other)
        self.assertEqual(charge.late_rate, 800.0)
        self.assertEqual(charge.late_cap_per_item, 2250.0)
        self.assertEqual(charge.amount, 3200.0)
