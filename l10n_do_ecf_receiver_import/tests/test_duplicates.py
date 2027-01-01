import hashlib
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.sql_db import db_connect
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.l10n_do_ecf_receiver.tests import fixtures

from . import import_fixtures as imp
from .common import F31_NAME, P31_NAME, ImportCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestDuplicates(ImportCommon):
    """Acceptance tests 7, 8, 9, 21 and 22."""

    def test_07_already_received(self):
        """R19.1: a file the reception service received: no new record or bill;
        the PDF goes to the existing bill once; "Create bill" after the bill
        was deleted."""
        data = self.f31()
        existing = self.bill_of(data)
        bill = existing.bill_id
        self.assertTrue(bill)
        records = self.env["l10n_do_ecf.received"].search_count([])
        moves = self.env["account.move"].search_count([])
        action, batch = self.upload([(F31_NAME, data), (P31_NAME, self.pdf)])
        self.opened_batch(action, batch)
        line = self.lines(batch)[0]
        self.assertEqual(line.state, "already_received")
        self.assertEqual(line.bill_id, bill)
        self.assertEqual(line.received_id, existing)
        self.assertEqual(self.env["l10n_do_ecf.received"].search_count([]), records)
        self.assertEqual(self.env["account.move"].search_count([]), moves)
        pdfs = self.attachments_of(bill).filtered(lambda a: a.name == P31_NAME)
        self.assertEqual(len(pdfs), 1)
        self.upload([(F31_NAME, data), (P31_NAME, self.pdf)])
        pdfs = self.attachments_of(bill).filtered(lambda a: a.name == P31_NAME)
        self.assertEqual(len(pdfs), 1, "R19.1: not attached a second time")
        bill.unlink()
        _action, batch = self.upload([(F31_NAME, data)])
        line = batch.line_ids
        self.assertEqual(line.state, "already_received")
        self.assertTrue(line.can_create_bill)
        line.with_user(self.luis).action_create_bill()
        self.assertTrue(existing.bill_id)
        self.assertEqual(line.bill_id, existing.bill_id)

    def test_08a_same_file_twice(self):
        """R17 step 7: the same file twice in one upload: one bill."""
        data = self.f31()
        _action, batch = self.upload([(F31_NAME, data), ("copia.xml", data)])
        first, second = self.lines(batch)
        self.assertEqual(first.state, "imported")
        self.assertEqual(second.state, "repeated")
        self.assertEqual(second.first_line_id, first)
        self.assertEqual(len(self.received_record()), 1)

    def test_08b_other_file_same_encf(self):
        """R19.4: a different file with the same e-NCF after an import."""
        self.upload([(F31_NAME, self.f31())])
        values = imp.f31()
        values["DetallesItems"]["Item"][1]["PrecioUnitarioItem"] = "1001.00"
        values["DetallesItems"]["Item"][1]["MontoItem"] = "1001.00"
        values["Encabezado"]["Totales"].update(
            MontoExento="1001.00", MontoTotal="3951.00"
        )
        _action, batch = self.upload([(F31_NAME, self.ecf(values))])
        line = batch.line_ids
        self.assertEqual(
            (line.state, line.reason_code), ("refused", "duplicate_other_file")
        )
        self.assertEqual(line.received_id.receipt_state, "imported")

    def test_08c_waiting_receipt(self):
        """R19.2: the same file is unanswered at the reception service."""
        data = self.f31()
        certificate = self.company.l10n_do_ecf_certificate_id
        end = certificate.date_end
        self._set_certificate_end(fields.Datetime.now() - timedelta(days=1))
        self.receive(data)
        self._set_certificate_end(end)
        self.assertEqual(self.received_record().receipt_state, "unanswered")
        _action, batch = self.upload([(F31_NAME, data)])
        self.assertEqual(batch.line_ids.reason_code, "waiting_receipt")

    def _set_certificate_end(self, moment):
        self.env.cr.execute(
            "UPDATE certificate_certificate SET date_end = %s WHERE id = %s",
            (moment, self.company.l10n_do_ecf_certificate_id.id),
        )
        self.env.invalidate_all()

    def test_08d_refused_before(self):
        """R19.3: the reception service refused these bytes (code 2)."""
        data = self.f31().replace(b"3950.00</MontoTotal>", b"3951.00</MontoTotal>")
        self.receive(data)
        self.assertEqual(self.received_record().reason_code, "2")
        _action, batch = self.upload([(F31_NAME, data)])
        line = batch.line_ids
        self.assertEqual(line.reason_code, "refused_before")
        self.assertIn("digital signature error", line.reason_message)

    # ------------------------------------------------------------------
    # 9: bills entered by hand
    # ------------------------------------------------------------------

    def _typed_bill(self, exempt=1000.0, post=False):
        bill = (
            self.env["account.move"]
            .with_user(self.luis)
            .create(
                {
                    "move_type": "in_invoice",
                    "journal_id": self.bills_journal.id,
                    "partner_id": self.supplier.id,
                    "invoice_date": "2026-11-10",
                    "l10n_do_dgii_fiscal_number": fixtures.F31_ENCF,
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "name": "Resma de papel",
                                "price_unit": 2500.0,
                                "tax_ids": [Command.set(self.tax_18_purch.ids)],
                            }
                        ),
                        Command.create(
                            {
                                "name": "Mantenimiento",
                                "price_unit": exempt,
                                "tax_ids": [Command.set(self.tax_0_purch.ids)],
                            }
                        ),
                    ],
                }
            )
        )
        if post:
            bill.sudo().action_post()
        return bill

    def test_09_hand_typed(self):
        """R21: refused, then "Link to the existing bill": one record whose bill
        is the typed bill; XML attached; lines unchanged; DGII checked; the
        fiscal number becomes read-only."""
        bill = self._typed_bill()
        self.assertEqual(bill.l10n_do_dgii_fiscal_number, fixtures.F31_ENCF)
        lines_before = bill.invoice_line_ids.read(["name", "price_unit", "tax_ids"])
        data = self.f31()
        _action, batch = self.upload([(F31_NAME, data)])
        line = batch.line_ids
        self.assertEqual(
            (line.state, line.reason_code), ("refused", "duplicate_manual_bill")
        )
        self.assertEqual(line.existing_bill_ids, bill)
        self.assertIn(bill.display_name, line.reason_message)
        self.assertFalse(self.received_record())
        self.assertTrue(line.can_link)
        line.with_user(self.luis).action_link_existing_bill()
        record = self.received_record()
        self.assertEqual(len(record), 1)
        self.assertEqual(record.receipt_state, "imported")
        self.assertEqual(record.bill_id, bill)
        self.assertEqual(bill.l10n_do_ecf_rcv_received_id, record)
        self.assertIn(data, [a.raw for a in self.attachments_of(bill)])
        self.assertEqual(
            bill.invoice_line_ids.read(["name", "price_unit", "tax_ids"]), lines_before
        )
        self.assertNotIn("totals_mismatch", record.reason_ids.mapped("code"))
        self.assertEqual(self.fake.count("received_status"), 1)
        self.assertEqual(record.dgii_state, "accepted")
        self.assertEqual(line.state, "imported")
        with self.assertRaises(UserError):
            bill.l10n_do_dgii_fiscal_number = "E310000000999"

    def test_09b_hand_typed_mismatch(self):
        """R21.3: the totals check lists every figure that differs."""
        bill = self._typed_bill(exempt=1010.0)
        _action, batch = self.upload([(F31_NAME, self.f31())])
        batch.line_ids.with_user(self.luis).action_link_existing_bill()
        reason = bill.l10n_do_ecf_rcv_received_id.reason_ids.filtered(
            lambda r: r.code == "totals_mismatch"
        )
        self.assertIn("MontoExento (bill 1010.00, document 1000.00)", reason.message)
        self.assertIn("MontoTotal (bill 3960.00, document 3950.00)", reason.message)
        self.assertTrue(bill.l10n_do_ecf_rcv_needs_review)

    def test_09c_hand_typed_posted(self):
        """R21.4: on a posted bill the reasons are recorded; it stays posted."""
        bill = self._typed_bill(exempt=1010.0, post=True)
        self.assertEqual(bill.state, "posted")
        _action, batch = self.upload([(F31_NAME, self.f31())])
        batch.line_ids.with_user(self.luis).action_link_existing_bill()
        self.assertEqual(bill.state, "posted")
        self.assertIn(
            "totals_mismatch",
            bill.l10n_do_ecf_rcv_received_id.reason_ids.mapped("code"),
        )

    # ------------------------------------------------------------------
    # 21, 22
    # ------------------------------------------------------------------

    def test_21_delivery_after_import(self):
        """R26: the same file through the reception service gets its ARECF; the
        imported record becomes received, keeps its channel and its bill."""
        data = self.f31()
        action, _batch = self.upload([(F31_NAME, data)])
        bill = self.bills_of(action)
        result = self.receive(data)
        self.assertEqual(result["status"], 200)
        self.assertArecf(result["body"], "0")
        record = self.received_record()
        self.assertEqual(len(record), 1)
        self.assertEqual(record.receipt_state, "received")
        self.assertEqual(record.l10n_do_ecf_imp_channel, "upload")
        self.assertTrue(record.arecf_attachment_id)
        self.assertEqual(record.bill_id, bill)
        self.assertEqual(record.dgii_state, "accepted")
        self.run_cron()
        self.assertEqual(
            self.env["account.move"].search_count(
                [("l10n_do_ecf_rcv_received_id", "!=", False)]
            ),
            1,
        )
        values = imp.f31()
        values["DetallesItems"]["Item"][1]["PrecioUnitarioItem"] = "1001.00"
        values["DetallesItems"]["Item"][1]["MontoItem"] = "1001.00"
        values["Encabezado"]["Totales"].update(
            MontoExento="1001.00", MontoTotal="3951.00"
        )
        result = self.receive(self.ecf(values))
        self.assertArecf(result["body"], "1", "3")

    def test_21b_service_duplicate_of_import(self):
        """R26.2: another file with the key of an imported record is code 3
        even before any delivery of the first file."""
        self.upload([(F31_NAME, self.f31())])
        result = self.receive(self.f31(c14n_transform=True))
        self.assertArecf(result["body"], "1", "3")

    def _lock_key(self):
        key = (
            f"l10n_do_ecf_receiver|{self.company.id}|ecf|"
            f"{fixtures.SUPPLIER_RNC}|{fixtures.F31_ENCF}"
        )
        return int.from_bytes(
            hashlib.sha256(key.encode()).digest()[:8], "big", signed=True
        )

    def test_22_race(self):
        """R20: an import waits for the receiver's per-document lock that another
        transaction holds; once it is released the import goes on, and a second
        import then finds the first record (already_received)."""
        data = self.f31()
        other = db_connect(self.env.cr.dbname).cursor()
        try:
            other.execute("SELECT pg_advisory_lock(%s)", (self._lock_key(),))
            self.env.cr.execute("SET LOCAL lock_timeout = '300ms'")
            with mute_logger(
                "odoo.sql_db",
                "odoo.addons.l10n_do_ecf_receiver_import.models.l10n_do_ecf_import_line",
            ):
                _action, batch = self.upload([(F31_NAME, data)])
            line = batch.line_ids
            self.assertEqual(line.state, "failed", "R20: blocked by the lock")
            self.assertFalse(self.received_record())
            other.execute("SELECT pg_advisory_unlock(%s)", (self._lock_key(),))
        finally:
            other.close()
        self.env.cr.execute("SET LOCAL lock_timeout = 0")
        line.with_user(self.luis).action_retry()
        self.assertEqual(line.state, "imported")
        _action, batch2 = self.upload([(F31_NAME, data)])
        self.assertEqual(batch2.line_ids.state, "already_received")
        self.assertEqual(len(self.received_record()), 1)
        self.assertEqual(
            self.env["account.move"].search_count(
                [("l10n_do_ecf_rcv_received_id", "!=", False)]
            ),
            1,
        )
