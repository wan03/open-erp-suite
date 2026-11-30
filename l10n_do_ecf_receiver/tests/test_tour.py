from unittest.mock import patch

from odoo.tests import HttpCase, tagged
from odoo.tests.test_cursor import TestCursor

from . import fixtures
from .common import ReceiverCommon
from .fake_services import SUPPLIER_HOST


@tagged("post_install_l10n", "post_install", "-at_install")
class TestReceivedJourney(ReceiverCommon, HttpCase):
    """Acceptance tests 13, 24 and 25 as one browser journey (standards/testing.md):
    open Received e-CF, open the bill, see the review banner, mark it as
    reviewed, approve commercially, see the approval states."""

    def setUp(self):
        super().setUp()
        # A real commit runs the post-commit callbacks, where the module sends the
        # commercial decision; TestCursor drops them. Run the module's own
        # callbacks after the simulated commit, as a commit would.
        commit = TestCursor.commit

        def commit_and_run_postcommit(cursor):
            callbacks = [
                callback
                for callback in cursor.postcommit._funcs
                if getattr(callback, "l10n_do_ecf_send", False)
            ]
            commit(cursor)
            for callback in callbacks:
                callback()

        self.startPatcher(patch.object(TestCursor, "commit", commit_and_run_postcommit))
        url = f"https://{SUPPLIER_HOST}"
        self.fake.directory[fixtures.SUPPLIER_RNC] = (
            200,
            [{"urlRecepcion": url, "urlAceptacion": url, "urlOpcional": None}],
        )
        values = fixtures.f31()
        values["Encabezado"]["Totales"]["TotalITBISRetenido"] = "135.00"
        self.record = self.bill_of(self.signed(values))
        self.record.sudo().write(
            {"dgii_state": "accepted", "dgii_next_check_at": False}
        )

    def test_received_journey(self):
        """R33, R48, R53-R56 through the user interface."""
        self.start_tour(
            "/odoo/action-l10n_do_ecf_receiver.action_l10n_do_ecf_received",
            "l10n_do_ecf_receiver_tour",
            login=self.env.user.login,
        )
        self.env.invalidate_all()
        self.assertFalse(self.record.bill_id.l10n_do_ecf_rcv_needs_review)
        self.assertEqual(self.record.approval_decision, "approved")
        self.assertEqual(self.record.supplier_state, "sent")
        self.assertEqual(self.record.dgii_approval_state, "registered")
