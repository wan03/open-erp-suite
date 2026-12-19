"""Bills paid through OCA payment orders (issue #156).

These tests run only where OCA's account_payment_batch_oca is installed. It stays
out of the manifest: it is AGPL-3, and depending on it would make this module
AGPL-3 (standards/licences.md).
"""

from odoo.tests import freeze_time, tagged

from .common import DgiiCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestPaymentOrder(DgiiCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.batch_installed = "account.payment.order" in cls.env
        if not cls.batch_installed:
            return
        cls.env.user.group_ids |= cls.env.ref(
            "account_payment_batch_oca.group_account_payment"
        )
        # As in AT-2/AT-3: ITBIS 18 % withheld in full and 15 % ISR (type 02).
        cls.t_withheld = cls.taxes(
            "tax_18_purch_serv", "ret_100_tax_person", "ret_15_income_person"
        )
        method = (
            cls.env["account.payment.method"]
            .sudo()
            .create(
                {
                    "name": "Transferencia por lote",
                    "code": "test_manual",
                    "payment_type": "outbound",
                    "payment_order_ok": True,
                }
            )
        )
        MethodLine = cls.env["account.payment.method.line"]
        # The order's payments are booked when the order is uploaded.
        cls.booked = MethodLine.create(
            {
                "name": "Lote con cuenta de pagos pendientes",
                "journal_id": cls.bank.id,
                "payment_method_id": method.id,
                "selectable": True,
                "payment_account_id": cls.outstanding_account("outbound").id,
            }
        )
        # No outstanding account: with account_payment_batch_oca installed,
        # Community gives the order's payments no journal entry.
        cls.unbooked = MethodLine.create(
            {
                "name": "Lote sin cuenta de pagos pendientes",
                "journal_id": cls.bank.id,
                "payment_method_id": method.id,
                "selectable": True,
            }
        )

    def setUp(self):
        super().setUp()
        if not self.batch_installed:
            self.skipTest(
                "Payment-order tests need account_payment_batch_oca, which is not "
                "installed in this database (issue #156)."
            )

    def bill_by_order(self, ncf, when, method_line):
        """A bill like AT-2's (20,000.00 of fees from an individual, 17,000.00 to
        pay), to be paid by a payment order of `method_line`."""
        return self.bill(
            self.pedro,
            ncf,
            when,
            [(self.consulting, 20000.0, self.t_withheld)],
            preferred_payment_method_line_id=method_line.id,
        )

    def pay_by_order(self, move):
        """Add the bill to a payment order and run the order to "uploaded". The
        order pays on the due date or today, whichever is later, so the tests
        freeze today's date (as a decorator: the order's dates are not frozen
        by the context-manager form)."""
        move.create_account_payment_line()
        order = move.line_ids.payment_line_ids.order_id
        self.assertEqual(len(order), 1)
        order.draft2open()
        order.open2generated()
        order.generated2uploaded()
        self.assertEqual(order.state, "uploaded")
        return order.payment_ids

    def statement_payment(self, move, amount, when):
        """A bank statement line matched with the bill, the way OCA's
        account_reconcile_oca matches one: its counterpart is reconciled with
        the bill's payable line."""
        payable = move.line_ids.filtered(
            lambda line: line.account_id.account_type == "liability_payable"
        )
        st_line = self.env["account.bank.statement.line"].create(
            {
                "journal_id": self.bank.id,
                "date": when,
                "payment_ref": move.l10n_do_dgii_fiscal_number,
                "partner_id": move.partner_id.id,
                "amount": -amount,
                "counterpart_account_id": payable.account_id.id,
            }
        )
        counterpart = st_line.move_id.line_ids.filtered(
            lambda line: line.account_id == payable.account_id
        )
        (payable | counterpart).reconcile()
        return st_line

    @freeze_time("2026-07-25")
    def test_r36_order_paid_same_month(self):
        """R36, R37.1, R38, R39, R42: a bill paid by an uploaded payment order
        whose payments are booked: field 7 is the payment's date, the
        withholdings are reported, the method is the bank journal's (02)."""
        move = self.bill_by_order("B0100000061", "2026-07-10", self.booked)
        payment = self.pay_by_order(move)
        self.assertTrue(payment.move_id)
        self.assertEqual(str(payment.date), "2026-07-25")
        self.assertTrue(move.currency_id.is_zero(move.amount_residual))
        july = self.report("606", "202607")
        self.assertEqual(
            self.rows(july, move),
            [
                "00100000004|2|02|B0100000061||20260710|20260725|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||02"
            ],
        )
        self.assertFalse(self.messages(july, move, "error"))
        august = self.report("606", "202608")
        self.assertFalse(self.rows(august, move))

    @freeze_time("2026-08-05")
    def test_r38_order_paid_next_month(self):
        """R36, R38, R39: a July bill paid by a payment order in August: the July
        row has no date and no withholdings; August has a withholding row with
        the payment's date."""
        move = self.bill_by_order("B0100000062", "2026-07-20", self.booked)
        payment = self.pay_by_order(move)
        self.assertEqual(str(payment.date), "2026-08-05")
        july = self.report("606", "202607")
        self.assertEqual(
            self.rows(july, move),
            [
                "00100000004|2|02|B0100000062||20260720||20000.00||20000.00|"
                "3600.00||||3600.00||||||||04"
            ],
        )
        self.assertFalse(self.messages(july, move, "error"))
        august = self.report("606", "202608")
        self.assertEqual(
            self.rows(august, move),
            [
                "00100000004|2|02|B0100000062||20260720|20260805|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||02"
            ],
        )
        self.assertEqual(august.line_ids.kind, "withholding")
        self.assertFalse(self.messages(august, move, "error"))

    @freeze_time("2026-07-25")
    def test_r36_order_without_entry_settles_on_statement(self):
        """R36, R37.1, R39, R42: a payment order whose payments have no journal
        entry leaves the bill open ("in payment") until the bank statement line
        is reconciled with it; the bill is then settled on the statement's date.
        TODO(issue #156, .fleet/questions.md Q1): R36 counts reconciliations
        only; whether such a payment settles the bill on its own date is the
        maintainer's decision."""
        move = self.bill_by_order("B0100000063", "2026-07-10", self.unbooked)
        payment = self.pay_by_order(move)
        self.assertFalse(payment.move_id)
        self.assertEqual(payment.state, "in_process")
        self.assertEqual(move.payment_state, "in_payment")
        july = self.report("606", "202607")
        self.assertEqual(
            self.rows(july, move),
            [
                "00100000004|2|02|B0100000063||20260710||20000.00||20000.00|"
                "3600.00||||3600.00||||||||04"
            ],
        )
        # R37.1/R39: the withholdings wait for the settlement, so no row has a
        # withholding without its date.
        self.assertFalse(self.messages(july, move, "error"))
        self.statement_payment(move, 17000.0, "2026-07-28")
        self.assertEqual(payment.state, "paid")
        july.action_generate()
        self.assertEqual(
            self.rows(july, move),
            [
                "00100000004|2|02|B0100000063||20260710|20260728|20000.00||20000.00|"
                "3600.00|3600.00|||3600.00||02|3000.00|||||02"
            ],
        )
        self.assertFalse(self.messages(july, move, "error"))

    @freeze_time("2026-07-25")
    def test_order_payments_reconcile(self):
        """The order's booked payment is reconciled with the bill through the
        payable account, so the report reads it like any payment (R36)."""
        move = self.bill_by_order("B0100000064", "2026-07-10", self.booked)
        payment = self.pay_by_order(move)
        partials = move.line_ids.matched_debit_ids | move.line_ids.matched_credit_ids
        self.assertEqual(
            (partials.debit_move_id | partials.credit_move_id).move_id,
            move | payment.move_id,
        )
        self.assertEqual(partials.mapped("max_date"), [payment.date])
        self.assertEqual(
            set(payment.move_id.line_ids.account_id.mapped("account_type")),
            {"asset_current", "liability_payable"},
        )
        self.assertEqual(payment.payment_line_ids.move_line_id.move_id, move)
