from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import DgiiCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestRules(DgiiCommon):
    """Requirements not covered by the numbered acceptance tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t_serv = cls.taxes("tax_18_purch_serv")
        cls.t_goods = cls.taxes("tax_18_purch")

    def test_r08_period_by_accounting_date(self):
        """R8: reported in the month of the accounting date, with the invoice date
        as document date."""
        move = self.bill(
            self.suplidor,
            "B0100000801",
            "2026-02-28",
            [(self.paper, 100.0, False)],
            accounting_date="2026-03-03",
        )
        february = self.report("606", "202602")
        self.assertFalse(self.rows(february, move))
        march = self.report("606", "202603")
        self.assertEqual(march.line_ids.f606_06, "20260228")
        self.assertFalse(self.messages(march, move, "error"))

    def test_r63_document_date_after_period(self):
        """R63: a document date after the end of the period is an error."""
        move = self.bill(
            self.suplidor,
            "B0100000802",
            "2026-04-02",
            [(self.paper, 100.0, False)],
            accounting_date="2026-03-31",
        )
        report = self.report("606", "202603")
        self.assertIn(
            "document date 20260402 is after the end of the period",
            self.messages(report, move, "error"),
        )

    def test_r12_r69_r58_identification_warnings(self):
        """R12: type 11 expects a cédula; R69: a B number from an electronic issuer;
        R58: check digit as a warning only."""
        self.suplidor.l10n_do_dgii_electronic_since = "2026-01-01"
        move = self.bill(
            self.suplidor, "B1100000001", "2026-03-10", [(self.paper, 100.0, False)]
        )
        pedro = self.bill(
            self.pedro, "B0100000803", "2026-03-10", [(self.consulting, 100.0, False)]
        )
        report = self.report("606", "202603")
        warnings = self.messages(report, move, "warning")
        self.assertTrue(any("expect the supplier's cédula" in m for m in warnings))
        self.assertTrue(any("issues e-CF since" in m for m in warnings))
        self.assertIn(
            "identification 00100000004 fails the DGII check digit",
            self.messages(report, pedro, "warning"),
        )
        self.assertFalse(self.messages(report, pedro, "error"))

    def test_r12_minor_expenses_own_rnc(self):
        """R12: minor expenses (type 13) carry the company's own RNC."""
        move = self.bill(
            self.pedro, "B1300000001", "2026-03-10", [(self.consulting, 100.0, False)]
        )
        report = self.report("606", "202603")
        self.assertEqual(report.line_ids.f606_01, "131000001")
        self.assertEqual(report.line_ids.f606_02, "1")
        self.assertFalse(self.messages(report, move, "error"))

    def test_r57_zero_cedula(self):
        """R57: cédula 00000000000 is refused."""
        partner = (
            self.env["res.partner"]
            .with_context(no_vat_validation=True)
            .create({"name": "Ceros", "vat": "000-0000000-0", "country_id": self.do.id})
        )
        move = self.bill(
            partner, "B0100000804", "2026-03-10", [(self.paper, 1.0, False)]
        )
        report = self.report("606", "202603")
        self.assertIn(
            "cédula 00000000000 is not accepted", self.messages(report, move, "error")
        )

    def test_r18_note_needs_modified_ncf(self):
        """R18: a vendor credit note with a fiscal number needs the modified one;
        a debit note made from its origin gets it pre-filled."""
        note = self.make_move(
            self.suplidor,
            "B0400000801",
            "2026-03-10",
            [(self.paper, 100.0, False)],
            move_type="in_refund",
            post=False,
        )
        with self.assertRaises(UserError):
            note.action_post()
        origin = self.bill(
            self.suplidor, "B0100000805", "2026-03-10", [(self.paper, 100.0, False)]
        )
        wizard = (
            self.env["account.debit.note"]
            .with_context(active_model="account.move", active_ids=origin.ids)
            .create({"date": "2026-03-12", "reason": "Freight", "copy_lines": True})
        )
        debit = self.env["account.move"].browse(wizard.create_debit()["res_id"])
        self.assertEqual(debit.debit_origin_id, origin)
        self.assertEqual(debit.l10n_do_dgii_modified_fiscal_number, "B0100000805")
        debit.write(
            {"invoice_date": "2026-03-12", "l10n_do_dgii_fiscal_number": "B0300000001"}
        )
        debit.action_post()
        report = self.report("606", "202603")
        line = report.line_ids.filtered(lambda r: r.move_id == debit)
        self.assertEqual((line.f606_04, line.f606_05), ("B0300000001", "B0100000805"))
        self.assertFalse(self.messages(report, debit, "error"))

    def test_r21_ecf_number_wins(self):
        """R21: the e-NCF assigned by l10n_do_ecf is the reported NCF."""
        move = self.invoice(
            self.cliente, "B0100000806", "2026-03-10", [(self.consulting, 100.0, False)]
        )
        move.l10n_do_ecf_encf = "E310000000005"
        self.assertEqual(move._l10n_do_dgii_reported_ncf(), "E310000000005")
        report = self.report("607", "202603")
        self.assertFalse(report.line_ids)
        self.assertEqual(report.ecf_ids.ecf_type, "31")

    def test_r23_category_chain(self):
        """R23: the nearest parent category with a type gives the type."""
        child = self.env["product.category"].create(
            {"name": "Office / Ink", "parent_id": self.office.id}
        )
        ink = self.env["product.product"].create(
            {"name": "Ink", "type": "consu", "categ_id": child.id}
        )
        move = self.bill(
            self.suplidor, "B0100000807", "2026-03-10", [(ink, 10.0, False)], post=False
        )
        self.assertEqual(move.l10n_do_dgii_expense_type, "09")

    def test_r26_foreign_currency(self):
        """R26: amounts in DOP at the rate used when posting."""
        usd = self.setup_other_currency("USD", rates=[("2026-01-01", 0.02)])
        move = self.bill(
            self.suplidor,
            "B0100000808",
            "2026-03-10",
            [(self.paper, 100.0, self.t_goods)],
            currency_id=usd.id,
        )
        report = self.report("606", "202603")
        line = report.line_ids.filtered(lambda r: r.move_id == move)
        self.assertEqual((line.f606_09, line.f606_11), ("5000.00", "900.00"))
        self.assertFalse(self.messages(report, move, "error"))

    def test_r28_r30_tax_categories(self):
        """R28: ISC, other taxes and legal tip; R30: ITBIS subject to
        proportionality."""
        self.tax_ref("tax_18_purch_serv").l10n_do_dgii_itbis_treatment = "proportional"
        taxes = self.taxes(
            "tax_18_purch_serv", "tax_10_telco", "tax_2_telco", "tax_tip_purch"
        )
        move = self.bill(
            self.suplidor,
            "B0100000809",
            "2026-03-10",
            [(self.consulting, 1000.0, taxes)],
        )
        report = self.report("606", "202603")
        line = report.line_ids
        self.assertEqual(
            (line.f606_11, line.f606_13, line.f606_15),
            ("180.00", "180.00", "180.00"),
        )
        self.assertEqual(
            (line.f606_20, line.f606_21, line.f606_22), ("100.00", "20.00", "100.00")
        )
        self.assertFalse(self.messages(report, move, "error"))

    def test_r31_two_isr_types(self):
        """R31: ISR withholdings of two types on one document is an error."""
        taxes = self.taxes("ret_15_income_person", "ret_15_income_rent")
        move = self.bill(
            self.pedro, "B0100000810", "2026-03-10", [(self.consulting, 1000.0, taxes)]
        )
        self.pay(move, move.amount_total, "2026-03-12", self.bank)
        report = self.report("606", "202603")
        self.assertTrue(
            any(
                "ISR withholding type missing or ambiguous" in m
                for m in self.messages(report, move, "error")
            )
        )

    # ------------------------------------------------------------------
    # ISR checks from DGII's pre-validator (issue #19)
    # ------------------------------------------------------------------

    def isr_tax(self, rate, isr_type):
        """A purchase ISR withholding of `rate` percent with the given type."""
        return self.tax_ref("ret_15_income_person").copy(
            {
                "name": f"-{rate:g}% ISR type {isr_type} (test)",
                "amount": -rate,
                "l10n_do_dgii_category": "isr_withholding",
                "l10n_do_dgii_isr_type": isr_type,
            }
        )

    def paid_bill(self, partner, ncf, lines):
        move = self.bill(partner, ncf, "2026-03-10", lines)
        self.pay(move, move.amount_total, "2026-03-12", self.bank)
        return move

    def test_prevalidator_itbis_withheld_without_isr(self):
        """From DGII's pre-validator (issue #19, item 1): ITBIS withheld on
        services from an individual (identification type 2) without ISR blocks
        the file."""
        message = (
            "ITBIS is withheld on services from an individual but no ISR is "
            "withheld; DGII's pre-validator requires an ISR withholding type and "
            "amount on such a row"
        )
        itbis_withheld = self.taxes("tax_18_purch_serv", "ret_100_tax_person")
        person = self.paid_bill(
            self.pedro, "B0100000830", [(self.consulting, 1000.0, itbis_withheld)]
        )
        itbis_30 = self.taxes("tax_18_purch_serv", "ret_30_tax_moral")
        company = self.paid_bill(
            self.suplidor, "B0100000831", [(self.consulting, 1000.0, itbis_30)]
        )
        report = self.report("606", "202603")
        person_line = report.line_ids.filtered(lambda r: r.move_id == person)
        self.assertEqual(
            (person_line.f606_02, person_line.f606_12, person_line.f606_18),
            ("2", "180.00", False),
        )
        self.assertIn(message, self.messages(report, person, "error"))
        self.assertNotIn(message, self.messages(report, company))
        self.assertFalse(report.attachment_id)
        # The same bill with ISR withheld at an accepted rate passes.
        with_isr = self.paid_bill(
            self.pedro,
            "B0100000832",
            [(self.consulting, 1000.0, itbis_withheld | self.isr_tax(10, "02"))],
        )
        report.action_generate()
        self.assertFalse(self.messages(report, with_isr, "error"))

    def test_prevalidator_isr_rate_limits(self):
        """From DGII's pre-validator (issue #19, item 2): the ISR withheld may not
        exceed 10 % (types 01, 02, 03, 06), 5 % (07, 08) or 2 % (04) of the
        invoiced amount; a row above its limit blocks the file."""
        limits = {
            "01": 10,
            "02": 10,
            "03": 10,
            "06": 10,
            "07": 5,
            "08": 5,
            "04": 2,
        }
        within, above = {}, {}
        number = 840
        for isr_type, rate in limits.items():
            for target, percent in ((within, rate), (above, rate + 1)):
                number += 1
                target[isr_type] = self.paid_bill(
                    self.suplidor,
                    f"B01{number:08d}",
                    [
                        (
                            self.consulting,
                            1000.0,
                            self.t_serv | self.isr_tax(percent, isr_type),
                        )
                    ],
                )
        report = self.report("606", "202603")
        for isr_type, rate in limits.items():
            with self.subTest(isr_type=isr_type):
                line = report.line_ids.filtered(
                    lambda r, t=isr_type: r.move_id == within[t]
                )
                self.assertEqual(
                    (line.f606_17, line.f606_18), (isr_type, f"{rate * 10:.2f}")
                )
                self.assertFalse(self.messages(report, within[isr_type]))
                self.assertIn(
                    f"ISR withheld ({(rate + 1) * 10:,.2f}) is more than {rate} % of "
                    f"the invoiced amount (1,000.00), the most DGII's pre-validator "
                    f"accepts for ISR type {isr_type}",
                    self.messages(report, above[isr_type], "error"),
                )
        self.assertFalse(report.attachment_id)

    def test_prevalidator_community_15_percent_fee(self):
        """From DGII's pre-validator (issue #19, item 2): Community's
        ret_15_income_person (15 %, preset type 02) is above every accepted rate."""
        taxes = self.taxes(
            "tax_18_purch_serv", "ret_100_tax_person", "ret_15_income_person"
        )
        move = self.paid_bill(
            self.pedro, "B0100000860", [(self.consulting, 20000.0, taxes)]
        )
        report = self.report("606", "202603")
        self.assertEqual(report.line_ids.f606_18, "3000.00")
        self.assertIn(
            "ISR withheld (3,000.00) is more than 10 % of the invoiced amount "
            "(20,000.00), the most DGII's pre-validator accepts for ISR type 02",
            self.messages(report, move, "error"),
        )
        self.assertFalse(report.attachment_id)

    def test_prevalidator_isr_types_05_09_warn(self):
        """From DGII's pre-validator (issue #19, item 2): no rate tried was accepted
        for types 05 and 09, so they get a warning and the file is still built."""
        moves = {
            isr_type: self.paid_bill(
                self.suplidor,
                ncf,
                [(self.consulting, 1000.0, self.t_serv | self.isr_tax(1, isr_type))],
            )
            for isr_type, ncf in (("05", "B0100000870"), ("09", "B0100000871"))
        }
        report = self.report("606", "202603")
        for isr_type, move in moves.items():
            self.assertIn(
                f"DGII's pre-validator rejected every ISR rate tried for ISR type "
                f"{isr_type}; check this row with DGII's tool before sending",
                self.messages(report, move, "warning"),
            )
            self.assertFalse(self.messages(report, move, "error"))
        self.assertTrue(report.attachment_id)

    def test_r34_amount_too_long(self):
        """R34: amounts of 1,000,000,000.00 or more do not fit."""
        move = self.bill(
            self.suplidor, "B0100000811", "2026-03-10", [(self.paper, 1e9, False)]
        )
        report = self.report("606", "202603")
        self.assertIn(
            "amount 1000000000.00 is longer than 12 characters",
            self.messages(report, move, "error"),
        )

    def test_r36_advance_before_invoice(self):
        """R36: a payment before the invoice date settles on the invoice date."""
        payment = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "supplier",
                "partner_id": self.suplidor.id,
                "amount": 100.0,
                "date": "2026-03-01",
                "journal_id": self.bank.id,
            }
        )
        payment.action_post()
        move = self.bill(
            self.suplidor,
            "B0100000812",
            "2026-03-10",
            [(self.paper, 100.0, False)],
            accounting_date="2026-03-10",
        )
        self.reconcile(move, payment.move_id)
        report = self.report("606", "202603")
        self.assertEqual(report.line_ids.f606_07, "20260310")
        self.assertEqual(report.line_ids.f606_23, "02")

    def test_r40_abroad_warning(self):
        """R40: ITBIS withheld on a payment abroad is left out with a warning."""
        taxes = self.taxes("tax_18_purch_serv", "ret_100_tax_person")
        move = self.bill(
            self.foreign, "B1700000003", "2026-03-10", [(self.cloud, 1000.0, taxes)]
        )
        self.pay(move, move.amount_total, "2026-03-12", self.bank)
        report = self.report("606", "202603")
        line = report.line_ids
        self.assertEqual(
            (line.f606_11, line.f606_12, line.f606_15), ("180.00", False, "180.00")
        )
        self.assertTrue(
            any("payments abroad" in m for m in self.messages(report, move, "warning"))
        )

    def test_r41_journal_defaults(self):
        """R41: default DGII payment methods of journals."""
        self.assertEqual(self.cash.l10n_do_dgii_payment_method, "cash")
        self.assertEqual(self.bank.l10n_do_dgii_payment_method, "bank")
        card = self.env["account.journal"].create(
            {
                "name": "Tarjeta",
                "code": "TCF",
                "type": "credit",
                "company_id": self.company.id,
            }
        )
        self.assertEqual(card.l10n_do_dgii_payment_method, "card")

    def test_r42_misc_counterpart_and_override(self):
        """R42: a miscellaneous counterpart gives no method (04 with a warning);
        the override wins; a card journal gives 03."""
        move = self.bill(
            self.suplidor, "B0100000813", "2026-03-10", [(self.paper, 100.0, False)]
        )
        payable = move.line_ids.filtered(
            lambda line: line.account_type == "liability_payable"
        )
        misc = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self.company_data["default_journal_misc"].id,
                "date": "2026-03-15",
                "line_ids": [
                    Command.create(
                        {
                            "account_id": payable.account_id.id,
                            "partner_id": self.suplidor.id,
                            "debit": 100.0,
                            "name": "Offset",
                        }
                    ),
                    Command.create(
                        {
                            "account_id": self.company_data[
                                "default_account_revenue"
                            ].id,
                            "credit": 100.0,
                            "name": "Offset",
                        }
                    ),
                ],
            }
        )
        misc.action_post()
        self.reconcile(move, misc)
        report = self.report("606", "202603")
        self.assertEqual(report.line_ids.f606_23, "04")
        self.assertIn(
            "payment method undetermined; written as 04",
            self.messages(report, move, "warning"),
        )
        move.l10n_do_dgii_payment_method_override = "05"
        report.action_generate()
        self.assertEqual(report.line_ids.f606_23, "05")

    def test_at15_payment_methods_606(self):
        """AT-15 (R41, R42): two payments by different methods give 07."""
        move = self.bill(
            self.suplidor,
            "B0100000300",
            "2026-03-05",
            [(self.consulting, 1000.0, self.t_serv)],
        )
        self.pay(move, 500.0, "2026-03-15", self.cash)
        self.pay(move, 680.0, "2026-03-20", self.bank)
        report = self.report("606", "202603")
        self.assertEqual(
            self.rows(report, move),
            [
                "131000002|1|02|B0100000300||20260305|20260320|1000.00||1000.00|"
                "180.00||||180.00||||||||07"
            ],
        )
        self.assert_dgii_file(report, "at15_606")
        move.l10n_do_dgii_payment_method_override = "05"
        report.action_generate()
        self.assertEqual(report.line_ids.f606_23, "05")

    def test_r76_r79_order_and_download(self):
        """R76: rows by document date, then NCF; R79: the download is the stored
        file."""
        later = self.bill(
            self.suplidor, "B0100000815", "2026-03-20", [(self.paper, 1.0, False)]
        )
        second = self.bill(
            self.suplidor, "B0100000817", "2026-03-05", [(self.paper, 1.0, False)]
        )
        first = self.bill(
            self.suplidor, "B0100000816", "2026-03-05", [(self.paper, 1.0, False)]
        )
        report = self.report("606", "202603")
        self.assertEqual(report.line_ids.move_id, first | second | later)
        self.assertEqual(report.line_ids.mapped("sequence"), [1, 2, 3])
        action = report.action_download()
        self.assertEqual(
            action["url"], f"/web/content/{report.attachment_id.id}?download=true"
        )

    def test_r88_related_party(self):
        """R88: the related-party flag is 609 field 7."""
        self.foreign.write(
            {
                "l10n_do_dgii_related_party": True,
                "l10n_do_dgii_service_type": "2",
                "l10n_do_dgii_service_detail": "21",
            }
        )
        self.bill(
            self.foreign, "B1700000004", "2026-03-10", [(self.cloud, 10.0, False)]
        )
        report = self.report("609", "202603")
        self.assertEqual(report.line_ids.f609_07, "1")
        self.assertEqual(report.line_ids.f609_05, "2")
        self.assertEqual(report.line_ids.f609_06, "21")
