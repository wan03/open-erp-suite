from datetime import timedelta
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.l10n_do_ecf_receiver.tests import fixtures
from odoo.addons.l10n_do_ecf_receiver.tests.fake_services import SUPPLIER_HOST

from . import import_fixtures as imp
from .common import F31_NAME, ImportCommon

LINE_LOGGER = "odoo.addons.l10n_do_ecf_receiver_import.models.l10n_do_ecf_import_line"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestBills(ImportCommon):
    """Acceptance tests 18, 20, 26 and 27."""

    def hand_typed(self, number, lines=True):
        values = {
            "move_type": "in_invoice",
            "journal_id": self.bills_journal.id,
            "partner_id": self.supplier.id,
            "invoice_date": "2026-11-01",
            "l10n_do_dgii_fiscal_number": number,
        }
        if lines:
            values["invoice_line_ids"] = [
                Command.create(
                    {
                        "name": "Resma de papel",
                        "price_unit": 3950.0,
                        "tax_ids": [Command.set(self.tax_0_purch.ids)],
                    }
                )
            ]
        return self.env["account.move"].with_user(self.luis).create(values)

    def note(self, type_code, encf, reference):
        return self.ecf(fixtures.note(type_code, encf, reference, "3"))

    # ------------------------------------------------------------------
    # 18: notes
    # ------------------------------------------------------------------

    def test_18a_credit_note(self):
        """R29: a credit note on an imported e-CF reverses its bill."""
        action, _batch = self.upload([(F31_NAME, self.f31())])
        bill = self.bills_of(action)
        _action, batch = self.upload(
            [("nota.xml", self.note("34", "E340000000005", fixtures.F31_ENCF))]
        )
        refund = batch.line_ids.bill_id
        self.assertEqual(batch.line_ids.state, "imported")
        self.assertEqual(refund.move_type, "in_refund")
        self.assertEqual(refund.reversed_entry_id, bill)

    def test_18b_note_on_hand_typed_bill(self):
        """R32: a note on a series-B bill typed by hand."""
        typed = self.hand_typed("B0100000050")
        _action, batch = self.upload(
            [("nota.xml", self.note("34", "E340000000006", "B0100000050"))]
        )
        self.assertEqual(batch.line_ids.state, "imported")
        self.assertEqual(batch.line_ids.bill_id.reversed_entry_id, typed)

    def test_18c_several_hand_typed_bills(self):
        """R32: two candidates: reference_not_found listing both."""
        first = self.hand_typed("B0100000050")
        second = self.hand_typed("B0100000050")
        _action, batch = self.upload(
            [("nota.xml", self.note("34", "E340000000006", "B0100000050"))]
        )
        refund = batch.line_ids.bill_id
        self.assertTrue(refund)
        self.assertFalse(refund.reversed_entry_id)
        reason = batch.line_ids.received_id.reason_ids.filtered(
            lambda r: r.code == "reference_not_found"
        )
        self.assertTrue(reason)
        self.assertIn(first.display_name, reason.message)
        self.assertIn(second.display_name, reason.message)

    def test_18d_debit_note(self):
        """R29: a debit note gets the original as debit origin."""
        action, _batch = self.upload([(F31_NAME, self.f31())])
        bill = self.bills_of(action)
        _action, batch = self.upload(
            [("debito.xml", self.note("33", "E330000000007", fixtures.F31_ENCF))]
        )
        debit = batch.line_ids.bill_id
        self.assertEqual(debit.move_type, "in_invoice")
        self.assertEqual(debit.debit_origin_id, bill)

    def test_18e_type46_without_buyer(self):
        """R18.2"""
        values = imp.with_values(
            imp.f31(),
            Encabezado__IdDoc__TipoeCF="46",
            Encabezado__IdDoc__eNCF="E460000000008",
            Encabezado__Comprador=None,
        )
        _action, batch = self.upload(
            [("exportacion.xml", self.ecf(values, check_xsd=False))]
        )
        line = batch.line_ids
        self.assertEqual((line.state, line.reason_code), ("refused", "buyer_missing"))

    def test_r34_contingency_replacement(self):
        """R34, receiver R46: a replacement of a contingency NCF gets no bill;
        the line ends imported with the receiver's note and no bill link."""
        self.hand_typed("B0100000123")
        values = imp.f31()
        values["InformacionReferencia"] = {
            "NCFModificado": "B0100000123",
            "FechaNCFModificado": "01-11-2026",
            "CodigoModificacion": "4",
        }
        moves = self.env["account.move"].search_count([])
        _action, batch = self.upload([(F31_NAME, self.ecf(values))])
        line = batch.line_ids
        self.assertEqual(line.state, "imported")
        self.assertFalse(line.bill_id)
        record = line.received_id
        self.assertEqual(record.receipt_state, "imported")
        self.assertEqual(record.bill_state, "not_applicable")
        self.assertIn("B0100000123", record.bill_note)
        self.assertEqual(self.env["account.move"].search_count([]), moves)

    # ------------------------------------------------------------------
    # 20: a file posted on a bill
    # ------------------------------------------------------------------

    def post_file(self, bill, name, data):
        attachment = (
            self.env["ir.attachment"]
            .with_user(self.luis)
            .create(
                {
                    "name": name,
                    "raw": data,
                    "res_model": "account.move",
                    "res_id": bill.id,
                }
            )
        )
        bill.with_user(self.luis).message_post(
            body="Factura del proveedor",
            attachment_ids=attachment.ids,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        self.env.invalidate_all()

    def test_20_file_posted_on_bill(self):
        """R15: an empty draft becomes the e-CF's bill; a bill with lines
        gets Community's reason and nothing is built."""
        empty = self.hand_typed(False, lines=False)
        empty.partner_id = False
        self.post_file(empty, F31_NAME, self.f31())
        record = self.received_record()
        self.assertEqual(len(record), 1)
        self.assertEqual(record.bill_id, empty)
        self.assertEqual(record.receipt_state, "imported")
        self.assertEqual(record.l10n_do_ecf_imp_channel, "chatter")
        self.assertEqual(empty.partner_id, self.supplier)
        self.assertEqual(len(self.product_lines(empty)), 2)
        self.assertAlmostEqual(empty.amount_total, 3950.0)
        self.assertEqual(empty.l10n_do_dgii_fiscal_number, fixtures.F31_ENCF)
        self.assertEqual(
            self.env["account.move"].search_count(
                [("l10n_do_ecf_rcv_received_id", "!=", False)]
            ),
            1,
        )

        typed = self.hand_typed("B0100000060")
        self.post_file(typed, "b.xml", self.f31("E310000000102"))
        self.assertFalse(self.received_record("E310000000102"))
        community_reason = typed._reason_cannot_decode_has_invoice_lines()
        self.assertTrue(
            any(
                str(community_reason) in body
                for body in typed.message_ids.mapped("body")
            ),
            typed.message_ids.mapped("body"),
        )
        self.assertEqual(len(self.product_lines(typed)), 1)

    def test_20b_refusal_posted(self):
        """R15: a refusal goes to the bill's chatter."""
        empty = self.hand_typed(False, lines=False)
        data = self.f31().replace(b"3950.00</MontoTotal>", b"3951.00</MontoTotal>")
        self.post_file(empty, F31_NAME, data)
        self.assertFalse(self.received_record())
        self.assertFalse(empty.invoice_line_ids)
        self.assertTrue(
            any(
                "digital signature" in body or "firma digital" in body
                for body in empty.message_ids.mapped("body")
            ),
            empty.message_ids.mapped("body"),
        )

    # ------------------------------------------------------------------
    # 26, 27
    # ------------------------------------------------------------------

    def test_26_isolation_and_retry(self):
        """R46: an error building the second bill fails that line only; the
        error text is for accountants; Retry imports it."""
        Received = type(self.env["l10n_do_ecf.received"])
        build = Received._build_bill

        def broken(record, *args, **kwargs):
            if record.encf == "E310000000102":
                raise ValueError("fallo simulado del constructor")
            return build(record, *args, **kwargs)

        files = [
            (f"{encf}.xml", self.f31(encf))
            for encf in ("E310000000101", "E310000000102", "E310000000103")
        ]
        with (
            patch.object(Received, "_build_bill", broken),
            mute_logger(LINE_LOGGER, "odoo.addons.l10n_do_ecf_receiver.models"),
        ):
            _action, batch = self.upload(files)
        self.assertEqual(self.states(batch), ["imported", "failed", "imported"])
        failed = self.lines(batch)[1]
        self.assertIn(
            "fallo simulado del constructor", failed.with_user(self.marta).error_text
        )
        with self.assertRaises(AccessError):
            failed.with_user(self.luis).read(["error_text"])
        self.assertTrue(failed.with_user(self.luis).can_retry)
        failed.with_user(self.luis).action_retry()
        self.assertEqual(failed.state, "imported")
        self.assertTrue(failed.bill_id)
        self.assertEqual(len(batch.line_ids.bill_id), 3)

    def test_27_purge(self):
        """R51: 91 days after the batch the refused file's content goes; name,
        size, sha256 and reason stay; imported lines keep their file."""
        data = self.f31().replace(b"3950.00</MontoTotal>", b"3951.00</MontoTotal>")
        _action, batch = self.upload(
            [(F31_NAME, data), ("otra.xml", self.f31("E310000000102"))]
        )
        refused, imported = self.lines(batch)
        self.assertEqual(refused.state, "refused")
        attachment = refused.attachment_id
        self.assertTrue(attachment)
        values = (refused.name, refused.size, refused.sha256, refused.reason_code)
        self.env.cr.execute(
            "UPDATE l10n_do_ecf_import_batch SET create_date = %s WHERE id = %s",
            (batch.create_date - timedelta(days=89), batch.id),
        )
        self.env.invalidate_all()
        self.run_import_cron()
        self.assertTrue(refused.attachment_id, "not yet at 89 days")
        self.env.cr.execute(
            "UPDATE l10n_do_ecf_import_batch SET create_date = %s WHERE id = %s",
            (batch.create_date - timedelta(days=2), batch.id),
        )
        self.env.invalidate_all()
        self.run_import_cron()
        self.assertFalse(refused.attachment_id)
        self.assertFalse(attachment.exists())
        self.assertTrue(refused.content_purged)
        self.assertEqual(
            (refused.name, refused.size, refused.sha256, refused.reason_code), values
        )
        self.assertTrue(imported.received_id.xml_attachment_id.exists())


@tagged("post_install_l10n", "post_install", "-at_install")
class TestApprovalAfterImport(ImportCommon):
    """Acceptance test 28: the import sends nothing; the user's later
    commercial approval follows the receiver."""

    expect_approvals = True

    def test_28_approval_after_import(self):
        url = f"https://{SUPPLIER_HOST}"
        self.fake.directory[fixtures.SUPPLIER_RNC] = (
            200,
            [
                {
                    "nombre": "Suministros Ficticios SRL",
                    "urlRecepcion": url,
                    "urlAceptacion": url,
                    "urlOpcional": None,
                }
            ],
        )
        action, _batch = self.upload([(F31_NAME, self.f31())])
        self.run_postcommit()
        self.assertEqual(self.fake.supplier_approvals, [], "R52: nothing before")
        self.assertEqual(self.fake.dgii_approvals, [], "R52: nothing before")
        self.assertEqual(self.fake.count("buyer_approval"), 0)
        self.assertEqual(self.fake.count("dgii_approval"), 0)
        bill = self.bills_of(action)
        record = self.received_record()
        self.assertTrue(record.can_decide)
        bill.with_user(self.ana).action_l10n_do_ecf_rcv_approve()
        self.run_postcommit()
        self.assertEqual(len(self.fake.supplier_approvals), 1)
        self.assertEqual(len(self.fake.dgii_approvals), 1)
        self.assertEqual(record.supplier_state, "sent")
        self.assertEqual(record.dgii_approval_state, "registered")
