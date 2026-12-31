# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, freeze_time, tagged

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestCharges(RentalReturnCommon):
    def setUp(self):
        super().setUp()
        self.order, self.rental = self._rental_ra()

    def _charge(self, amount=1600.0, kind="late", user=None):
        """A charge "To review" as the late-fee module would create it."""
        Charge = self.env["rental.charge"]
        if user:
            Charge = Charge.with_user(user)
        return Charge._rental_create_charge(
            self.rental.with_env(Charge.env),
            kind,
            2,
            amount,
            "Cargo por devolución tardía — Generador eléctrico 5 kW",
        )

    def test_r22_zero_amount_creates_nothing(self):
        """R22: a computed amount of 0 creates no charge."""
        self.assertFalse(self._charge(amount=0.0))

    def test_r22_always_to_review(self):
        """R22: a salesperson creates charges "To review" only, even when
        asking for another state; an "Other" charge by hand gets the other
        product."""
        charge = (
            self.env["rental.charge"]
            .with_user(self.user_sal)
            .create(
                {
                    "rental_id": self.rental.id,
                    "description": "Limpieza especial",
                    "amount": 250.0,
                    "state": "confirmed",
                }
            )
        )
        self.assertEqual(charge.state, "draft")
        self.assertEqual(charge.kind, "other")
        self.assertEqual(charge.order_id, self.order)
        self.assertEqual(charge.amount_computed, 250.0)
        self.assertEqual(charge.product_id, self.company.rental_charge_product_other_id)

    def test_r23_review(self):
        """R23: a manager edits a charge to review and confirms it; then it
        cannot be edited. A salesperson cannot confirm. Only managers delete,
        and only charges to review."""
        charge = self._charge(user=self.user_sal)
        with self.assertRaises(AccessError):
            charge.with_user(self.user_sal).action_confirm()
        with self.assertRaises(AccessError):
            charge.with_user(self.user_sal).write({"amount": 10.0})
        with self.assertRaises(AccessError):
            charge.with_user(self.user_sal).unlink()
        charge.with_user(self.user_mgr).write({"amount": 1500.0})
        self.assertEqual(charge.amount, 1500.0)
        self.assertEqual(charge.amount_computed, 1600.0)
        charge.with_user(self.user_mgr).action_confirm()
        self.assertEqual(charge.state, "confirmed")
        with self.assertRaises(UserError):
            charge.with_user(self.user_mgr).write({"amount": 10.0})
        with self.assertRaises(UserError):
            charge.with_user(self.user_mgr).unlink()
        draft = self._charge(amount=50.0)
        draft.with_user(self.user_mgr).unlink()
        self.assertFalse(draft.exists())

    def test_r23_auto_confirm_late_fees(self):
        """R23: with the company setting on, late-return charges are
        confirmed at once; damage charges still wait."""
        self.company.rental_late_fee_auto_confirm = True
        self.assertEqual(self._charge().state, "confirmed")
        self.assertEqual(self._charge(kind="damage").state, "draft")

    def test_t11_waiver(self):
        """T11 (R24, R5): U-SAL cannot waive; U-MGR reduces 1,600.00 to
        800.00 ("Gesto comercial", "Primer retraso del cliente"): original
        kept, chatter line; a full waiver then makes it "Waived" with 0.00; a
        9-character reason is refused."""
        charge = self._charge()
        with self.assertRaises(AccessError):
            charge.with_user(self.user_sal).action_waive()
        with self.assertRaises(AccessError):
            charge.with_user(self.user_sal)._rental_waive(
                "full", "goodwill", "Primer retraso del cliente"
            )
        action = charge.with_user(self.user_mgr).action_waive()
        wizard = Form(
            self.env["rental.charge.waive.wizard"]
            .with_user(self.user_mgr)
            .with_context(**action["context"])
        )
        wizard.mode = "reduce"
        wizard.new_amount = 800.0
        wizard.category = "goodwill"
        wizard.reason = "Primer retraso del cliente"
        wizard.save().action_apply()
        self.assertEqual(charge.amount, 800.0)
        self.assertEqual(charge.amount_original, 1600.0)
        self.assertEqual(charge.state, "draft")
        self.assertEqual(charge.waive_category, "goodwill")
        self.assertEqual(charge.waived_by_id, self.user_mgr)
        self.assertTrue(charge.waived_at)
        message = self.order.message_ids[0]
        self.assertIn("waived by Gestor Ficticio", message.body)
        self.assertIn("Primer retraso del cliente", message.body)
        self.assertIn(self.order.name, message.body)
        with self.assertRaisesRegex(UserError, "10 characters"):
            charge.with_user(self.user_mgr)._rental_waive("full", "other", "Muy corto")
        with self.assertRaises(UserError):
            charge.with_user(self.user_mgr)._rental_waive(
                "reduce", "other", "Reducción mayor que el cargo", new_amount=900.0
            )
        charge.with_user(self.user_mgr)._rental_waive(
            "full", "other", "Cliente con contrato marco"
        )
        self.assertEqual(charge.state, "waived")
        self.assertEqual(charge.amount, 0.0)
        self.assertEqual(charge.amount_original, 1600.0)

    def test_t12_invoice_and_order_figures(self):
        """T12 (R25, R3): U-MGR confirms and invoices the charge: a draft
        invoice for P1, origin the order, one line with the late-fee product,
        quantity 1, price 1,600.00, no tax, account 41090000, no
        sale_line_ids. The order's figures are unchanged. Posted, the charge
        is "Invoiced"."""
        order = self.order
        before = {
            "amount_total": order.amount_total,
            "amount_untaxed": order.amount_untaxed,
            "amount_tax": order.amount_tax,
            "invoice_status": order.invoice_status,
            "amount_to_invoice": order.amount_to_invoice,
            "invoice_ids": order.invoice_ids,
            "order_line": order.order_line,
        }
        self.assertEqual(before["amount_total"], 9000.0)
        charge = self._charge()
        charge.with_user(self.user_mgr).action_confirm()
        with freeze_time(local("2027-03-04 11:00")):
            action = charge.with_user(self.user_mgr).action_invoice()
        invoice = self.env["account.move"].browse(action["res_id"])
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.move_type, "out_invoice")
        self.assertEqual(invoice.partner_id, order.partner_invoice_id)
        self.assertEqual(invoice.invoice_origin, order.name)
        self.assertEqual(invoice.ref, f"Rental charges {order.name}")
        self.assertEqual(invoice.currency_id, order.currency_id)
        self.assertEqual(invoice.journal_id.type, "sale")
        self.assertEqual(invoice.rental_charge_order_id, order)
        line = invoice.invoice_line_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line, charge.invoice_line_id)
        self.assertEqual(line.product_id, self.company.rental_charge_product_late_id)
        self.assertEqual(line.quantity, 1)
        self.assertEqual(line.price_unit, 1600.0)
        self.assertFalse(line.tax_ids)
        self.assertEqual(line.account_id, self.income_account)
        self.assertFalse(line.sale_line_ids)
        self.assertEqual(line.name, charge.description)
        self.assertEqual(invoice.rental_charge_ids, charge)
        order.invalidate_recordset()
        for fname, value in before.items():
            self.assertEqual(order[fname], value, fname)
        self.assertEqual(charge.state, "confirmed")
        # Not invoiced twice.
        with self.assertRaises(UserError):
            charge.with_user(self.user_mgr).action_invoice()
        invoice.action_post()
        self.assertEqual(charge.state, "invoiced")
        order.invalidate_recordset()
        for fname, value in before.items():
            self.assertEqual(order[fname], value, fname)
        # An invoiced charge cannot be waived (R24).
        with self.assertRaises(UserError):
            charge.with_user(self.user_mgr).action_waive()
        # R27: a credit note shows the charge it reverses.
        reversal = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"journal_id": invoice.journal_id.id, "reason": "Prueba"})
        )
        credit = self.env["account.move"].browse(reversal.refund_moves()["res_id"])
        self.assertEqual(credit.reversed_entry_id, invoice)
        self.assertEqual(credit.rental_charge_ids, charge)
        self.assertEqual(charge.state, "invoiced")

    def test_t12_tax_variants(self):
        """T12 variants (R32, R75 through the snapshot): S-GEN with an 18 %
        tax under L2 additional_rent gives a line with that tax (1,888.00);
        under L2 compensation with L5 "none", no tax (1,600.00)."""
        tax = self.env["account.tax"].create(
            {
                "name": "ITBIS ficticio 18%",
                "amount": 18.0,
                "type_tax_use": "sale",
                "company_id": self.company.id,
            }
        )
        self.s_gen.taxes_id = [Command.set(tax.ids)]
        first = self._charge()
        self.assertEqual(first.tax_ids, tax)
        self._choose_legal_settings(self.company, late="compensation")
        second = self._charge()
        self.assertFalse(second.tax_ids)
        self.assertEqual(second.tax_treatment, "compensation")
        # R32: the first charge keeps the treatment it was created under.
        self.assertEqual(first.tax_treatment, "additional_rent")
        (first | second).with_user(self.user_mgr).action_confirm()
        (first | second).with_user(self.user_mgr).action_invoice()
        invoice = first.invoice_id
        self.assertEqual(invoice, second.invoice_id)
        self.assertEqual(invoice.amount_total, 1888.0 + 1600.0)
        self.assertEqual(first.invoice_line_id.tax_ids, tax)
        self.assertFalse(second.invoice_line_id.tax_ids)

    def test_r25_cancel_or_delete_invoice(self):
        """R25: the charge goes back to "Confirmed" when its invoice is
        cancelled or deleted, and can be invoiced again."""
        charge = self._charge()
        charge.with_user(self.user_mgr).action_confirm()
        charge.with_user(self.user_mgr).action_invoice()
        invoice = charge.invoice_id
        invoice.action_post()
        self.assertEqual(charge.state, "invoiced")
        invoice.button_draft()
        self.assertEqual(charge.state, "confirmed")
        invoice.button_cancel()
        self.assertEqual(charge.state, "confirmed")
        self.assertFalse(charge.invoice_line_id)
        charge.with_user(self.user_mgr).action_invoice()
        second = charge.invoice_id
        self.assertNotEqual(second, invoice)
        second.unlink()
        self.assertEqual(charge.state, "confirmed")
        self.assertFalse(charge.invoice_line_id)

    def test_r25_one_invoice_per_order(self):
        """R25: charges of two orders give two invoices."""
        other_order, other_rental = self._rental_ra()
        charges = self._charge() | self.env["rental.charge"]._rental_create_charge(
            other_rental, "late", 1, 800.0, "Otro retraso"
        )
        charges.with_user(self.user_mgr).action_confirm()
        action = charges.with_user(self.user_mgr).action_invoice()
        invoices = self.env["account.move"].search(action["domain"])
        self.assertEqual(len(invoices), 2)
        self.assertEqual(
            set(invoices.mapped("invoice_origin")), {self.order.name, other_order.name}
        )

    def test_r5_invoicing_needs_invoice_rights(self):
        """R5: a manager without invoice rights cannot make charge
        invoices."""
        manager = self._create_user(
            "u_mgr_noacc",
            "Gestor sin facturas",
            "rental_return.group_rental_charge_manager",
        )
        charge = self._charge()
        charge.with_user(manager).action_confirm()
        with self.assertRaises(AccessError):
            charge.with_user(manager).action_invoice()

    def test_r25_order_button(self):
        """R25: the order's "Charges" button shows the count and total."""
        self._charge()
        self._charge(amount=400.0, kind="damage")
        self.order.invalidate_recordset()
        self.assertEqual(self.order.rental_charge_count, 2)
        self.assertEqual(self.order.rental_charge_total, 2000.0)
        action = self.order.action_view_rental_charges()
        self.assertEqual(action["res_model"], "rental.charge")
