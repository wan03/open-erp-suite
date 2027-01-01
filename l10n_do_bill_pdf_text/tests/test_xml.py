"""When the XML arrives: one bill, and the XML wins (spec section L, R61-R66),
and acceptance tests 16, 17 and 18."""

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import html2plaintext

from odoo.addons.l10n_do_ecf_receiver.tests import fixtures as rcv_fixtures
from odoo.addons.l10n_do_ecf_receiver_import.tests.common import F31_NAME

from .test_dgii import E31_SIGNED
from .test_duplicates import DuplicateCommon

ENCF = "E310000000101"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestXmlWins(DuplicateCommon):
    def receive_f31(self, build=True):
        """F31 delivered to the reception service; with `build`, the receiver's
        scheduled action runs and builds its bill."""
        result = self.receive(self.f31())
        self.assertEqual(result["status"], 200, result.get("internal_reason"))
        if build:
            self.run_cron()
        return self.received_record(ENCF)[:1]

    def xml_moves(self):
        return self.env["account.move"].search(
            [("l10n_do_ecf_rcv_received_id", "!=", False)]
        )

    def rebuilt_notes(self, bill):
        """The notes rebuilt_from_xml of the bill, in full."""
        return [
            html2plaintext(message.body)
            for message in bill.message_ids
            if "se reconstruyó desde el XML" in html2plaintext(message.body or "")
        ]

    def line_names(self, bill):
        return [
            line.name for line in bill.invoice_line_ids.sorted("sequence") if line.name
        ]

    # ------------------------------------------------------------------
    # Test 16: the XML first
    # ------------------------------------------------------------------

    def test_16_xml_first(self):
        """Test 16, R56.2, R61, R64."""
        record = self.receive_f31()
        xml_bill = record.bill_id
        self.assertTrue(xml_bill)
        lines_before = [
            (line.name, line.price_subtotal, line.tax_ids)
            for line in xml_bill.invoice_line_ids
        ]
        total_before = xml_bill.amount_total
        _action, reading = self.upload_files([self.file("E31")])
        self.assertEqual(reading.state, "attached")
        self.assertFalse(reading.bill_id)
        self.assertEqual(reading.received_id, record)
        self.assertEqual(reading.existing_bill_ids, xml_bill)
        self.assertIn(self.fx["E31"], self.bill_files(xml_bill).mapped("raw"))
        self.assertEqual(self.journal_moves(), xml_bill, "no new bill")
        self.assertEqual(
            [
                (line.name, line.price_subtotal, line.tax_ids)
                for line in xml_bill.invoice_line_ids
            ],
            lines_before,
        )
        self.assertEqual(xml_bill.amount_total, total_before)
        self.assertNotIn("pdf_differs_from_xml", self.open_checks(reading))

        _action, reading = self.upload_files([self.file("E31-TEXT3960")])
        self.assertEqual(reading.state, "attached")
        check = self.open_checks(reading)["pdf_differs_from_xml"]
        self.assertEqual(check.severity, "warning")
        message = (
            "El PDF y el XML recibido difieren: Total (PDF 3,960.00; XML 3,950.00). "
            "Se usan los datos del XML."
        )
        self.assertEqual(check.message, message)
        self.assertIn(message, self.notes(xml_bill))
        self.assertEqual(xml_bill.amount_total, total_before)

    def test_16_xml_received_bill_not_built_yet(self):
        """Test 16, R56.2, R61: the PDF is linked to the received record that
        has no bill yet; the receiver's scheduled action then makes it the main
        attachment of the bill."""
        record = self.receive_f31(build=False)
        self.assertFalse(record.bill_id)
        _action, reading = self.upload_files([self.file("E31")])
        self.assertEqual(reading.state, "attached")
        self.assertEqual(reading.received_id, record)
        self.assertEqual(record.l10n_do_bill_attachment_ids, reading.attachment_id)
        self.assertFalse(self.journal_moves())
        self.run_cron()
        bill = record.bill_id
        self.assertTrue(bill)
        self.assertEqual(bill.message_main_attachment_id.raw, self.fx["E31"])
        self.assertEqual(bill.message_main_attachment_id.name, "e31.pdf")
        self.assertEqual(reading.existing_bill_ids, bill)
        self.assertEqual(self.xml_moves(), bill)

    def test_61_security_code_differs(self):
        """R61: the security code printed on the PDF differs from the XML's."""
        record = self.receive_f31()
        reading, _none = self.upload_lines(E31_SIGNED)
        self.assertEqual(reading.state, "attached")
        check = self.open_checks(reading)["security_code_differs"]
        self.assertEqual(check.severity, "warning")
        self.assertEqual(
            check.message,
            f"El código de seguridad del PDF (Xy7+pQ) difiere del del XML "
            f"({record.security_code}).",
        )

    # ------------------------------------------------------------------
    # Test 17: the XML after the PDF, draft
    # ------------------------------------------------------------------

    def _read_and_change(self):
        reading, bill = self.upload("E31")
        self.assertEqual(
            self.line_names(bill),
            ["Gravado al 18 % – E310000000101", "Exento – E310000000101"],
        )
        self.confirm(bill)
        self.assertEqual(reading.state, "confirmed")
        first = bill.invoice_line_ids.sorted("sequence")[0]
        self.as_user(bill).write(
            {"invoice_line_ids": [Command.update(first.id, {"name": "Papel bond"})]}
        )
        self.assertTrue(first.l10n_do_bill_line_changed)
        return reading, bill

    def _assert_rebuilt(self, reading, bill, record):
        self.assertEqual(record.bill_id, bill, "the record's bill is the read bill")
        self.assertEqual(self.xml_moves(), bill, "one bill")
        self.assertEqual(bill.state, "draft")
        names = self.line_names(bill)
        self.assertEqual(len(names), 2)
        self.assertTrue(names[0].startswith("Resma de papel"))
        self.assertTrue(names[1].startswith("Mantenimiento"))
        self.assertEqual(bill.amount_total, 3950.0)
        self.assertEqual(bill.l10n_do_dgii_fiscal_number, ENCF)
        files = self.bill_files(bill)
        self.assertIn(record.filename, files.mapped("name"), "the XML is attached")
        self.assertEqual(bill.message_main_attachment_id.raw, self.fx["E31"])
        self.assertEqual(reading.state, "superseded")
        values = self.values(reading)
        states = {record_.state for record_ in values.values()}
        self.assertEqual(states, {"replaced_by_xml"})
        total = values["total"]
        self.assertEqual((total.value, total.source), ("3950.00", "xml"))
        self.assertEqual(total.detail, f"e-CF recibido {ENCF}")
        self.assertIn("3950.00", [item["value"] for item in total.alternatives or []])
        notes = self.rebuilt_notes(bill)
        self.assertEqual(len(notes), 1)
        self.assertIn(
            f"La factura se reconstruyó desde el XML del e-CF {ENCF}", notes[0]
        )
        self.assertIn("Papel bond", notes[0])
        self.assertFalse(self.open_checks(reading))
        self.assertFalse(bill.l10n_do_bill_is_read)
        # R47: the bill follows the receiver's rules now, not the reading's.
        self.assertFalse(bill.l10n_do_bill_xml_missing)

    def test_17_xml_after_the_pdf_by_the_service(self):
        """Test 17, R62: through the reception service and its scheduled
        action."""
        reading, bill = self._read_and_change()
        record = self.receive_f31()
        self._assert_rebuilt(reading, bill, record)

    def test_17_xml_after_the_pdf_by_the_import(self):
        """Test 17, R62.4: through the import, no duplicate_manual_bill
        refusal; the import line is imported and its bill is the read bill."""
        reading, bill = self._read_and_change()
        self.upload_files([(F31_NAME, self.f31())])
        batch = self.env["l10n_do_ecf.import.batch"].sudo().search([], limit=1)
        line = batch.line_ids.filtered(lambda r: r.kind == "ecf")
        self.assertEqual(line.state, "imported", line.reason_message)
        self.assertEqual(line.bill_id, bill)
        self._assert_rebuilt(reading, bill, line.received_id)

    def test_62_person_values_in_the_note(self):
        """R62.3: a value a person confirmed that differs from the XML is
        listed in the note."""
        reading, bill = self.upload("E31-TEXT3960")
        self.values(reading)["exempt"].edit_value = "1,010.00"
        self.confirm(bill)
        self.receive_f31()
        (note,) = self.rebuilt_notes(bill)
        self.assertIn("Total: 3,960.00 (XML 3,950.00)", note)
        self.assertIn("Exento: 1,010.00 (XML 1,000.00)", note)
        self.assertNotIn("Papel bond", note)

    # ------------------------------------------------------------------
    # Test 18: the XML after the PDF, posted
    # ------------------------------------------------------------------

    def _read_confirm_post(self, exempt=None):
        self.set_setting("l10n_do_bill_p1_printout", "manual_check")
        reading, bill = self.upload("E31")
        if exempt:
            self.values(reading)["exempt"].edit_value = exempt
            self.values(reading)["total"].edit_value = "3,960.00"
        self.confirm(bill)
        self.record_check(bill, "valid")
        self.post_bill(bill)
        self.assertEqual(bill.state, "posted")
        return reading, bill

    def test_18_xml_after_the_pdf_posted(self):
        """Test 18, R63.1."""
        reading, bill = self._read_confirm_post()
        record = self.receive_f31()
        self.assertEqual(record.bill_id, bill)
        self.assertEqual(record.bill_state, "created")
        self.assertEqual(bill.l10n_do_ecf_rcv_received_id, record)
        self.assertEqual(bill.state, "posted")
        self.assertIn(record.filename, self.bill_files(bill).mapped("name"))
        self.assertEqual(self.xml_moves(), bill)
        self.assertEqual(reading.state, "superseded")
        self.assertNotIn(
            "totals_mismatch",
            record.reason_ids.filtered("is_open").mapped("code"),
        )

    def test_18_totals_mismatch_and_rebuild(self):
        """Test 18, R63.2, R63.3: the totals differ: the receiver's review
        reason and activity; "Rebuild from the XML" makes a draft with the
        XML's lines."""
        reading, bill = self._read_confirm_post(exempt="1,010.00")
        self.assertEqual(bill.amount_total, 3960.0)
        record = self.receive_f31()
        self.assertEqual(record.bill_id, bill)
        self.assertEqual(bill.state, "posted")
        self.assertEqual(bill.amount_total, 3960.0, "nothing on the bill changes")
        self.assertIn(
            "totals_mismatch", record.reason_ids.filtered("is_open").mapped("code")
        )
        self.assertTrue(bill.activity_ids.filtered(lambda a: a.user_id == self.ana))
        self.as_user(bill).action_l10n_do_bill_rebuild_from_xml()
        self.assertEqual(bill.state, "draft")
        self.assertEqual(bill.amount_total, 3950.0)
        names = self.line_names(bill)
        self.assertTrue(names[0].startswith("Resma de papel"))
        self.assertNotIn(
            "totals_mismatch", record.reason_ids.filtered("is_open").mapped("code")
        )
        self.assertEqual(
            len(self.bill_files(bill).filtered(lambda a: a.name == record.filename)),
            1,
            "the XML once",
        )
        self.assertEqual(bill.message_main_attachment_id.raw, self.fx["E31"])
        self.assertEqual(self.xml_moves(), bill)

    def test_63_posted_and_paid(self):
        """R63, R64: the XML of a read bill that is posted and paid: linked,
        still posted and paid, no second bill; it cannot be rebuilt while it
        is paid."""
        _reading, bill = self._read_confirm_post()
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=bill.ids
        ).create({})._create_payments()
        self.assertIn(bill.payment_state, ("paid", "in_payment"))
        record = self.receive_f31()
        self.assertEqual(record.bill_id, bill)
        self.assertEqual(bill.state, "posted")
        self.assertIn(bill.payment_state, ("paid", "in_payment"))
        self.assertEqual(self.xml_moves(), bill)
        with self.assertRaises(UserError):
            self.as_user(bill).action_l10n_do_bill_rebuild_from_xml()
        self.assertEqual(bill.state, "posted")

    def test_64_pdf_and_xml_in_one_upload(self):
        """R64: both in one entry: the import pairs them and the PDF is never
        read."""
        _action, readings = self.upload_files(
            [(F31_NAME, self.f31()), ("e31.pdf", self.fx["E31"])]
        )
        self.assertFalse(readings)
        self.assertEqual(len(self.xml_moves()), 1)

    def test_66_receiver_unchanged_without_a_read_bill(self):
        """R66: an XML with no read bill is built by the receiver as before."""
        record = self.receive_f31()
        self.assertTrue(record.bill_id)
        self.assertFalse(record.bill_id.l10n_do_bill_reading_id)
        self.assertEqual(
            record.bill_id.message_main_attachment_id.name, record.filename
        )
        self.assertEqual(rcv_fixtures.F31_ENCF, ENCF)
