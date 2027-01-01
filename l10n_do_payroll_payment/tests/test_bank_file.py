# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 24-27 of specs/payroll_payment_batch.md: the Banesco file of
a payroll order (R48-R50, R53, R13), compared byte for byte with the spec's
examples (R75), and issue #333's employee whose cédula fails the check digit."""

from odoo import Command
from odoo.tests import tagged

from .common import D, DoPaymentCase


@tagged("post_install", "-at_install")
class TestBankFile(DoPaymentCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slip_ana = cls._confirmed(cls.ana)
        cls.slip_dario = cls._confirmed(cls.dario)

    def _march_order(self):
        result = self.pay(self.slip_ana | self.slip_dario)
        self.assertFalse(result["skipped"])
        return result["order"]

    def test_24_payroll_file(self):
        """Test 24 (R48, R49, R53, R13): the file of the March order is exactly
        the spec's three records, 461 bytes, with PN although the method line
        says PP, and the cédulas stored on the payslips."""
        self.assertEqual(self.slip_ana.l10n_do_id_number, "99900000011")
        order = self._march_order()
        self.assertEqual(order.description, "Nómina marzo 2026")
        self.assertEqual(
            self.lines_table(order),
            [
                ("Ana Ficticia Pérez", "001234500011", 52967.35),
                ("Darío Muestra Peña", "0712300044", 37193.35),
            ],
        )
        self.assertEqual(
            set(order.sudo().payment_line_ids.mapped("communication")),
            {"Nómina 2026-03"},
        )
        content = self.generate(order)
        self.assertEqual(content, self.expected("t24_payroll_banesco.txt"))
        self.assertEqual(len(content), 461)
        self.assertEqual(self.method_line.l10n_do_transaction_type, "PP")

    def test_25_contact_data(self):
        """Test 25 (R50): with "Correo y móvil de trabajo", Ana's record carries
        her work email and work mobile; Darío, who has none, is unchanged."""
        self.assertEqual(self.company.l10n_do_payroll_bank_contact, "none")
        self.company.l10n_do_payroll_bank_contact = "work"
        self.ana.write(
            {"work_email": "ana@prueba.example", "mobile_phone": "+1 809-555-0111"}
        )
        self.dario.write({"work_email": False, "mobile_phone": False})
        content = self.generate(self._march_order())
        self.assertEqual(content, self.expected("t25_payroll_contact.txt"))

    def test_25_contact_none(self):
        """R50: with the default "Ninguno", nothing is written even when the
        work contact has an email and a phone (they would be written for a
        supplier, R45, R46)."""
        self.ana.write(
            {"work_email": "ana@prueba.example", "mobile_phone": "+1 809-555-0111"}
        )
        self.ana.work_contact_id.phone = "+1 809-555-0112"
        content = self.generate(self._march_order())
        self.assertEqual(content, self.expected("t24_payroll_banesco.txt"))

    def test_26_supplier_order_keeps_type(self):
        """Test 26 (R48): a supplier order on the same method line writes the
        method line's PP, as l10n_do_bank_payment_file's test 9."""
        supplier = (
            self.env["res.partner"]
            .with_context(no_vat_validation=True)
            .create(
                {
                    "name": "Suplidora Ficticia SRL",
                    "is_company": True,
                    "vat": "199000056",
                }
            )
        )
        account = self.env["res.partner.bank"].create(
            {
                "acc_number": "001234567890",
                "partner_id": supplier.id,
                "bank_id": self.bank_banesco.id,
                "l10n_do_account_type": "current",
                "allow_out_payment": True,
            }
        )
        expense = self._account("61010100")
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": supplier.id,
                "invoice_date": "2026-03-01",
                "invoice_date_due": "2026-03-31",
                "payment_reference": "FACT-3001",
                "partner_bank_id": account.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Suministros",
                            "quantity": 1.0,
                            "price_unit": 1000.0,
                            "account_id": expense.id,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )
        bill.action_post()
        self.env.user.group_ids = [
            Command.link(
                self.env.ref("account_payment_batch_oca.group_account_payment").id
            )
        ]
        order = self.env["account.payment.order"].create(
            {
                "payment_type": "outbound",
                "payment_method_line_id": self.method_line.id,
                "description": "Pago suplidores marzo",
            }
        )
        order.write({"date_prefered": "fixed", "date_scheduled": "2026-03-31"})
        bill.line_ids.filtered(
            lambda line: line.account_id.account_type == "liability_payable"
        ).create_payment_line_from_move_line(order)
        self.assertFalse(order.payroll_order)
        order.draft2open()
        order.open2generated()
        header, detail = self.records(order.payment_file_id.raw)
        self.assertEqual(header[31:33], "PP")
        # The supplier keeps its RNC as identification (R26, R43).
        self.assertEqual(detail[77:92], "199000056".ljust(15))

    def test_27_document_stored_on_payslip(self):
        """Test 27 (R49): Ana's cédula changed on the employee after her payslip
        was confirmed: the file still writes the cédula of the payslip."""
        self.ana.identification_id = "99900000103"
        records = self.records(self.generate(self._march_order()))
        self.assertEqual(records[1][77:92], "99900000011".ljust(15))
        self.assertEqual(records[2][77:92], "99900000045".ljust(15))

    def test_49_grouped_payslips_latest_document(self):
        """R49: a payment that groups two payslips of Ana writes the identity
        document of the latest one (March), not of the last one confirmed
        (February, confirmed after her cédula changed)."""
        self.ana.identification_id = "99900000103"
        february = self._confirmed(self.ana, 2026, 2)
        self.assertEqual(february.l10n_do_id_number, "99900000103")
        order = self.pay(february | self.slip_ana)["order"]
        self.assertEqual(len(order.sudo().payment_line_ids), 2)
        records = self.records(self.generate(order))
        self.assertEqual(len(records), 2, "one payment for both payslips")
        self.assertEqual(records[1][77:92], "99900000011".ljust(15))

    def test_49_hooks(self):
        """R49: the identification of a payroll line and payment is the payslip's
        document, never the tax ID of the work contact; a supplier line keeps
        its partner's tax ID (l10n_do_bank_payment_file R26)."""
        self.ana.work_contact_id.with_context(no_vat_validation=True).vat = "199000021"
        order = self._march_order().sudo()
        line = order.payment_line_ids.filtered(
            lambda x: x.partner_id == self.ana.work_contact_id
        )
        self.assertEqual(order._l10n_do_line_identification(line), "99900000011")
        self.confirm(order)
        payment = order.sudo().payment_ids.filtered(
            lambda p: p.partner_id == self.dario.work_contact_id
        )
        self.assertEqual(order._l10n_do_payment_identification(payment), "99900000045")
        self.assertEqual(order._l10n_do_banesco_transaction_type(), "PN")

    def test_333_check_digit_paid(self):
        """Issue #333: an employee whose cédula fails the check digit gets
        warning D-C10 on the payslip, which is confirmed and paid; the file
        writes the cédula as stored."""
        eva = self._employee(
            "Eva Sinpapeles Cruz", 60000.0, "99900000012", "199000021", self.ventas
        )
        account = self._salary_account(eva, "001234500077", self.bank_banesco)
        slip = self.payslip(eva, 2026, 3)
        self.assertIn("D-C10", slip.l10n_do_check_ids.mapped("code"))
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
        result = self.pay(slip)
        self.assertFalse(result["skipped"])
        order = result["order"]
        self.assertEqual(
            self.lines_table(order),
            [("Eva Sinpapeles Cruz", account.acc_number, 52967.35)],
        )
        records = self.records(self.generate(order))
        self.assertEqual(records[1][77:92], "99900000012".ljust(15))
        self.upload(order)
        self.assertTrue(slip.paid)
