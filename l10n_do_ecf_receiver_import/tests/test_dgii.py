import time
from datetime import timedelta
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import F31_NAME, ImportCommon

F31B = "E310000000102"
F31C = "E310000000103"
ALLOWED_OPERATIONS = {"seed", "validate", "received_status"}


@tagged("post_install_l10n", "post_install", "-at_install")
class TestDgii(ImportCommon):
    """Acceptance tests 13, 14 and 15: DGII's status before the bill."""

    def tearDown(self):
        # R27: no DGII service other than the status query (and its login).
        self.assertLessEqual(set(self.fake.operations()), ALLOWED_OPERATIONS)
        super().tearDown()

    def three_files(self):
        return [
            (f"{encf}.xml", self.f31(encf)) for encf in (F31B[:-1] + "1", F31B, F31C)
        ]

    def records(self):
        return self.env["l10n_do_ecf.received"].search([], order="id")

    # ------------------------------------------------------------------
    # 13
    # ------------------------------------------------------------------

    def test_13_dgii_rejected(self):
        """R24, R39: no bill by default; with S3 = flag, a bill that cannot be
        posted, with the receiver's reason and activity."""
        rejected = {"codigo": 2, "estado": "Rechazado", "mensajes": []}
        self.fake.status_default = rejected
        _action, batch = self.upload([(F31_NAME, self.f31())])
        line = batch.line_ids
        self.assertEqual((line.state, line.reason_code), ("refused", "dgii_rejected"))
        self.assertIn("Rechazado", line.reason_message)
        record = self.received_record()
        self.assertEqual(record.dgii_state, "rejected")
        self.assertEqual(record.bill_state, "not_applicable")
        self.assertFalse(record.bill_id)
        self.assertEqual(line.received_id, record)

        wizard = (
            self.env["l10n_do_ecf.import.settings"]
            .with_user(self.marta)
            .create({"dgii_rejected": "flag"})
        )
        wizard.action_save()
        history = self.env["l10n_do_ecf.import.setting_log"].search(
            [("company_id", "=", self.company.id), ("setting", "=", "dgii_rejected")]
        )
        self.assertEqual(len(history), 1)
        self.assertEqual(
            (history.old_value, history.new_value, history.user_id),
            ("no_bill", "flag", self.marta),
        )
        self.assertTrue(history.changed_at)

        _action, batch = self.upload([("b.xml", self.f31(F31B))])
        line = batch.line_ids
        self.assertEqual(line.state, "imported")
        bill = line.bill_id
        self.assertTrue(bill)
        record = line.received_id
        self.assertIn("dgii_rejected", record.reason_ids.mapped("code"))
        self.assertIn(self.ana, bill.activity_ids.user_id | record.activity_ids.user_id)
        with self.assertRaises(UserError):
            bill.with_user(self.luis).action_post()
        self.assertEqual(bill.state, "draft")

    # ------------------------------------------------------------------
    # 14
    # ------------------------------------------------------------------

    def test_14a_timeout_once_per_upload(self):
        """R25, R30: one timed-out call; the rest of the upload does not wait;
        three pending bills checked at received_at + 1 minute."""
        self.fake.timeouts["received_status"] = 1
        start = time.monotonic()
        action, batch = self.upload(self.three_files())
        self.assertLess(time.monotonic() - start, 15)
        self.assertEqual(self.fake.count("received_status"), 1)
        self.assertEqual(self.states(batch), ["imported"] * 3)
        bills = self.bills_of(action)
        self.assertEqual(len(bills), 3)
        records = self.records()
        self.assertEqual(len(records), 3)
        for record in records:
            self.assertEqual(record.dgii_state, "pending")
            self.assertEqual(
                record.dgii_next_check_at, record.received_at + timedelta(minutes=1)
            )
            self.assertTrue(record.bill_id)
        due = max(records.mapped("received_at")) + timedelta(minutes=1)
        with self.frozen(due):
            self.run_cron()
        self.assertEqual(records.mapped("dgii_state"), ["accepted"] * 3)

    def test_14b_ten_second_timeout(self):
        """R30: each HTTP call to DGII during an import has a 10-second
        timeout."""
        timeouts = []
        handler = type(self)._request_handler.__func__

        def spy(cls, s, r, **kw):
            timeouts.append(kw.get("timeout"))
            return handler(cls, s, r, **kw)

        with patch.object(type(self), "_request_handler", classmethod(spy)):
            self.upload([(F31_NAME, self.f31())])
        self.assertTrue(timeouts)
        self.assertEqual(set(timeouts), {10})

    def test_14c_offline(self):
        """R25: DGII offline mode: no call, three pending bills."""
        self.company.l10n_do_ecf_offline = True
        action, batch = self.upload(self.three_files())
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.states(batch), ["imported"] * 3)
        self.assertEqual(len(self.bills_of(action)), 3)
        self.assertEqual(self.records().mapped("dgii_state"), ["pending"] * 3)

    def test_14d_certification(self):
        """R25: certification: no call, not_checkable, bills marked as test."""
        self.company.l10n_do_ecf_environment = "certecf"
        action, batch = self.upload(self.three_files())
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.states(batch), ["imported"] * 3)
        bills = self.bills_of(action)
        self.assertEqual(len(bills), 3)
        self.assertEqual(self.records().mapped("dgii_state"), ["not_checkable"] * 3)
        self.assertTrue(all(bills.mapped("l10n_do_ecf_rcv_test_environment")))

    def test_14e_not_found(self):
        """R24: codigo 0: pending, bill built, DGII's answer kept."""
        self.fake.status_default = {"codigo": 0, "estado": "No encontrado"}
        _action, batch = self.upload([(F31_NAME, self.f31())])
        record = batch.line_ids.received_id
        self.assertEqual(record.dgii_state, "pending")
        self.assertTrue(record.bill_id)
        self.assertIn("No encontrado", record.dgii_last_answer)

    # ------------------------------------------------------------------
    # 15
    # ------------------------------------------------------------------

    def test_15_inline_limit(self):
        """R30: ten inline, two queued; the scheduled action finishes them and
        the uploader gets an inbox notification."""
        files = [
            (f"f{n:02d}.xml", self.f31(f"E3100000002{n:02d}")) for n in range(1, 13)
        ]
        action, batch = self.upload(files)
        self.opened_batch(action, batch)
        self.assertEqual(self.states(batch), ["imported"] * 10 + ["queued"] * 2)
        self.assertEqual(len(self.records()), 12, "R17: steps 1-13 ran for all")
        self.run_import_cron()
        self.assertEqual(self.states(batch), ["imported"] * 12)
        self.assertEqual(len(batch.line_ids.bill_id), 12)
        messages = self.env["mail.message"].search(
            [("notified_partner_ids", "in", self.luis.partner_id.ids)]
        )
        self.assertTrue(
            any(
                f"The e-CF import {batch.name} has finished: 12 imported, 0 refused."
                in body
                for body in messages.mapped("body")
            ),
            messages.mapped("body"),
        )

    def test_15b_time_budget(self):
        """R30: the upload's time budget (system parameter) also queues."""
        self.env["ir.config_parameter"].sudo().set_param(
            "l10n_do_ecf_receiver_import.inline_seconds", "0"
        )
        _action, batch = self.upload(self.three_files())
        self.assertEqual(self.states(batch), ["queued"] * 3)
        self.run_import_cron()
        self.assertEqual(self.states(batch), ["imported"] * 3)
