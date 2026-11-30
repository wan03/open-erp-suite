# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from ..hooks import post_init_hook
from .common import ReceiptMatchCommon


@tagged("post_install", "-at_install")
class TestReceiptCheck(ReceiptMatchCommon):
    def test_01_bill_before_receipt(self):
        """Test 1 (R2, R5, R8, R9, R11, R13, R21, R22, R23): a bill posted before
        the goods arrive is held, and matched once everything is received."""
        po = self._create_po([(self.p2, 100, 85.0)])
        bill = self._create_bill(po, user=self.luis)
        self._end_transaction()
        line = self._checked_line(bill)
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(line.receipt_received_qty, 0.0)
        self.assertEqual(line.receipt_credited_qty, 0.0)
        self.assertEqual(line.receipt_billed_to_date_qty, 100.0)
        self.assertEqual(line.receipt_excess_qty, 100.0)
        self.assertEqual(line.receipt_uom_id, self.uom_unit)
        activities = self._open_activities(bill)
        self.assertEqual(len(activities), 1)
        self.assertEqual(activities.user_id, self.ana)
        self.assertEqual(activities.date_deadline, fields.Date.context_today(bill))
        notes = self._notes(bill)
        self.assertEqual(len(notes), 1)
        body = str(notes.body)
        for expected in (
            "Tubo PVC 1/2 pulgada",
            po.name,
            "received 0.00 Units",
            "allowed 0.00 Units",
            "billed to date 100.00 Units",
            "excess 100.00 Units",
        ):
            self.assertIn(expected, body)

        # Pedro receives 60: still held, no new note, still one activity.
        self._receive(po, 60, user=self.pedro)
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill).receipt_excess_qty, 40.0)
        self.assertEqual(len(self._open_activities(bill)), 1)
        self.assertEqual(len(self._notes(bill)), 1)

        # The backorder of 40 arrives: matched, activity done, a note says so.
        self._receive(po, 40, user=self.pedro)
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "matched")
        self.assertEqual(self._checked_line(bill).receipt_excess_qty, 0.0)
        self.assertFalse(self._open_activities(bill))
        notes = self._notes(bill)
        self.assertEqual(len(notes), 2)
        self.assertIn("no longer on payment hold", str(notes[0].body))
        self.assertIn("Matched", str(notes[0].body))

    def test_02_edited_quantity_and_preview(self):
        """Test 2 (R2, R9, R11, R12, R14, R34): draft preview, then a bill whose
        quantity was raised above the receipt is held, and posting succeeds."""
        po = self._create_po([(self.p1, 200, 410.0)])
        self._receive(po, 150)
        bill = self._create_bill(po, post=False)
        self._end_transaction()
        line = self._checked_line(bill)
        self.assertEqual(line.quantity, 150.0)
        self.assertEqual(line.receipt_ordered_qty, 200.0)
        self.assertEqual(line.receipt_received_qty, 150.0)
        self.assertEqual(line.receipt_billed_to_date_qty, 150.0)
        self.assertEqual(line.receipt_excess_qty, 0.0)
        self.assertEqual(bill.receipt_check_line_ids, line)
        self.assertEqual(bill.receipt_check_state, "none")

        bill.action_post()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "matched")
        self.assertFalse(self._notes(bill), "no note for a bill posted as matched")

        bill.button_draft()
        bill.write({"invoice_line_ids": [Command.update(line.id, {"quantity": 160})]})
        self._end_transaction()
        self.assertEqual(line.receipt_billed_to_date_qty, 160.0)
        self.assertEqual(line.receipt_excess_qty, 10.0)
        self.assertEqual(bill.receipt_check_state, "none")

        bill.action_post()
        self._end_transaction()
        self.assertEqual(bill.state, "posted")
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(line.receipt_excess_qty, 10.0)
        self.assertEqual(bill.amount_untaxed, 65600.0)

    def test_04_allocation_between_bills(self):
        """Test 4 (R8, R9, R10, R11, R13): older bills use up the receipt first;
        an earlier-dated bill pushes later ones on hold; cancelling it frees them."""
        po = self._create_po([(self.p1, 50, 410.0)])
        self._receive(po, 50)
        bill_a = self._create_bill(po, qty=50, invoice_date="2026-11-10")
        self._end_transaction()
        self.assertEqual(bill_a.receipt_check_state, "matched")

        bill_b = self._create_bill(po, qty=20, invoice_date="2026-11-12")
        self._end_transaction()
        self.assertEqual(bill_b.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill_b).receipt_excess_qty, 20.0)
        self.assertEqual(bill_a.receipt_check_state, "matched")

        bill_c = self._create_bill(po, qty=10, invoice_date="2026-11-05")
        self._end_transaction()
        self.assertEqual(bill_c.receipt_check_state, "matched")
        self.assertEqual(self._checked_line(bill_c).receipt_billed_to_date_qty, 10.0)
        self.assertEqual(bill_a.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill_a).receipt_billed_to_date_qty, 60.0)
        self.assertEqual(self._checked_line(bill_a).receipt_excess_qty, 10.0)
        self.assertEqual(bill_b.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill_b).receipt_billed_to_date_qty, 80.0)
        self.assertEqual(self._checked_line(bill_b).receipt_excess_qty, 20.0)
        self.assertEqual(len(self._notes(bill_a)), 1)
        self.assertEqual(len(self._open_activities(bill_a)), 1)

        bill_c.button_draft()
        bill_c.button_cancel()
        self._end_transaction()
        self.assertEqual(bill_c.receipt_check_state, "none")
        self.assertEqual(bill_a.receipt_check_state, "matched")
        self.assertFalse(self._open_activities(bill_a))
        self.assertEqual(bill_b.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill_b).receipt_excess_qty, 20.0)

    def test_05_two_lines_and_negative_line(self):
        """Test 5 (R2, R6, R10): several lines of one bill on one PO line, and a
        negative line that counts as credited."""
        po = self._create_po([(self.p1, 30, 410.0)])
        self._receive(po, 30)
        bill = self._create_bill(po, post=False)
        first = bill.invoice_line_ids.filtered("purchase_line_id")
        bill.write(
            {
                "invoice_line_ids": [
                    Command.update(first.id, {"quantity": 20, "sequence": 10}),
                    Command.create(
                        {
                            "product_id": self.p1.id,
                            "quantity": 15,
                            "price_unit": 410.0,
                            "sequence": 20,
                            "purchase_line_id": po.order_line.id,
                        }
                    ),
                    Command.create(
                        {
                            "product_id": self.p1.id,
                            "quantity": -5,
                            "price_unit": 410.0,
                            "sequence": 30,
                            "purchase_line_id": po.order_line.id,
                        }
                    ),
                ]
            }
        )
        bill.action_post()
        self._end_transaction()
        line1, line2, line3 = bill.invoice_line_ids.filtered("purchase_line_id").sorted(
            "sequence"
        )
        self.assertEqual(line1.receipt_excess_qty, 0.0)
        self.assertEqual(line2.receipt_billed_to_date_qty, 35.0)
        self.assertEqual(line2.receipt_allowed_qty, 35.0)
        self.assertEqual(line2.receipt_excess_qty, 0.0)
        self.assertEqual(line3.receipt_excess_qty, 0.0)
        self.assertEqual(bill.receipt_check_state, "matched")

        bill.button_draft()
        bill.write({"invoice_line_ids": [Command.update(line3.id, {"quantity": -4})]})
        bill.action_post()
        self._end_transaction()
        self.assertEqual(line2.receipt_excess_qty, 1.0)
        self.assertEqual(bill.receipt_check_state, "hold")

    def _bill_and_return(self, return_user=None):
        po = self._create_po([(self.p1, 100, 410.0)])
        self._receive(po, 100)
        bill = self._create_bill(po)
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "matched")
        self._return(po, 30, user=return_user)
        self._end_transaction()
        return po, bill

    def test_06_return_and_credit(self):
        """Test 6 (R5, R6, R13): a return holds the bill, a credit matches it
        again, and resetting the credit holds it again."""
        _po, bill = self._bill_and_return()
        line = self._checked_line(bill)
        self.assertEqual(line.receipt_received_qty, 70.0)
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(line.receipt_excess_qty, 30.0)

        reversal = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=bill.ids)
            .create({"journal_id": bill.journal_id.id, "date": bill.date})
        )
        credit = self.env["account.move"].browse(
            reversal.refund_moves()["res_id"]
        )
        credit_line = credit.invoice_line_ids.filtered("purchase_line_id")
        self.assertEqual(credit_line.purchase_line_id, line.purchase_line_id)
        credit.write(
            {"invoice_line_ids": [Command.update(credit_line.id, {"quantity": 30})]}
        )
        credit.action_post()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "matched")
        self.assertEqual(line.receipt_credited_qty, 30.0)
        self.assertEqual(line.receipt_allowed_qty, 100.0)
        self.assertEqual(credit.receipt_check_state, "none")

        credit.button_draft()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(line.receipt_excess_qty, 30.0)

    def test_07_unit_conversion(self):
        """Test 7 (R6, R9): a bill line in Units on a PO line in packs of 6."""
        pack = self.env.ref("uom.product_uom_pack_6")
        pack.active = True
        po = self._create_po([(self.p2, 10, 480.0, pack)])
        self.assertEqual(po.order_line.product_uom_id, pack)
        self._receive(po, 10)
        bill = self._create_bill(po, post=False)
        line = bill.invoice_line_ids.filtered("purchase_line_id")
        bill.write(
            {
                "invoice_line_ids": [
                    Command.update(
                        line.id,
                        {"product_uom_id": self.uom_unit.id, "quantity": 63},
                    )
                ]
            }
        )
        bill.action_post()
        self._end_transaction()
        self.assertEqual(line.receipt_billed_to_date_qty, 10.5)
        self.assertEqual(line.receipt_received_qty, 10.0)
        self.assertEqual(line.receipt_excess_qty, 0.5)
        self.assertEqual(line.receipt_uom_id, pack)
        self.assertEqual(bill.receipt_check_state, "hold")

        self._set_quantity(bill, 60, line=line)
        self._end_transaction()
        self.assertEqual(line.receipt_excess_qty, 0.0)
        self.assertEqual(bill.receipt_check_state, "matched")

    def test_08_forced_received(self):
        """Test 8 (R5): an order declared fully received counts as received."""
        po = self._create_po([(self.p1, 100, 410.0)])
        self._receive(po, 95)
        bill = self._create_bill(po, qty=100)
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill).receipt_excess_qty, 5.0)

        po_manager = po.with_user(self.purchase_manager)
        po_manager.button_lock()
        po_manager.force_received = True
        self._end_transaction()
        self.assertEqual(self._checked_line(bill).receipt_received_qty, 100.0)
        self.assertEqual(bill.receipt_check_state, "matched")

        po_manager.force_received = False
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill).receipt_excess_qty, 5.0)

    def test_09_tolerance(self):
        """Test 9 (R7, R38, R39): tolerance on the received quantity."""
        self.company.receipt_match_tolerance = 2.0
        po10 = self._create_po([(self.p1, 100, 410.0)])
        self._receive(po10, 100)
        bill10 = self._create_bill(po10, qty=102)
        po11 = self._create_po([(self.p1, 100, 410.0)])
        self._receive(po11, 100)
        bill11 = self._create_bill(po11, qty=103)
        self._end_transaction()
        self.assertEqual(bill10.receipt_check_state, "matched")
        self.assertEqual(self._checked_line(bill10).receipt_allowed_qty, 102.0)
        self.assertEqual(bill11.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill11).receipt_excess_qty, 1.0)
        self.assertEqual(len(self._open_activities(bill11)), 1)

        settings = self.env["res.config.settings"].create({})
        settings.receipt_match_tolerance = 3.0
        settings.execute()
        self._end_transaction()
        self.assertEqual(self.company.receipt_match_tolerance, 3.0)
        self.assertEqual(bill11.receipt_check_state, "matched")
        self.assertEqual(bill10.receipt_check_state, "matched")
        self.assertFalse(self._open_activities(bill11))

        for wrong in (100.01, -1.0):
            with self.assertRaises(ValidationError):
                self.company.receipt_match_tolerance = wrong
                self.company.flush_recordset()

        po12 = self._create_po([(self.p2, 10, 85.0)])
        bill12 = self._create_bill(po12, qty=10)
        self._end_transaction()
        self.assertEqual(bill12.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill12).receipt_excess_qty, 10.0)

    def test_09b_setting_skips_paid_bills(self):
        """R39: a new tolerance rechecks open bills only; a paid bill keeps its
        state until its next trigger."""
        po_open = self._create_po([(self.p1, 100, 410.0)])
        self._receive(po_open, 100)
        bill_open = self._create_bill(po_open, qty=103)
        po_paid = self._create_po([(self.p1, 100, 410.0)])
        self._receive(po_paid, 100)
        bill_paid = self._create_bill(po_paid, qty=100)
        self._end_transaction()
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=bill_paid.ids
        ).create({})._create_payments()
        self._end_transaction()
        self.assertIn(bill_paid.payment_state, ("paid", "in_payment"))
        self._return(po_paid, 2)
        self._end_transaction()
        self.assertEqual(bill_open.receipt_check_state, "hold")
        self.assertEqual(bill_paid.receipt_check_state, "hold")

        # 3 % of 98 received is 2.94: enough for both bills, but only the
        # open one is rechecked.
        self.company.receipt_match_tolerance = 3.0
        self._end_transaction()
        self.assertEqual(bill_open.receipt_check_state, "matched")
        self.assertEqual(bill_paid.receipt_check_state, "hold")

        # Its next trigger (here R37) brings it up to date.
        bill_paid.with_user(self.marta).action_receipt_recheck()
        self._end_transaction()
        self.assertEqual(bill_paid.receipt_check_state, "matched")

    def test_10_services(self):
        """Test 10 (R2, R3, R38, R39): service lines are checked only when the
        company asks for it."""
        po13 = self._create_po([(self.p3, 1, 15000.0)])
        bill13 = self._create_bill(po13, qty=1)
        self._end_transaction()
        self.assertEqual(bill13.receipt_check_state, "none")
        self.assertFalse(bill13.receipt_check_line_ids)

        self.company.receipt_match_check_service = True
        self._end_transaction()
        self.assertEqual(bill13.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill13).receipt_excess_qty, 1.0)

        po13.order_line.qty_received = 1
        self._end_transaction()
        self.assertEqual(bill13.receipt_check_state, "matched")

        self.company.receipt_match_check_service = False
        po14 = self._create_po([(self.p1, 10, 410.0), (self.p3, 1, 15000.0)])
        self._receive(po14, 10)
        bill14 = self._create_bill(po14)
        self._end_transaction()
        self.assertEqual(bill14.receipt_check_state, "matched")
        self.assertEqual(bill14.receipt_check_line_ids.product_id, self.p1)

    def test_11_lines_without_purchase_order(self):
        """Test 11 (R2, R3): lines without a PO link are never checked."""
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.vendor_2.id,
                "invoice_date": "2026-11-02",
                "invoice_line_ids": [
                    Command.create(
                        {"product_id": self.p1.id, "quantity": 5, "price_unit": 410.0}
                    )
                ],
            }
        )
        bill.action_post()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "none")

        po15 = self._create_po([(self.p1, 10, 410.0)])
        self._receive(po15, 10)
        bill15 = self._create_bill(po15, post=False)
        bill15.write(
            {
                "invoice_line_ids": [
                    Command.create(
                        {"product_id": self.p1.id, "quantity": 5, "price_unit": 410.0}
                    )
                ]
            }
        )
        bill15.action_post()
        self._end_transaction()
        self.assertEqual(bill15.receipt_check_state, "matched")
        self.assertEqual(len(bill15.receipt_check_line_ids), 1)

    def test_14_paid_bill_goes_on_hold(self):
        """Test 14 (R11, R22): a paid bill goes on hold after a return."""
        po = self._create_po([(self.p1, 20, 410.0)])
        self._receive(po, 20)
        bill = self._create_bill(po)
        self._end_transaction()
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=bill.ids
        ).create({})._create_payments()
        self._end_transaction()
        payment_state = bill.payment_state
        self.assertIn(payment_state, ("paid", "in_payment"))
        self._return(po, 4)
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill).receipt_excess_qty, 4.0)
        self.assertEqual(self._open_activities(bill).user_id, self.ana)
        self.assertEqual(bill.payment_state, payment_state)

    def test_15_activity_fallbacks(self):
        """Test 15 (R22): without a buyer the bill's user gets the activity;
        without either, no activity."""
        po = self._create_po([(self.p2, 1, 85.0)], buyer=self.env["res.users"])
        self.assertFalse(po.user_id)
        bill = self._create_bill(po, post=False)
        bill.invoice_user_id = self.luis
        bill.action_post()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(self._open_activities(bill).user_id, self.luis)

        po_2 = self._create_po([(self.p2, 1, 85.0)], buyer=self.env["res.users"])
        bill_2 = self._create_bill(po_2, post=False)
        bill_2.invoice_user_id = False
        bill_2.action_post()
        self._end_transaction()
        self.assertEqual(bill_2.receipt_check_state, "hold")
        self.assertFalse(self._open_activities(bill_2))

    def test_16_background_trigger_without_bill_access(self):
        """Test 16 (R24): a warehouse user who cannot read bills validates the
        return; the note and the activity are still created."""
        self.assertFalse(self.pedro.has_group("account.group_account_invoice"))
        _po, bill = self._bill_and_return(return_user=self.pedro)
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(len(self._notes(bill)), 1)
        self.assertEqual(len(self._open_activities(bill)), 1)

    def _break_h(self, bill):
        self.env.cr.execute(
            "UPDATE account_move SET receipt_check_state = 'none' WHERE id = %s",
            [bill.id],
        )
        self.env.cr.execute(
            "UPDATE account_move_line SET receipt_excess_qty = 0 WHERE move_id = %s",
            [bill.id],
        )
        # Forget the activity and notes produced while building H.
        self._open_activities(bill).unlink()
        self._notes(bill).unlink()
        self.env.invalidate_all()
        self.assertEqual(bill.receipt_check_state, "none")

    def test_17_install_hook(self):
        """Test 17 (R31): the post-init hook computes the state of existing
        bills without notes or activities."""
        _po, bill = self._make_h()
        self._break_h(bill)
        messages_before = bill.message_ids
        post_init_hook(self.env)
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill).receipt_excess_qty, 10.0)
        self.assertEqual(bill.message_ids, messages_before)
        self.assertFalse(self._open_activities(bill))

    def test_18_recheck_action(self):
        """Test 18 (R37): Recheck receipts fixes the state and notifies."""
        _po, bill = self._make_h()
        self._break_h(bill)
        action = self.env.ref("account_bill_receipt_match.action_recheck_receipts")
        action.with_user(self.marta).with_context(
            active_model="account.move", active_ids=bill.ids, active_id=bill.id
        ).run()
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "hold")
        self.assertEqual(len(self._notes(bill)), 1)
        self.assertEqual(len(self._open_activities(bill)), 1)

    def test_19_multi_company(self):
        """Test 19 (R42): each bill uses its own company's tolerance."""
        company_2 = self.setup_other_company(name="Sucursal Demo Norte SRL")[
            "company"
        ]
        company_2.write({"vat": "199900032", "receipt_match_tolerance": 5.0})
        self.env.user.company_ids |= company_2
        self.ana.company_ids |= company_2
        product = self.p1.with_company(company_2)
        product.property_account_expense_id = self.env["account.account"].search(
            [
                ("company_ids", "in", company_2.ids),
                ("account_type", "=", "expense"),
            ],
            limit=1,
        )
        env_2 = self.env(context=dict(self.env.context, allowed_company_ids=company_2.ids))
        self.env = env_2
        po_2 = self._create_po([(self.p1, 100, 410.0)], company=company_2)
        self._receive(po_2, 100)
        bill_2 = self._create_bill(po_2, qty=104)
        self._end_transaction()
        self.assertEqual(bill_2.company_id, company_2)
        self.assertEqual(bill_2.receipt_check_state, "matched")

        self.env = self.env(
            context=dict(self.env.context, allowed_company_ids=self.company.ids)
        )
        po_1 = self._create_po([(self.p1, 100, 410.0)])
        self._receive(po_1, 100)
        bill_1 = self._create_bill(po_1, qty=104)
        self._end_transaction()
        self.assertEqual(bill_1.receipt_check_state, "hold")
        self.assertEqual(self._checked_line(bill_1).receipt_excess_qty, 4.0)
