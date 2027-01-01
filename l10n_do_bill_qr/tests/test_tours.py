# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Browser tour (b) of specs/l10n_do_bill_pdf_text.md (HttpCase)."""

from datetime import date
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from .test_intake import QrCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestQrTour(QrCommon, HttpCase):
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

    def test_tour_b_qr_values_and_dgii_link(self):
        """Tour (b), test 19's journey (R33, R36, R37): Luis opens the bill read
        from E31-QR, sees the QR values and the xml_missing banner line, and
        opens the DGII dialog with its link.

        The file is uploaded on the server, through the journal's upload entry
        point: a tour cannot choose a file in the browser."""
        reading, bill = self.upload_qr("e31-qr.pdf")
        self.assertEqual(self.values(reading)["security_code"].source, "qr")
        self.luis.password = self.luis.login
        self.start_tour(
            f"/odoo/action-account.action_move_in_invoice_type/{bill.id}",
            "l10n_do_bill_qr_read_bill_tour",
            login=self.luis.login,
        )
