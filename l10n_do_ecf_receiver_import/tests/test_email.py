from odoo.tests import tagged

from . import import_fixtures as imp
from .common import F31_NAME, P31_NAME, ImportCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestEmail(ImportCommon):
    """Acceptance tests 5, 6 and 23: e-mails to the purchase journal's alias."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.setup_alias()
        cls.ana.lang = "es_DO"

    def test_05_email(self):
        """R7, R14, R44: queued in the mail transaction, no DGII call; the
        scheduled action builds the F31 bill into the e-mail draft."""
        batch = self.deliver([(F31_NAME, self.f31()), (P31_NAME, self.pdf)])
        self.assertEqual(batch.channel, "email")
        self.assertEqual(self.states(batch), ["queued", "queued"])
        self.assertEqual(batch.sender, imp.SUPPLIER_EMAIL)
        self.assertEqual(batch.subject, "Factura noviembre")
        draft = batch.email_move_id
        self.assertTrue(draft)
        self.assertEqual(self.fake.count("received_status"), 0, "R14.1")
        self.assertFalse(self.received_record())
        self.run_import_cron()
        bill = self.lines(batch)[0].bill_id
        self.assertEqual(bill, draft, "R14.3: the e-mail draft is the bill")
        self.assertEqual(bill.partner_id, self.supplier)
        self.assertEqual(len(self.product_lines(bill)), 2)
        self.assertTrue(bill.message_ids.filtered(lambda m: m.message_type == "email"))
        self.assertTrue(
            any("Received by e-mail from" in b for b in bill.message_ids.mapped("body"))
        )
        names = self.attachments_of(bill).mapped("name")
        self.assertIn(P31_NAME, names)
        self.assertIn(F31_NAME, names)
        self.assertEqual(bill.message_main_attachment_id.name, P31_NAME)
        self.assertFalse(bill.l10n_do_ecf_imp_sender_warning)
        record = bill.l10n_do_ecf_rcv_received_id
        self.assertEqual(record.l10n_do_ecf_imp_channel, "email")
        self.assertEqual(record.l10n_do_ecf_imp_sender, imp.SUPPLIER_EMAIL)
        self.assertEqual(self.states(batch), ["imported", "imported"])

    def test_05b_unknown_sender(self):
        """R44: the sender is neither trusted nor used; the banner names it and
        posting is not blocked by it."""
        batch = self.deliver(
            [(F31_NAME, self.f31())], sender="alguien@otro.example"
        )
        self.run_import_cron()
        bill = self.lines(batch)[0].bill_id
        self.assertEqual(bill.partner_id, self.supplier)
        self.assertIn("alguien@otro.example", bill.l10n_do_ecf_imp_sender_warning)
        self.assertFalse(bill.l10n_do_ecf_rcv_needs_review)
        self.assertEqual(bill.l10n_do_ecf_rcv_dgii_state, "accepted")
        bill.action_post()
        self.assertEqual(bill.state, "posted")

    def test_06_only_refused(self):
        """R14.4, R14.5: an e-mail whose only e-CF is refused leaves no bill;
        the batch keeps the message and the file; Ana gets an activity."""
        altered = self.f31().replace(b"3950.00</MontoTotal>", b"3951.00</MontoTotal>")
        moves = self.env["account.move"].search_count([])
        batch = self.deliver([(F31_NAME, altered)])
        draft = batch.email_move_id
        self.assertTrue(draft)
        self.run_import_cron()
        self.assertFalse(draft.exists(), "R14.4: the empty e-mail draft is deleted")
        self.assertEqual(self.env["account.move"].search_count([]), moves)
        line = batch.line_ids
        self.assertEqual((line.state, line.reason_code), ("refused", "signature"))
        self.assertTrue(batch.message_ids.filtered(lambda m: m.message_type == "email"))
        self.assertIn(F31_NAME, self.attachments_of(batch).mapped("name"))
        activity = batch.activity_ids
        self.assertEqual(activity.user_id, self.ana)
        self.assertEqual(activity.summary, "Revisar importación de e-CF")

    def test_06b_only_other_xml(self):
        """R5, R14.2: an e-mail with only otro.xml keeps Community's draft."""
        batches = self.Batch.sudo().search_count([])
        moves = self.env["account.move"].search_count([])
        self.deliver([("otro.xml", imp.OTHER_XML)])
        self.run_import_cron()
        self.assertEqual(self.Batch.sudo().search_count([]), batches)
        self.assertEqual(self.env["account.move"].search_count([]), moves + 1)

    def test_06c_ecf_and_community_file(self):
        """R14.2: when the e-mail also has a file for Community import,
        Community keeps the e-mail draft and the e-CF gets a new draft."""
        batch = self.deliver([(F31_NAME, self.f31()), ("otro.xml", imp.OTHER_XML)])
        draft = batch.email_move_id
        self.run_import_cron()
        bill = self.lines(batch)[0].bill_id
        self.assertTrue(bill)
        self.assertNotEqual(bill, draft)
        self.assertTrue(draft.exists())
        self.assertIn("otro.xml", self.attachments_of(draft).mapped("name"))
        self.assertEqual(self.lines(batch)[1].state, "passed_on")
        self.assertEqual(self.lines(batch)[1].bill_id, draft)

    def test_23_daily_limit(self):
        """R43: limit 3; the fourth e-CF of the e-mail is refused daily_limit
        and not read; an upload the same day does not count."""
        self.company.l10n_do_ecf_imp_daily_limit = 3
        files = [
            (f"199009029E3100000001{n:02d}.xml", self.f31(f"E3100000001{n:02d}"))
            for n in range(1, 5)
        ]
        batch = self.deliver(files)
        line4 = self.lines(batch)[3]
        self.assertEqual((line4.state, line4.reason_code), ("refused", "daily_limit"))
        self.assertFalse(line4.encf, "its content is not read")
        self.assertIn("(3)", line4.reason_message)
        self.run_import_cron()
        self.assertEqual(self.states(batch)[:3], ["imported"] * 3)
        self.assertEqual(len(self.lines(batch)[:3].bill_id), 3)
        self.assertTrue(batch.activity_ids, "R43: the activity of R14.5")
        _action, upload = self.upload(
            [("199009029E310000000105.xml", self.f31("E310000000105"))]
        )
        self.assertEqual(self.states(upload), ["imported"])
