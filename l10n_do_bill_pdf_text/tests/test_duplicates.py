"""Duplicates: the document key, the lock, the outcomes at intake and the late
detection (spec section K, R55-R60), and acceptance tests 14, 15 and 30."""

import hashlib

import psycopg2
from psycopg2 import errors

from odoo import Command
from odoo.exceptions import UserError
from odoo.sql_db import db_connect
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models.l10n_do_bill_document_key import lock_number, touch_key
from .common import SUPPLIER_RNC, WRONG_DIGIT_RNC
from .fixtures import make_fixtures
from .test_bill import BillCommon


class DuplicateCommon(BillCommon):
    def typed_bill(self, number, exempt=1000.0, partner=None, post=True, **values):
        """A bill a person typed: taxable 2,500.00 at 18 % and `exempt`."""
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": (partner or self.supplier).id,
                "journal_id": self.bills_journal.id,
                "invoice_date": "2027-01-15",
                "l10n_do_dgii_fiscal_number": number,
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
                **values,
            }
        )
        if post:
            bill.action_post()
        return bill

    @staticmethod
    def es(records):
        """Names as a Spanish reader sees them."""
        return ", ".join(records.with_context(lang="es_DO").mapped("display_name"))

    def bill_files(self, bill):
        return (
            self.env["ir.attachment"]
            .sudo()
            .search([("res_model", "=", "account.move"), ("res_id", "=", bill.id)])
        )


