import io
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import timedelta
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..tools import isolate
from .common import MIB, BillReadingCommon
from .fixtures import make_fixtures

TOOLS = os.path.dirname(isolate.__file__)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestIntake(BillReadingCommon):
    """Section B (intake), section C (isolation and limits), R71 and the
    intake part of acceptance tests 1, 13, 24, 25, 28, 29 and 32."""

    def test_01_upload_takes_the_pdf(self):
        """Test 1 (intake part), R6-R8, R12.1, R39: B01 gives one reading and
        one draft in "Facturas de proveedores"; Community makes no empty draft
        for the file; the upload opens the bill."""
        action, readings = self.upload_files([self.file("B01")])
        self.assertEqual(len(readings), 1)
        reading = readings
        self.assertRecordValues(
            reading,
            [
                {
                    "name": "b01.pdf",
                    "channel": "upload",
                    "user_id": self.luis.id,
                    "company_id": self.company.id,
                    "journal_id": self.bills_journal.id,
                    "kind": "pdf",
                    "size": len(self.fx["B01"]),
                    "state": "to_review",
                }
            ],
        )
        self.assertEqual(len(reading.sha256), 64)
        self.assertTrue(reading.entry_ref)
        bill = reading.bill_id
        self.assertEqual(self.journal_moves(), bill, "no Community empty draft")
        self.assertEqual(bill.move_type, "in_invoice")
        self.assertEqual(bill.state, "draft")
        self.assertEqual(bill.l10n_do_bill_reading_id, reading)
        self.assertEqual(bill.message_main_attachment_id.name, "b01.pdf")
        self.assertEqual(bill.message_main_attachment_id.raw, self.fx["B01"])
        self.assertEqual(reading.attachment_id.raw, self.fx["B01"])
        self.assertEqual(action["res_model"], "account.move")
        self.assertEqual(action["res_id"], bill.id)
        self.assertIn(
            "Leída desde b01.pdf, cargado por Luis Cuentas. Los valores son "
            "sugerencias hasta que una persona los confirme.",
            self.notes(bill),
        )
        self.assertIn("RNC: 1-99-00902-9", reading.sudo().text)

    def test_r6_which_files(self):
        """R6: a PDF is recognised by its bytes, whatever its name; other files
        and PDFs carrying XML go to Community unchanged."""
        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(self.fx["B01"])))
        writer.add_attachment("factura.xml", b"<Invoice><ID>1</ID></Invoice>")
        with_xml = io.BytesIO()
        writer.write(with_xml)
        _action, readings = self.upload_files(
            [
                ("factura.dat", self.fx["B01"]),
                ("notas.txt", b"Factura ficticia"),
                ("con-xml.pdf", with_xml.getvalue()),
            ]
        )
        self.assertEqual(readings.mapped("name"), ["factura.dat"])
        moves = self.journal_moves()
        self.assertEqual(len(moves), 3, "one read bill and two Community drafts")
        community = moves - readings.bill_id
        self.assertFalse(community.l10n_do_bill_reading_id)

    def test_29_switch_off(self):
        """Test 29, R5: switch 1 off, Community's behaviour: one empty draft
        with the PDF; no reading."""
        self.company.l10n_do_bill_enabled = False
        action, readings = self.upload_files([self.file("B01")])
        self.assertFalse(readings)
        bill = self.journal_moves()
        self.assertEqual(len(bill), 1)
        self.assertFalse(bill.invoice_line_ids)
        self.assertEqual(action["res_id"], bill.id)
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", "account.move"), ("res_id", "=", bill.id)]
        )
        self.assertEqual(attachments.mapped("name"), ["b01.pdf"])

    def test_28_upload_needs_invoicing_rights(self):
        """Test 28 (part), R70: a user without account.group_account_invoice
        cannot upload."""
        clerk = self.make_user(
            "Sin Facturas", "sin.facturas", self.groups("base.group_user")
        )
        with self.assertRaises(AccessError):
            self.upload_files([self.file("B01")], user=clerk)
        self.assertFalse(self.Reading.sudo().search([]))

    def test_r9_inline_then_background(self):
        """R9, R12.1: the first inline_files readings are read inline; the rest
        stay queued, the upload opens its readings, the scheduled action reads
        them and the uploader gets readings_done."""
        self.set_param("inline_files", 1)
        action, readings = self.upload_files(
            [self.file("B01"), self.renumbered("B01-MIXED", "B0100000126")]
        )
        self.assertEqual(readings.mapped("state"), ["to_review", "queued"])
        self.assertEqual(action["res_model"], "l10n_do_bill.reading")
        self.assertEqual(self.Reading.sudo().search(action["domain"]), readings)
        self.run_reading_cron()
        self.assertEqual(readings.mapped("state"), ["to_review", "to_review"])
        notification = self.env["mail.message"].search(
            [
                ("partner_ids", "in", self.luis.partner_id.ids),
                ("model", "=", "l10n_do_bill.reading"),
            ]
        )
        self.assertEqual(len(notification), 1)
        self.assertIn(
            "Terminó la lectura de 2 archivos: 2 por revisar, 0 adjuntados, "
            "0 rechazados.",
            notification.preview,
        )

    def test_13_nothing_read(self):
        """Test 13 (reading part), R10, R15, R16: a scan has no text layer; a
        password-protected PDF cannot be opened; neither is a read bill."""
        reading, bill = self.upload("SCAN")
        self.assertEqual(reading.state, "nothing_read")
        self.assertEqual(self.info_codes(reading), ["no_text"])
        self.assertEqual(bill.message_main_attachment_id.name, "scan.pdf")
        self.assertFalse(bill.invoice_line_ids)
        self.assertFalse(bill.l10n_do_bill_is_read)
        reading, bill = self.upload("LOCKED")
        self.assertEqual(reading.state, "nothing_read")
        self.assertEqual(self.info_codes(reading), ["encrypted"])
        self.assertTrue(bill)

    def test_13_too_large_is_never_opened(self):
        """Test 13, R15: a 21 MiB PDF fails with too_large before the child
        process (and so pypdf) runs; an empty draft with the file exists, and
        the upload opens its readings."""
        big = make_fixtures.large_pdf(21 * MIB)
        with patch.object(
            type(self.Reading), "_l10n_do_bill_run_child", autospec=True
        ) as child:
            action, readings = self.upload_files([("grande.pdf", big)])
        child.assert_not_called()
        self.assertEqual(readings.state, "failed")
        self.assertEqual(readings.reason_code, "too_large")
        self.assertEqual(
            readings.with_context(lang="es_DO").reason_message,
            "El archivo supera 20 MiB y no se leyó.",
        )
        self.assertEqual(readings.bill_id.message_main_attachment_id.name, "grande.pdf")
        self.assertEqual(action["res_model"], "l10n_do_bill.reading")

    def test_32_wall_clock_limit(self):
        """Test 32, R14: a child that sleeps beyond its wall-clock limit makes
        the reading failed with too_complex; the other readings of the upload
        continue."""
        self.set_param("child_cpu_seconds", 1)
        real = isolate.child_command
        calls = []

        def command(*args):
            calls.append(args)
            if len(calls) == 1:
                return [sys.executable, "-c", "import time; time.sleep(30)"]
            return real(*args)

        with patch.object(isolate, "child_command", side_effect=command):
            _action, readings = self.upload_files(
                [self.file("B01"), self.file("B01-MIXED")]
            )
        self.assertEqual(readings.mapped("state"), ["failed", "to_review"])
        self.assertEqual(readings[0].reason_code, "too_complex")

    def test_r14_invalid_answers(self):
        """R14: a crash or an invalid answer of the child is unreadable_file."""
        for script in ("print('no json')", "import sys; sys.exit(3)", "print('[1]')"):
            with self.subTest(script=script):
                answer = isolate.run(
                    b"%PDF-", 5, 512, 20, 1000, command=[sys.executable, "-c", script]
                )
                self.assertEqual(answer, {"error": "unreadable_file"})
        answer = isolate.run(b"%PDF-1.4 damaged", 30, 1024, 20, 1000)
        self.assertEqual(answer, {"error": "unreadable_file"})

    def test_r14_child_opens_no_file_and_no_socket(self):
        """R14, R67: once its guard is on, the child cannot open a file (other
        than Python's own modules), a socket or a process."""
        probe = os.path.join(tempfile.mkdtemp(), "probe")
        self.addCleanup(shutil.rmtree, os.path.dirname(probe), True)
        attempts = {
            "file": "open('/etc/hostname').read()",
            "write": f"open({probe!r}, 'w')",
            "socket": "import socket; socket.socket()",
            "process": "import subprocess; subprocess.run(['true'])",
        }
        for name, attempt in attempts.items():
            with self.subTest(name):
                code = (
                    f"import sys; sys.path.insert(0, {TOOLS!r}); import child; "
                    f"child.install_guard(); {attempt}"
                )
                result = subprocess.run(
                    [sys.executable, "-I", "-c", code],
                    capture_output=True,
                    check=False,
                    env={},
                )
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"Refused", result.stderr)
        self.assertFalse(os.path.exists(probe))

    def test_r15_pages_and_text_cut(self):
        """R15: only the first max_pages pages, and at most max_text_chars
        characters, are read; each cut is an info."""
        self.set_param("max_text_chars", 50)
        reading, _bill = self.upload("B01")
        self.assertIn("text_cut", self.info_codes(reading))
        self.assertLessEqual(len(reading.sudo().text.replace("\n", "")), 50)

    def test_24_email_entry(self):
        """Test 24, R9, R12.2: an e-mail's files are read in the background; the
        first reading that needs a bill is built into the e-mail draft, the
        next gets its own draft."""
        moves = self.deliver_mail(
            [self.file("B01"), self.renumbered("B01-MIXED", "B0100000126")]
        )
        self.assertEqual(len(moves), 1, "only the e-mail draft")
        draft = moves
        readings = (
            self.Reading.sudo().search([("email_move_id", "=", draft.id)]).sorted("id")
        )
        self.assertEqual(readings.mapped("state"), ["queued", "queued"])
        self.assertEqual(readings.mapped("channel"), ["email", "email"])
        self.assertEqual(readings.mapped("sender"), [self.supplier.email] * 2)
        self.assertEqual(readings.mapped("subject"), ["Facturas enero"] * 2)
        self.run_reading_cron()
        self.assertEqual(readings.mapped("state"), ["to_review", "to_review"])
        self.assertEqual(readings[0].bill_id, draft)
        self.assertNotEqual(readings[1].bill_id, draft)
        self.assertIn(
            "Leída desde b01.pdf, recibido por correo de ventas@suministros.example "
            "(«Facturas enero»). Los valores son sugerencias hasta que una persona "
            "los confirme.",
            self.notes(draft),
        )
        self.assertTrue(
            any(draft.display_name in note for note in self.notes(readings[1].bill_id))
        )

    def test_25_chatter(self):
        """Test 25, R12.4: a file posted on an empty draft vendor bill is read
        into it; on a bill with lines, Community's reason and nothing read."""
        empty = (
            self.env["account.move"]
            .with_user(self.luis)
            .create({"move_type": "in_invoice", "journal_id": self.bills_journal.id})
        )
        attachment = (
            self.env["ir.attachment"]
            .with_user(self.luis)
            .create(
                {
                    "name": "b01.pdf",
                    "raw": self.fx["B01"],
                    "res_model": "account.move",
                    "res_id": empty.id,
                }
            )
        )
        empty.with_user(self.luis).message_post(
            body="Factura", attachment_ids=attachment.ids, message_type="comment"
        )
        reading = self.Reading.sudo().search([("bill_id", "=", empty.id)])
        self.assertEqual(reading.channel, "chatter")
        self.assertEqual(reading.state, "to_review")
        self.assertEqual(empty.l10n_do_bill_reading_id, reading)
        self.assertEqual(empty.message_main_attachment_id, attachment)
        self.assertIn(
            "Leída desde b01.pdf, publicado por Luis Cuentas. Los valores son "
            "sugerencias hasta que una persona los confirme.",
            self.notes(empty),
        )
        with_lines = (
            self.env["account.move"]
            .with_user(self.luis)
            .create(
                {
                    "move_type": "in_invoice",
                    "journal_id": self.bills_journal.id,
                    "invoice_line_ids": [
                        (0, 0, {"name": "Servicio", "price_unit": 100.0})
                    ],
                }
            )
        )
        attachment = (
            self.env["ir.attachment"]
            .with_user(self.luis)
            .create(
                {
                    "name": "b01-mixed.pdf",
                    "raw": self.fx["B01-MIXED"],
                    "res_model": "account.move",
                    "res_id": with_lines.id,
                }
            )
        )
        with_lines.with_user(self.luis).message_post(
            body="Factura", attachment_ids=attachment.ids, message_type="comment"
        )
        self.assertFalse(self.Reading.sudo().search([("bill_id", "=", with_lines.id)]))
        self.assertTrue(
            any(
                "The invoice already contains lines." in note
                or "La factura ya contiene líneas." in note
                for note in self.notes(with_lines)
            )
        )

    def test_r68_file_names(self):
        """R68: a file name is shown without control characters and cut to
        255 characters."""
        name = "fac\x07tura\x1b" + "x" * 300 + ".pdf"
        _action, readings = self.upload_files([(name, self.fx["B01"])])
        self.assertEqual(readings.name, ("factura" + "x" * 300)[:255])

    def test_r71_kept_and_discarded(self):
        """R71: readings cannot be deleted; deleting a read bill discards its
        reading."""
        reading, bill = self.upload("B01")
        with self.assertRaises(UserError):
            reading.unlink()
        bill.unlink()
        self.assertEqual(reading.state, "discarded")
        self.assertFalse(reading.bill_id)

    def test_32_purge_after_90_days(self):
        """Test 32 (purge), R71: the stored file and the text of a failed
        reading are removed by the scheduled action after 90 days; name, size
        and sha256 stay. A reading to review keeps them."""
        self.set_param("max_file_mib", 1)
        big = make_fixtures.large_pdf(2 * MIB)
        _action, failed = self.upload_files([("grande.pdf", big)])
        kept, _bill = self.upload("B01")
        self.assertEqual(failed.state, "failed")
        old = failed.create_date - timedelta(days=91)
        self.env.cr.execute(
            "UPDATE l10n_do_bill_reading SET create_date = %s WHERE id IN %s",
            (old, tuple((failed | kept).ids)),
        )
        self.env.invalidate_all()
        attachment = failed.attachment_id
        self.run_reading_cron()
        self.assertTrue(failed.content_purged)
        self.assertFalse(failed.attachment_id)
        self.assertFalse(attachment.exists())
        self.assertEqual(failed.name, "grande.pdf")
        self.assertEqual(failed.size, len(big))
        self.assertEqual(len(failed.sha256), 64)
        self.assertFalse(kept.content_purged)
        self.assertTrue(kept.attachment_id)
        self.assertTrue(failed.bill_id.message_main_attachment_id.exists())
