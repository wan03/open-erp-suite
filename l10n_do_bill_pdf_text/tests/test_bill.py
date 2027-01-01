"""The draft bill built from a reading (R39-R42, R11, R44) and acceptance
tests 1, 5, 6, 7, 11, 12 and 13."""

from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import (
    ODD_RNC,
    SUPPLIER_RNC,
    UNKNOWN_RNC,
    WRONG_DIGIT_RNC,
    BillReadingCommon,
)

NOW = "2027-01-20 15:00:00"


class BillCommon(BillReadingCommon):
    frozen_now = NOW

    def lines(self, bill):
        """[(label, amount, taxes)] of the bill's product lines."""
        return [
            (line.name, line.price_unit, line.tax_ids)
            for line in bill.invoice_line_ids.sorted("sequence")
        ]

    def cost_tax(self, xmlid):
        return self.env["account.chart.template"].with_company(self.company).ref(xmlid)

    def set_setting(self, field, value, user=None):
        self.company.with_user(user or self.marta)._l10n_do_bill_set({field: value})

    def set_s1(self, value):
        self.company.with_user(self.marta)._l10n_do_ecf_imp_set(
            {"l10n_do_ecf_imp_type32": value}
        )

    def post_bill(self, bill, user=None):
        self.as_user(bill, user).action_post()

    def confirm(self, bill, user=None):
        """ "Confirm values"; presses Confirm in the warnings dialog when there
        is one."""
        result = self.as_user(bill, user).action_l10n_do_bill_confirm_values()
        if isinstance(result, dict) and result.get("res_model"):
            wizard = (
                self.as_user(self.env[result["res_model"]], user)
                .with_context(**result.get("context", {}))
                .create({})
            )
            wizard.action_confirm()
            return wizard
        return None

    def record_check(self, bill, result="valid", user=None, note=False):
        action = self.as_user(bill, user).action_l10n_do_bill_dgii_check()
        wizard = (
            self.as_user(self.env[action["res_model"]], user)
            .with_context(**action["context"])
            .create({"result": result, "note": note})
        )
        wizard.action_record()
        return wizard

    def post_error(self, bill, user=None):
        with self.assertRaises(UserError) as caught:
            self.post_bill(bill, user)
        return caught.exception.args[0]


