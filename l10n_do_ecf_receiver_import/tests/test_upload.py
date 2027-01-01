import hashlib

from odoo.tests import tagged

from odoo.addons.l10n_do_ecf_receiver.tests import fixtures

from . import import_fixtures as imp
from .common import F31_NAME, P31_NAME, ImportCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestUpload(ImportCommon):
    """Acceptance tests 1-4, 19 and 25: uploads on the vendor bills."""

    def test_01_upload_one_ecf(self):
        """R6, R12, R13, R22-R24, R28, R31: one draft bill, exactly the receiver's
        bill, one imported record, DGII asked once, no ARECF."""
        data = self.f31()
        action, batch = self.upload([(F31_NAME, data)])
        bill = self.bills_of(action)
        self.assertEqual(len(bill), 1)
        self.assertEqual(action.get("view_mode"), "form")
        self.assertEqual(bill.state, "draft")
        self.assertEqual(bill.move_type, "in_invoice")
        self.assertEqual(bill.journal_id, self.bills_journal)
        self.assertEqual(bill.partner_id, self.supplier)
        self.assertEqual(bill.ref, fixtures.F31_ENCF)
        self.assertEqual(str(bill.invoice_date), "2026-11-10")
        line1, line2 = self.product_lines(bill).sorted("sequence")
        self.assertEqual((line1.name, line1.quantity), ("Resma de papel", 10))
        self.assertAlmostEqual(line1.price_unit, 250.0)
        self.assertEqual(line1.tax_ids, self.tax_18_purch)
        self.assertEqual((line2.name, line2.quantity), ("Mantenimiento", 1))
        self.assertEqual(line2.tax_ids, self.tax_0_purch)
        self.assertAlmostEqual(bill.amount_untaxed, 3500.0)
        self.assertAlmostEqual(bill.amount_tax, 450.0)
        self.assertAlmostEqual(bill.amount_total, 3950.0)
        self.assertEqual(bill.l10n_do_dgii_fiscal_number, fixtures.F31_ENCF)
        record = self.received_record()
        self.assertEqual(len(record), 1)
        self.assertEqual(record.receipt_state, "imported")
        self.assertEqual(record.l10n_do_ecf_imp_channel, "upload")
        self.assertEqual(record.l10n_do_ecf_imp_user_id, self.luis)
        self.assertFalse(record.client_ip)
        self.assertEqual(record.dgii_state, "accepted")
        self.assertEqual(self.fake.count("received_status"), 1)
        self.assertFalse(record.arecf_attachment_id)
        self.assertEqual(record.filename, F31_NAME)
        self.assertEqual(
            record.xml_sha256, hashlib.sha256(data).hexdigest(), "R22: exact bytes"
        )
        self.assertEqual(self.attachment_bytes(record.xml_attachment_id), data)
        self.assertEqual(record.bill_id, bill)
        notes = bill.message_ids.mapped("body")
        self.assertTrue(
            any("Imported from" in n and "Luis Cuentas" in n for n in notes), notes
        )
        self.assertIn("no receipt (ARECF) was sent", bill.l10n_do_ecf_imp_banner)
        self.assertEqual(self.states(batch), ["imported"])
        self.assertEqual(batch.line_ids.received_id, record)
        self.assertEqual(batch.line_ids.bill_id, bill)
        # R52: nothing was sent to DGII's reception or to anyone else.
        self.assertEqual(self.fake.received, [])

    def test_02_xml_and_pdf(self):
        """R11, R31: the PDF is paired by name, by e-NCF and as the only pair;
        it becomes the bill's main attachment; no other draft exists."""
        for index, pdf_name in enumerate(
            (P31_NAME, f"factura-{fixtures.F31_ENCF}.pdf", "scan.pdf")
        ):
            encf = f"E3100000001{index + 1:02d}"
            data = self.f31(encf)
            # Rule 2 names the e-NCF of the file of this round.
            name = pdf_name.replace(fixtures.F31_ENCF, encf)
            moves_before = self.env["account.move"].search_count([])
            action, batch = self.upload(
                [(f"{fixtures.SUPPLIER_RNC}{encf}.xml", data), (name, self.pdf)]
            )
            bill = self.bills_of(action)
            self.assertEqual(len(bill), 1, name)
            self.assertEqual(
                self.env["account.move"].search_count([]), moves_before + 1
            )
            attachments = self.attachments_of(bill)
            self.assertEqual(
                sorted(attachments.mapped("name")),
                sorted([name, f"{fixtures.SUPPLIER_RNC}{encf}.xml"]),
            )
            self.assertIn(data, [a.raw for a in attachments], "byte-identical XML")
            self.assertEqual(
                bill.message_main_attachment_id.mimetype, "application/pdf"
            )
            self.assertEqual(self.states(batch), ["imported", "imported"])
            xml_line, pdf_line = self.lines(batch)
            self.assertEqual(xml_line.paired_line_id, pdf_line)

    def test_02b_unpaired_pdf(self):
        """R11: two e-CF and scan.pdf: the PDF goes to Community (its own empty
        draft with the PDF), line passed_on."""
        action, batch = self.upload(
            [
                (F31_NAME, self.f31()),
                ("199009029E310000000102.xml", self.f31("E310000000102")),
                ("scan.pdf", self.pdf),
            ]
        )
        bills = self.bills_of(action)
        self.assertEqual(len(bills), 3)
        self.assertEqual(self.states(batch), ["imported", "imported", "passed_on"])
        draft = self.lines(batch)[2].bill_id
        self.assertTrue(draft)
        self.assertFalse(draft.invoice_line_ids)
        self.assertFalse(draft.l10n_do_ecf_rcv_received_id)
        self.assertIn("scan.pdf", self.attachments_of(draft).mapped("name"))
        self.assertIn(draft, bills)

    def test_02c_pdf_with_embedded_ecf(self):
        """R11: a PDF with an e-CF embedded in it is paired with that e-CF."""
        data = self.f31()
        pdf = imp.pdf_with_embedded(F31_NAME, data)
        action, batch = self.upload([("factura.pdf", pdf)])
        bill = self.bills_of(action)
        self.assertEqual(len(bill), 1)
        self.assertEqual(
            bill.l10n_do_ecf_rcv_received_id.xml_sha256,
            hashlib.sha256(data).hexdigest(),
        )
        self.assertEqual(bill.message_main_attachment_id.name, "factura.pdf")
        pdf_line, xml_line = self.lines(batch)
        self.assertEqual(xml_line.container_name, "factura.pdf")
        self.assertEqual((pdf_line.state, xml_line.state), ("imported", "imported"))

    def test_03_mixed_upload(self):
        """R9, R10, R13: other XML goes to Community; the action lists the three
        drafts. A DGII document that is not an invoice makes no draft."""
        action, batch = self.upload(
            [
                (F31_NAME, self.f31()),
                ("199009029E310000000102.xml", self.f31("E310000000102")),
                ("otro.xml", imp.OTHER_XML),
            ]
        )
        bills = self.bills_of(action)
        self.assertEqual(len(bills), 3)
        other = self.lines(batch)[2]
        self.assertEqual(other.state, "passed_on")
        self.assertEqual(other.kind, "other_xml")
        self.assertFalse(other.bill_id.invoice_line_ids)
        self.assertIn("otro.xml", self.attachments_of(other.bill_id).mapped("name"))
        moves = self.env["account.move"].search_count([])
        acecf = (
            b'<?xml version="1.0" encoding="utf-8"?>'
            b"<ACECF><DetalleAprobacionComercial/></ACECF>"
        )
        action, batch = self.upload([("aprobacion.xml", acecf)])
        self.assertEqual(self.env["account.move"].search_count([]), moves)
        self.opened_batch(action, batch)
        line = batch.line_ids
        self.assertEqual(
            (line.state, line.reason_code), ("refused", "dgii_other_document")
        )
        self.assertEqual(
            self.es(line).reason_message,
            "Es un documento de la DGII (ACECF), no una factura.",
        )

    def test_04_zip(self):
        """R8, R30: a ZIP of three e-CF, their PDF and a text file."""
        archive = imp.make_zip(
            [
                (F31_NAME, self.f31()),
                ("199009029E310000000102.xml", self.f31("E310000000102")),
                ("199009029E310000000103.xml", self.f31("E310000000103")),
                (P31_NAME, self.pdf),
                ("nota.txt", b"Notas ficticias"),
            ]
        )
        action, batch = self.upload([("lote.zip", archive)])
        bills = self.bills_of(action)
        self.assertEqual(len(bills), 3)
        self.assertEqual(
            self.states(batch),
            ["imported", "imported", "imported", "imported", "ignored"],
        )
        f31_bill = self.lines(batch)[0].bill_id
        self.assertIn(P31_NAME, self.attachments_of(f31_bill).mapped("name"))
        self.assertIn("lote.zip", self.attachments_of(batch).mapped("name"))
        self.assertTrue(
            all(line.container_name == "lote.zip" for line in batch.line_ids)
        )

    def test_19_autopost(self):
        """R16: auto-post on and the supplier "always": the bill stays a draft
        with the note autopost_skipped; the upload does not raise."""
        self.company.autopost_bills = True
        self.supplier.autopost_bills = "always"
        action, _batch = self.upload([(F31_NAME, self.f31())])
        bill = self.bills_of(action)
        self.assertEqual(bill.state, "draft")
        self.assertTrue(
            any(
                "Automatic posting was skipped" in body
                for body in bill.message_ids.mapped("body")
            )
        )

    def test_25_import_off(self):
        """R5: switch off: Community's behaviour, no batch, no record."""
        self.company.l10n_do_ecf_imp_enabled = False
        action, batch = self.upload([(F31_NAME, self.f31())])
        self.assertFalse(batch)
        bill = self.bills_of(action)
        self.assertEqual(len(bill), 1)
        self.assertFalse(bill.invoice_line_ids)
        self.assertIn(F31_NAME, self.attachments_of(bill).mapped("name"))
        self.assertFalse(self.received_record())
        self.assertFalse(bill.l10n_do_ecf_rcv_received_id)