@tagged("post_install_l10n", "post_install", "-at_install")
class TestDuplicates(DuplicateCommon):
    def test_14_same_file_and_booked_document(self):
        """Test 14, R56.1, R56.3, R12.1."""
        action, readings = self.upload_files([self.file("B01"), self.file("B01")])
        first, second = readings
        self.assertEqual(first.state, "to_review")
        self.assertEqual(second.state, "repeated")
        self.assertEqual(second.earlier_reading_id, first)
        self.assertEqual(second.earlier_bill_id, first.bill_id)
        self.assertFalse(second.bill_id)
        self.assertEqual(self.journal_moves(), first.bill_id, "one bill")
        self.assertEqual(action["res_id"], first.bill_id.id)

        typed = self.typed_bill("b01-00000124")
        self.assertEqual(typed.l10n_do_dgii_fiscal_number, "B0100000124")
        moves_before = self.journal_moves()
        action, readings = self.upload_files([self.file("B01-124")])
        reading = readings
        self.assertEqual(reading.state, "attached")
        self.assertFalse(reading.bill_id)
        self.assertEqual(reading.existing_bill_ids, typed)
        self.assertEqual(self.journal_moves(), moves_before, "no new bill")
        self.assertIn(
            self.fx["B01-124"], self.bill_files(typed).mapped("raw"), "file attached"
        )
        self.assertEqual(action["res_model"], "account.move")
        self.assertEqual(action["res_id"], typed.id, "the upload opens the typed bill")
        self.assertFalse(
            [note for note in self.notes(typed) if "sus montos difieren" in note]
        )
        self.assertEqual(typed.amount_total, 3950.0)

    def test_14_attached_differs(self):
        """Test 14, R56.3: the amounts of the typed bill differ; a note lists
        them; the same file is attached only once."""
        typed = self.typed_bill("B0100000124", exempt=1010.0)
        self.assertEqual(typed.amount_total, 3960.0)
        reading, _bill = self.upload_lines(
            self.fixture_lines("B01-124"), name="b01-124.pdf"
        )
        self.assertEqual(reading.state, "attached")
        notes = [note for note in self.notes(typed) if "sus montos difieren" in note]
        self.assertEqual(len(notes), 1)
        self.assertIn("Se adjuntó b01-124.pdf a esta factura", notes[0])
        self.assertIn("Total: factura 3,960.00, documento 3,950.00", notes[0])
        count = len(self.bill_files(typed))
        _action, again = self.upload_files(
            [("otra-copia.pdf", reading.sudo().attachment_id.raw)]
        )
        self.assertEqual(again.state, "repeated")
        self.assertEqual(len(self.bill_files(typed)), count, "attached once")

    def test_15_several_and_number_only(self):
        """Test 15, R56.4, R60."""
        drafts = self.typed_bill("B0100000124", post=False) | self.typed_bill(
            "B0100000124", post=False
        )
        cancelled = self.typed_bill("B0100000124", post=False)
        cancelled.button_cancel()
        _action, reading = self.upload_files([self.file("B01-124")])
        self.assertEqual(reading.state, "refused")
        self.assertEqual(reading.reason_code, "duplicate_several")
        self.assertEqual(reading.existing_bill_ids, drafts)
        self.assertEqual(
            self.as_user(reading).reason_message,
            "Varias facturas ya tienen el comprobante B0100000124 de este "
            f"proveedor: {self.es(drafts)}",
        )
        self.assertFalse(reading.bill_id)

        other = self.typed_bill("B0100000125", partner=self.odd_supplier)
        reading, bill = self.upload("NO-RNC")
        self.assertEqual(reading.state, "to_review")
        self.assertTrue(bill)
        check = self.open_checks(reading)["possible_duplicate"]
        self.assertEqual(check.severity, "warning")
        self.assertEqual(
            check.message,
            f"Otras facturas tienen el comprobante B0100000125: {self.es(other)}",
        )

    def test_58_corrected_rnc_matches_a_booked_bill(self):
        """R58: a person corrects the RNC and the key now matches a booked
        bill: error duplicate_found; "Attach to the existing bill and discard
        this draft" keeps one bill."""
        typed = self.typed_bill("B0100000123")
        reading, draft = self.upload("B01-DIGIT")
        self.assertEqual(reading.state, "to_review", "the RNC read is another one")
        self.assertNotIn("duplicate_found", self.open_checks(reading))
        self.values(reading)["supplier_rnc"].edit_value = SUPPLIER_RNC
        check = self.open_checks(reading)["duplicate_found"]
        self.assertEqual(check.severity, "error")
        self.assertEqual(
            check.message, f"Este documento ya está registrado: {self.es(typed)}"
        )
        with self.assertRaises(UserError):
            self.confirm(draft)
        self.as_user(draft).action_l10n_do_bill_attach_existing()
        self.assertFalse(draft.exists(), "the draft is deleted")
        self.assertEqual(reading.state, "discarded")
        self.assertEqual(reading.existing_bill_ids, typed)
        self.assertIn(self.fx["B01-DIGIT"], self.bill_files(typed).mapped("raw"))

    def test_58_corrected_rnc_matches_a_read_draft(self):
        """R58, R59: the corrected key is held by another read draft: no
        second holder (the index is never hit), error duplicate_found listing
        that draft, and the correction back frees it."""
        first, first_bill = self.upload("B01")
        self.assertEqual(
            (first.key_rnc, first.key_fiscal), (SUPPLIER_RNC, "B0100000123")
        )
        second, second_bill = self.upload("B01-DIGIT")
        self.assertEqual(second.key_rnc, WRONG_DIGIT_RNC)
        self.values(second)["supplier_rnc"].edit_value = SUPPLIER_RNC
        self.assertFalse(second.key_rnc, "the key stays with the first reading")
        check = self.open_checks(second)["duplicate_found"]
        self.assertIn(self.es(first_bill), check.message)
        self.assertNotIn("duplicate_found", self.open_checks(first))
        self.values(second)["supplier_rnc"].edit_value = WRONG_DIGIT_RNC
        self.assertNotIn("duplicate_found", self.open_checks(second))
        self.assertEqual(second.key_rnc, WRONG_DIGIT_RNC)
        self.values(second)["supplier_rnc"].edit_value = SUPPLIER_RNC
        self.as_user(second).action_l10n_do_bill_attach_existing()
        self.assertFalse(second_bill.exists())
        self.assertEqual(second.state, "discarded")
        self.assertEqual(self.journal_moves(), first_bill)

    def test_read_again_keeps_person_values(self):
        """Answer to #318 question 6: "Read again" keeps every value a person
        edited or confirmed, and shows the newly read value beside it; the
        bill stays the reading's own (no duplicate of itself)."""
        reading, bill = self.upload("B01")
        self.values(reading)["invoice_date"].action_confirm()
        self.values(reading)["exempt"].edit_value = "900.00"
        reading.with_user(self.luis).action_read_again()
        self.assertEqual(reading.state, "to_review")
        self.assertEqual(reading.bill_id, bill)
        values = self.values(reading)
        self.assertEqual(
            (values["exempt"].value, values["exempt"].state), ("900.00", "edited")
        )
        self.assertEqual(values["exempt"].alternatives[0]["value"], "1000.00")
        self.assertEqual(values["exempt"].alternatives[0]["source"], "text")
        self.assertEqual(values["invoice_date"].state, "confirmed")
        self.assertEqual(values["total"].state, "suggested")
        self.assertNotIn("duplicate_found", self.open_checks(reading))
        self.assertEqual(self.journal_moves(), bill)

    def test_58_partner_changed_on_the_bill(self):
        """R58: choosing another partner on the bill runs the checks again."""
        self.typed_bill("B0100000999", partner=self.odd_supplier)
        reading, bill = self.upload_lines(
            [
                line.replace("B0100000123", "B0100000999")
                for line in self.fixture_lines("B01")
            ]
        )
        self.assertNotIn("duplicate_found", self.open_checks(reading))
        self.as_user(bill).partner_id = self.odd_supplier
        self.assertIn("duplicate_found", self.open_checks(reading))