@tagged("post_install_l10n", "post_install", "-at_install")
class TestBill(BillCommon):
    def test_01_bill_of_b01(self):
        """Test 1, the bill."""
        action, readings = self.upload_files([self.file("B01")])
        reading = readings
        bill = reading.bill_id
        self.assertEqual(action["res_model"], "account.move")
        self.assertEqual(action.get("res_id"), bill.id)
        self.assertEqual(bill.move_type, "in_invoice")
        self.assertEqual(bill.state, "draft")
        self.assertEqual(bill.journal_id, self.bills_journal)
        self.assertEqual(bill.partner_id, self.supplier)
        self.assertEqual(bill.ref, "B0100000123")
        self.assertEqual(bill.l10n_do_dgii_fiscal_number, "B0100000123")
        self.assertEqual(bill.invoice_date, date(2027, 1, 15))
        self.assertEqual(
            self.lines(bill),
            [
                ("Gravado al 18 % – B0100000123", 2500.0, self.tax_18_purch),
                ("Exento – B0100000123", 1000.0, self.tax_0_purch),
            ],
        )
        self.assertEqual(bill.amount_untaxed, 3500.0)
        self.assertEqual(bill.amount_tax, 450.0)
        self.assertEqual(bill.amount_total, 3950.0)
        self.assertEqual(bill.message_main_attachment_id.name, "b01.pdf")
        self.assertEqual(reading.state, "to_review")
        self.assertEqual(reading.bill_id, bill)
        self.assertEqual(bill.l10n_do_bill_reading_id, reading)
        self.assertFalse(
            {
                code
                for code, check in self.open_checks(reading).items()
                if check.severity in ("error", "warning")
            }
        )
        # Only the read bill exists in the journal: no Community empty draft.
        self.assertEqual(self.journal_moves(), bill)
        # Services (the company default) have no product.
        self.assertFalse(bill.invoice_line_ids.product_id)

    def test_r45_no_own_document_type(self):
        """R45, R46.3: the draft a person reviews can be saved on the form.
        The supplier issued the document, so the bill uses none of the
        company's own document types (like a received e-CF's bill), and
        the form does not ask for one."""
        self.assertTrue(self.bills_journal.l10n_latam_use_documents)
        _reading, bill = self.upload("B01")
        self.assertFalse(bill.l10n_latam_use_documents)
        self.assertFalse(bill.l10n_latam_document_type_id)
        with Form(self.as_user(bill)) as form:
            form.invoice_date_due = date(2027, 2, 14)
        self.assertEqual(bill.invoice_date_due, date(2027, 2, 14))

    def test_r41_goods_and_due_date(self):
        """R41: goods lines get the receiver's goods product; R40: a read due
        date is the bill's due date."""
        self.company.l10n_do_bill_purchase_kind = "goods"
        reading, bill = self.upload_lines(
            [
                "Suministros Ficticios SRL",
                "RNC: 199009029",
                "NCF: B0100000123",
                "Fecha: 15/01/2027",
                "Fecha límite de pago: 14/02/2027",
                "RNC Cliente: 199009012",
                "Gravado 18%: 1,000.00",
                "ITBIS 18%: 180.00",
                "Total a pagar: 1,180.00",
            ]
        )
        product = self.env.ref("l10n_do_ecf_receiver.product_goods_received")
        self.assertEqual(bill.invoice_line_ids.product_id, product)
        self.assertEqual(bill.invoice_line_ids.name, "Gravado al 18 % – B0100000123")
        self.assertEqual(bill.invoice_date_due, date(2027, 2, 14))
        self.assertEqual(bill.amount_total, 1180.0)
        self.assertEqual(reading.state, "to_review")

    def test_05_wrong_check_digit(self):
        """Test 5."""
        reading, bill = self.upload("B01-DIGIT")
        checks = self.open_checks(reading)
        self.assertEqual(checks["rnc_check_digit"].severity, "warning")
        self.assertEqual(
            checks["rnc_check_digit"].message,
            f"El RNC o cédula {WRONG_DIGIT_RNC} tiene el dígito verificador "
            "incorrecto.",
        )
        self.assertEqual(checks["supplier_not_found"].severity, "error")
        self.assertFalse(bill.partner_id)
        value = self.values(reading)["supplier_rnc"]
        self.as_user(value).write({"edit_value": SUPPLIER_RNC})
        checks = self.open_checks(reading)
        self.assertNotIn("rnc_check_digit", checks)
        self.assertNotIn("supplier_not_found", checks)
        self.assertEqual(bill.partner_id, self.supplier)
        self.assertEqual(value.state, "edited")
        self.assertEqual(value.source, "user")

    def test_r40_supplier_ambiguous_and_create(self):
        """R40: several commercial entities → no partner and
        supplier_ambiguous; an unknown RNC → "Create supplier from document"
        creates the partner and sets it."""
        twin = self.env["res.partner"].create(
            {"name": "Suministros Ficticios (copia)", "vat": SUPPLIER_RNC}
        )
        reading, bill = self.upload("B01")
        self.assertFalse(bill.partner_id)
        self.assertIn("supplier_ambiguous", self.open_checks(reading))
        self.as_user(bill).write({"partner_id": twin.id})
        self.assertNotIn("supplier_ambiguous", self.open_checks(reading))

        reading, bill = self.upload("B01-LISTED")
        self.assertIn("supplier_not_found", self.open_checks(reading))
        self.as_user(bill).action_l10n_do_bill_create_supplier()
        partner = bill.partner_id
        self.assertEqual(partner.name, "Proveedora Listada SRL")
        self.assertEqual(partner.vat, UNKNOWN_RNC)
        self.assertEqual(partner.country_id, self.env.ref("base.do"))
        self.assertNotIn("supplier_not_found", self.open_checks(reading))

    def test_06_buyer_other_and_own_document(self):
        """Test 6."""
        reading, _bill = self.upload("B01-BUYER")
        self.assertEqual(self.current(reading)["supplier_rnc"][0], SUPPLIER_RNC)
        check = self.open_checks(reading)["buyer_other"]
        self.assertEqual(check.severity, "error")
        self.assertEqual(
            check.message,
            "El documento está dirigido al RNC 199009037, no a esta empresa.",
        )
        before = self.journal_moves()
        action, reading = self.upload_files([self.file("OWN")])
        self.assertEqual(reading.state, "refused")
        self.assertEqual(reading.reason_code, "own_document")
        self.assertFalse(reading.bill_id)
        self.assertEqual(self.journal_moves(), before)
        self.assertEqual(action["res_model"], "l10n_do_bill.reading")

    def test_07_credit_note(self):
        """Test 7."""
        reading, refund = self.upload("B04")
        self.assertIn("reference_not_found", self.open_checks(reading))
        self.assertEqual(refund.move_type, "in_refund")
        # One bill per document (R56): the first note goes before the same
        # file is read again.
        refund.unlink()
        original = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.supplier.id,
                "journal_id": self.bills_journal.id,
                "invoice_date": "2027-01-15",
                "ref": "B0100000123",
                "l10n_do_dgii_fiscal_number": "B0100000123",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Servicios",
                            "price_unit": 500.0,
                            "tax_ids": [Command.set(self.tax_18_purch.ids)],
                        }
                    )
                ],
            }
        )
        original.action_post()
        reading, refund = self.upload("B04")
        self.assertEqual(refund.move_type, "in_refund")
        self.assertEqual(refund.l10n_do_dgii_fiscal_number, "B0400000007")
        self.assertEqual(refund.l10n_do_dgii_modified_fiscal_number, "B0100000123")
        self.assertEqual(refund.reversed_entry_id, original)
        self.assertEqual(
            self.lines(refund),
            [("Gravado al 18 % – B0400000007", 500.0, self.tax_18_purch)],
        )
        self.assertEqual(refund.amount_tax, 90.0)
        self.assertEqual(refund.amount_total, 590.0)
        self.assertNotIn("reference_not_found", self.open_checks(reading))

    def test_11_two_rates(self):
        """Test 11."""
        reading, bill = self.upload("B01-MIXED")
        current = self.current(reading)
        self.assertEqual(current["taxable_18"][0], "1000.00")
        self.assertEqual(current["itbis_18"][0], "180.00")
        self.assertEqual(current["taxable_16"][0], "500.00")
        self.assertEqual(current["itbis_16"][0], "80.00")
        self.assertEqual(current["total"][0], "1760.00")
        self.assertEqual(
            [(line[1], line[2]) for line in self.lines(bill)],
            [(1000.0, self.tax_18_purch), (500.0, self.tax_16_purch)],
        )
        self.assertEqual(bill.amount_total, 1760.0)
        self.assertFalse(
            [c for c in self.open_checks(reading).values() if c.severity != "info"]
        )
        # B01-16 has the same supplier and NCF (R56: one bill per document).
        bill.unlink()
        reading, bill = self.upload("B01-16")
        self.assertEqual(
            [(line[1], line[2]) for line in self.lines(bill)],
            [(1000.0, self.tax_16_purch)],
        )
        self.assertEqual(
            self.values(reading)["taxable_16"].detail,
            "Calculado: 160.00 = 16 % de 1,000.00",
        )

    def test_12_consumer_invoice(self):
        """Test 12."""
        reading, bill = self.upload("B02")
        self.assertEqual(
            self.lines(bill),
            [("Gravado al 18 % – B0200000456", 1000.0, self.env["account.tax"])],
        )
        checks = self.open_checks(reading)
        self.assertEqual(checks["setting_needed"].severity, "error")
        self.assertIn("Facturas de consumo", checks["setting_needed"].message)
        activity_type = self.env.ref("mail.mail_activity_data_todo")

        def activities():
            return self.env["mail.activity"].search(
                [
                    ("user_id", "=", self.marta.id),
                    ("activity_type_id", "=", activity_type.id),
                    ("summary", "=", "Elegir la configuración de lectura de facturas"),
                ]
            )

        self.assertEqual(len(activities()), 1)
        # Another consumer invoice (another NCF: the same one would be the
        # same document, R56).
        self.upload_lines(self.b02_lines("B0200000457"))
        self.assertEqual(len(activities()), 1)

        self.set_s1("cost")
        cost = self.cost_tax("tax_18_serv_cost")
        self.assertEqual(bill.invoice_line_ids.tax_ids, cost)
        self.assertEqual(bill.amount_total, 1180.0)
        self.assertIn(
            "Se aplicó la configuración «Facturas de consumo (B02 y tipo 32)» a "
            "este borrador.",
            self.notes(bill),
        )
        checks = self.open_checks(reading)
        self.assertNotIn("setting_needed", checks)
        self.assertNotIn("bill_differs", checks)

        self.set_s1("credit")
        reading, bill = self.upload_lines(self.b02_lines("B0200000458"))
        self.assertEqual(bill.invoice_line_ids.tax_ids, self.tax_18_purch)

        self.set_s1("refuse")
        reading, bill = self.upload_lines(self.b02_lines("B0200000459"))
        self.assertEqual(reading.state, "refused")
        self.assertEqual(reading.reason_code, "consumer_refused")
        self.assertFalse(bill)

    def b02_lines(self, number):
        return [
            line.replace("B0200000456", number) for line in self.fixture_lines("B02")
        ]

    def test_13_nothing_to_read_is_hand_typed(self):
        """Test 13, posting: a bill with nothing read is a hand-typed bill;
        posting it needs no confirmation."""
        reading, bill = self.upload("SCAN")
        self.assertEqual(reading.state, "nothing_read")
        self.assertFalse(bill.l10n_do_bill_is_read)
        bill.write(
            {
                "partner_id": self.supplier.id,
                "invoice_date": "2027-01-15",
                "invoice_line_ids": [
                    Command.create({"name": "Servicios", "price_unit": 100.0})
                ],
            }
        )
        self.post_bill(bill)
        self.assertEqual(bill.state, "posted")

    def test_r44_tax_breakdown_missing(self):
        """R41, R44: only a total → one line without tax and the error
        tax_breakdown_missing for a Dominican fiscal number; info
        no_tax_breakdown otherwise."""
        reading, bill = self.upload("NO-RNC")
        self.assertEqual(
            self.lines(bill),
            [("Total del documento – B0100000125", 100.0, self.env["account.tax"])],
        )
        checks = self.open_checks(reading)
        self.assertEqual(checks["tax_breakdown_missing"].severity, "error")
        self.assertEqual(checks["rnc_missing"].severity, "error")
        self.assertNotIn("fiscal_number_missing", checks)
        reading, bill = self.upload_lines(
            ["Foreign Supplier Inc.", "Invoice 17", "Total: US$ 100.00"],
            name="foreign.pdf",
        )
        checks = self.open_checks(reading)
        self.assertEqual(checks["no_tax_breakdown"].severity, "info")
        self.assertEqual(checks["fiscal_number_missing"].severity, "warning")
        self.assertEqual(self.lines(bill)[0][0], "Total del documento – foreign.pdf")

    def test_r44_other_checks(self):
        """R44: fiscal_number_invalid, type_from_buyer, buyer_missing,
        date_missing, date_future, tip_present, other_taxes_present,
        currency_unknown."""
        reading, _bill = self.upload_lines(
            [
                "Suministros Ficticios SRL",
                "RNC: 199009029",
                "NCF: B1600000001",
                "Fecha: 25/01/2027",
                "Gravado 18%: 100.00",
                "ITBIS 18%: 18.00",
                "Propina legal: 10.00",
                "ISC: 5.00",
                "Total: 133.00",
            ]
        )
        checks = self.open_checks(reading)
        self.assertEqual(
            checks["fiscal_number_invalid"].message,
            "B1600000001 no es un NCF ni un e-NCF válido para compras.",
        )
        self.assertEqual(
            checks["date_future"].message,
            "La fecha de emisión 25/01/2027 es posterior a hoy.",
        )
        self.assertEqual(
            checks["tip_present"].message,
            "El documento tiene una propina legal de 10.00; agréguela con el "
            "impuesto de propina legal.",
        )
        self.assertIn("other_taxes_present", checks)
        self.assertNotIn("total_mismatch", checks)
        reading, _bill = self.upload_lines(
            [
                "Suministros Ficticios SRL",
                "RNC: 199009029",
                "NCF: B1100000001",
                "Total: US$ 100.00",
            ]
        )
        type_checks = self.open_checks(reading)
        self.assertIn("type_from_buyer", type_checks)
        self.assertIn("date_missing", type_checks)
        reading, _bill = self.upload_lines(
            [
                "Suministros Ficticios SRL",
                "RNC: 199009029",
                "NCF: B0100000126",
                "Fecha: 15/01/2027",
                "Total: 118.00",
            ]
        )
        self.assertIn("buyer_missing", self.open_checks(reading))
        usd = self.env.ref("base.USD")
        self.assertEqual("currency_unknown" in type_checks, not usd.active)

    def test_r39_email_and_odd(self):
        """R39, R40: ODD's supplier is matched by the layout-free text too."""
        reading, bill = self.upload("ODD")
        self.assertEqual(bill.partner_id, self.odd_supplier)
        self.assertEqual(self.current(reading)["supplier_rnc"][0], ODD_RNC)
