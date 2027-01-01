"""Browser tours of the spec (HttpCase)."""

from datetime import date
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .test_bill import BillCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestTours(BillCommon, HttpCase):
    # The browser talks to the test server through a socket.
    block_network = False
    # A frozen clock stops the browser test's own waits; only the module's
    # "today" is set to the acceptance tests' date (2027-01-20).
    frozen_now = None

    def setUp(self):
        super().setUp()
        Reading = type(self.env["l10n_do_bill.reading"])
        self.startPatcher(
            patch.object(Reading, "_l10n_do_bill_today", lambda self: date(2027, 1, 20))
        )

    def test_tour_a_read_confirm_post(self):
        """Tour (a), tests 1, 4 and 2 as one journey (R36, R44, R45, R46, R47,
        R49): Luis opens the bill read from B01-ITBIS, sees the values with
        their sources and the two errors in Spanish, fixes the ITBIS at 18 %
        and the total, confirms, records a valid DGII check and posts.

        The file is uploaded on the server, through the journal's upload
        entry point: a tour cannot choose a file in the browser."""
        self.set_setting("l10n_do_bill_p3_check_record", "required")
        reading, bill = self.upload("B01-ITBIS")
        self.assertIn("itbis_mismatch", self.open_checks(reading))
        self.luis.password = self.luis.login
        self.start_tour(
            f"/odoo/action-account.action_move_in_invoice_type/{bill.id}",
            "l10n_do_bill_pdf_text_read_bill_tour",
            login=self.luis.login,
        )
        self.env.invalidate_all()
        self.assertEqual(bill.state, "posted")
        self.assertEqual(reading.state, "confirmed")
        self.assertEqual(bill.amount_tax, 450.0)
        self.assertEqual(bill.amount_total, 3950.0)
        check = bill.l10n_do_bill_dgii_check_ids
        self.assertEqual(check.result, "valid")
        self.assertEqual(check.user_id, self.luis)
        values = self.values(reading)
        self.assertEqual(values["itbis_18"].state, "edited")
        self.assertEqual(values["total"].value, "3950.00")
        self.assertEqual(values["supplier_rnc"].state, "confirmed")

    def test_tour_settings(self):
        """R43, R50, R54 on the settings screen: Marta reads the note and the
        rules, chooses P3 and sees her name next to it; the history keeps it."""
        self.marta.password = self.marta.login
        self.start_tour(
            "/odoo/action-l10n_do_bill_pdf_text.action_l10n_do_bill_settings",
            "l10n_do_bill_pdf_text_settings_tour",
            login=self.marta.login,
        )
        self.assertEqual(self.company.l10n_do_bill_p3_check_record, "required")
        log = self.env["l10n_do_bill.setting_log"].search(
            [("company_id", "=", self.company.id), ("setting", "=", "p3_check_record")]
        )
        self.assertEqual(log.user_id, self.marta)
        self.assertEqual(log.new_value, "required")