@tagged("post_install_l10n", "post_install", "-at_install")
class TestRace(DuplicateCommon):
    """Test 30, R57, R59, R64."""

    def other_cursor(self):
        cursor = db_connect(self.env.cr.dbname).cursor()
        self.addCleanup(cursor.close)
        return cursor

    def test_30_sequential_second_reading_attached(self):
        """Test 30: two files of one new key, one after the other: one bill, the
        other reading is attached."""
        first, bill = self.upload("B01-124")
        lines = [*self.fixture_lines("B01-124"), "Gracias por su compra"]
        second, none = self.upload_lines(lines, name="copia.pdf")
        self.assertEqual(second.state, "attached")
        self.assertFalse(none)
        self.assertEqual(second.existing_bill_ids, bill)
        self.assertEqual(self.journal_moves(), bill)

    def test_30_unique_index(self):
        """R59: a second reading to review with the same key cannot be
        inserted, even by a path that misses the lock."""
        first, _bill = self.upload("B01-124")
        values = {
            "name": "directo.pdf",
            "company_id": self.company.id,
            "channel": "upload",
            "state": "to_review",
            "key_rnc": first.key_rnc,
            "key_fiscal": first.key_fiscal,
        }
        with (
            self.assertRaises(psycopg2.IntegrityError),
            mute_logger("odoo.sql_db"),
            self.env.cr.savepoint(),
        ):
            self.Reading.sudo().create(values)
            self.env.flush_all()
        values["state"] = "attached"
        self.Reading.sudo().create(values)
        self.env.flush_all()

    def _held(self, number):
        """Another transaction holds the advisory lock `number`; this
        transaction waits at most 300 ms for it."""
        other = self.other_cursor()
        other.execute("SELECT pg_advisory_lock(%s)", (number,))
        self.addCleanup(other.execute, "SELECT pg_advisory_unlock(%s)", (number,))
        self.env.cr.execute("SET LOCAL lock_timeout = '300ms'")
        self.addCleanup(self.env.cr.execute, "SET LOCAL lock_timeout = 0")

    def test_57_lock_of_a_series_b_key(self):
        """R57: the key of a B number is locked in this module's namespace,
        around the duplicate checks and the bill's creation; a reading of it
        waits while another transaction holds it."""
        self._held(lock_number(self.company.id, SUPPLIER_RNC, "B0100000124"))
        with (
            self.assertRaises(errors.LockNotAvailable),
            mute_logger("odoo.sql_db", "odoo.addons.l10n_do_bill_pdf_text"),
        ):
            self.upload_files([self.file("B01-124")])
        self.assertFalse(
            self.env["account.move"].search_count(
                [("l10n_do_dgii_fiscal_number", "=", "B0100000124")]
            )
        )

    def test_57_lock_of_an_encf_is_the_receivers(self):
        """R57: for an e-NCF the lock is the receiver's lock of (company,
        environment, supplier RNC, e-NCF), the one the import takes (import
        R20)."""
        key = (
            f"l10n_do_ecf_receiver|{self.company.id}|"
            f"{self.company.l10n_do_ecf_environment}|{SUPPLIER_RNC}|E310000000101"
        )
        number = int.from_bytes(
            hashlib.sha256(key.encode()).digest()[:8], "big", signed=True
        )
        self._held(number)
        with (
            self.assertRaises(errors.LockNotAvailable),
            mute_logger("odoo.sql_db", "odoo.addons.l10n_do_bill_pdf_text"),
        ):
            self.upload_files([self.file("E31")])

    def test_57_stale_snapshot_retries(self):
        """R57 under Odoo's REPEATABLE READ: a transaction whose snapshot is
        older than another's bill for the same key gets a serialization
        failure (which Odoo retries) instead of building a second bill."""
        company_id = self.env.ref("base.main_company").id
        rnc, number = "199000013", "B0199999999"
        first, second = self.other_cursor(), self.other_cursor()
        try:
            first.execute("SELECT 1")  # its snapshot starts here
            touch_key(second, company_id, rnc, number)
            second.commit()
            with (
                self.assertRaises(errors.SerializationFailure),
                mute_logger("odoo.sql_db"),
            ):
                touch_key(first, company_id, rnc, number)
            first.rollback()
            touch_key(first, company_id, rnc, number)
            first.rollback()
        finally:
            second.execute(
                "DELETE FROM l10n_do_bill_document_key WHERE company_id = %s"
                " AND supplier_rnc = %s AND fiscal_number = %s",
                (company_id, rnc, number),
            )
            second.commit()

    def test_30_same_pdf_by_email_and_by_hand(self):
        """R56.1: the same PDF sent by e-mail and uploaded by hand: one bill."""
        data = make_fixtures.text_pdf(self.fixture_lines("B01"))
        self.deliver_mail([("b01.pdf", data)])
        _action, uploaded = self.upload_files([("b01-a-mano.pdf", data)])
        self.assertEqual(uploaded.state, "to_review")
        self.run_reading_cron()
        emailed = self.Reading.sudo().search([("channel", "=", "email")])
        self.assertEqual(emailed.state, "repeated")
        self.assertEqual(emailed.earlier_reading_id, uploaded)
        self.assertEqual(
            self.env["account.move"].search_count(
                [("l10n_do_dgii_fiscal_number", "=", "B0100000123")]
            ),
            1,
        )
