# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import BanescoCommon


@tagged("post_install", "-at_install")
class TestBanescoFile(BanescoCommon):
    def _order_at09(self):
        return self._order(
            self.b1 | self.b2 | self.b3 | self.b4,
            description="Pago suplidores diciembre",
        )

    def test_at09_supplier_payments_by_ach(self):
        """AT-9 (R31-R39, R42-R46): four bills, three payments, by ACH; the file
        is byte for byte the one of Appendix C."""
        order = self._order_at09()
        content = self._generate(order)
        self.assertEqual(len(order.payment_ids), 3)
        grouped = order.payment_ids.filtered(lambda p: p.partner_id == self.s1)
        self.assertEqual(grouped.amount, 17500.50)
        self.assertEqual(grouped.payment_reference, "FACT-1001 - FACT-1002")
        self.assertEqual(
            order.payment_file_id.name, order.name.replace("/", "-") + ".txt"
        )
        self.assertEqual(content, self._expected("at09_banesco_ach.txt"))
        self.assertEqual(len(content), 651)

    def test_at10_lbtr_reference_email_phone(self):
        """AT-10 (R36.2, R37.2, R45, R46): an order without description uses its
        reference; LBTR uses the LBTR code, but a Banesco account stays B; an
        invalid email is left out."""
        order = self._order(
            self.b5 | self.b6,
            date_scheduled="2026-12-11",
            name="PAY0042",
            l10n_do_channel="lbtr",
        )
        self.assertEqual(order.name, "PAY0042")
        content = self._generate(order)
        self.assertEqual(content, self._expected("at10_banesco_lbtr.txt"))
        self.assertEqual(order.payment_file_id.name, "PAY0042.txt")

    def test_at11_payroll(self):
        """AT-11 (R19, R36.3): transaction type payroll writes PN."""
        self.method_line.l10n_do_transaction_type = "PN"
        content = self._generate(self._order_at09())
        self.assertEqual(content, self._expected("at11_banesco_payroll.txt"))

    def _setup_usd(self):
        usd_account = self.env["res.partner.bank"].create(
            {
                "acc_number": "1234567891",
                "partner_id": self.company.partner_id.id,
                "bank_id": self.bank_banesco.id,
                "currency_id": self.usd.id,
            }
        )
        journal = self.env["account.journal"].create(
            {
                "name": "Banesco USD",
                "code": "BUSD",
                "type": "bank",
                "currency_id": self.usd.id,
                "bank_account_id": usd_account.id,
            }
        )
        method_line = self._banesco_method_line(journal)
        s1_usd = self._account(
            self.s1,
            "009988776655",
            self.bank_banesco,
            "savings",
            currency_id=self.usd.id,
        )
        b7 = self._bill(
            self.s1,
            1234.56,
            "FACT-2001",
            "2026-12-15",
            currency=self.usd,
            account=s1_usd,
        )
        return method_line, b7

    def test_at12_usd(self):
        """AT-12 (R22, R23, R36): a USD order paying a Banesco USD account."""
        method_line, b7 = self._setup_usd()
        order = self._order(b7, method_line=method_line, description="Pago USD")
        content = self._generate(order)
        self.assertEqual(content, self._expected("at12_banesco_usd.txt"))

    def test_at12_usd_other_bank(self):
        """AT-12 (R23): in USD, only Banesco accounts can be paid."""
        method_line, b7 = self._setup_usd()
        self.s2_account.currency_id = self.usd
        b8 = self._bill(self.s2, 50.0, "USD-S2", "2026-12-15", currency=self.usd)
        order = self._order(b7 | b8, method_line=method_line, description="Pago USD")
        with self.assertRaises(UserError) as error:
            order.draft2open()
        self.assertIn("USD", str(error.exception))
        self.assertIn("Banesco", str(error.exception))
        self.assertIn("José Pérez Núñez", str(error.exception))
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.payment_ids)

    def test_at13_long_holder_name(self):
        """AT-13 (R27, R37.3, R42): the holder name is normalised and cut to 30."""
        self.s2_account.acc_holder_name = (
            "Distribuidora Internacional de Productos Agrícolas del Cibao SRL"
        )
        records = self._records(self._generate(self._order_at09()))
        self.assertEqual(
            records[2],
            "DADISTRIBUIDORA INTERNACIONAL DE0712345678          S1010107"
            "08   00000082507500100000009    HONORARIOS NOV 2026         "
            "                                                            "
            "        ",
        )
        self.assertEqual(len(records[2]), 188)

    def test_at15_cents(self):
        """AT-15 (R38, R39): small amounts are written exactly, and the header
        total is the sum of the details as written."""
        for amount, expected in (
            (0.29, "000000000029"),
            (0.57, "000000000057"),
            (1234.56, "000000123456"),
        ):
            with self.subTest(amount=amount):
                bill = self._bill(self.s1, amount, f"C-{amount}", "2026-12-15")
                header, detail = self._records(self._generate(self._order(bill)))
                self.assertEqual(detail[65:77], expected)
                self.assertEqual(header[58:70], expected)
        records = self._records(self._generate(self._order_at09()))
        details = [int(record[65:77]) for record in records[1:]]
        self.assertEqual(details, [1750050, 825075, 100000])
        self.assertEqual(int(records[0][58:70]), sum(details))
        self.assertEqual(int(records[0][70:79]), 3)

    def test_r33_r34_layout(self):
        """R32-R35: header then details, fixed widths, CR LF, ASCII only."""
        content = self._generate(self._order_at09())
        self.assertTrue(content.isascii())
        self.assertNotIn(b"\n", content.replace(b"\r\n", b""))
        records = self._records(content)
        self.assertEqual([len(r) for r in records], [79, 188, 188, 188])
        self.assertEqual([r[0] for r in records], ["C", "D", "D", "D"])

    def test_at16_regenerate_and_upload(self):
        """AT-16 (R40, R47): cancelling, re-confirming and generating again
        gives the same bytes; uploading pays the bills as OCA's manual method
        does."""
        order = self._order_at09()
        first = self._generate(order)
        order.action_cancel()
        order.cancel2draft()
        self.assertFalse(order.payment_file_id)
        second = self._generate(order)
        self.assertEqual(first, second)
        order.generated2uploaded()
        self.assertEqual(order.state, "uploaded")
        bills = self.b1 | self.b2 | self.b3 | self.b4
        states = bills.mapped("payment_state")
        self.assertTrue(all(state in ("paid", "in_payment") for state in states))
        # The same kind of bills through a file-less method end the same way.
        manual_bills = (
            self._bill(self.s1, 15000.00, "M-1", "2026-12-12")
            | self._bill(self.s1, 2500.50, "M-2", "2026-12-14")
            | self._bill(self.s2, 8250.75, "M-3", "2026-12-15")
            | self._bill(self.s3, 1000.00, "M-4", "2026-12-15")
        )
        manual = self._order(manual_bills, method_line=self.manual_line)
        manual.draft2open()
        manual.open2generated()
        manual.generated2uploaded()
        self.assertEqual(manual_bills.mapped("payment_state"), states)
        self.assertEqual(
            [p.state for p in manual.payment_ids.sorted("id")],
            [p.state for p in order.payment_ids.sorted("id")],
        )
        self.assertEqual(
            [p.is_reconciled for p in manual.payment_ids.sorted("id")],
            [p.is_reconciled for p in order.payment_ids.sorted("id")],
        )

    def test_r17_other_method_no_file(self):
        """R4, R17: an order of another method gets no Banesco file."""
        manual = self._order(self.b3, method_line=self.manual_line)
        manual.draft2open()
        manual.open2generated()
        self.assertEqual(manual.state, "generated")
        self.assertFalse(manual.payment_file_id)
