from odoo.tests import HttpCase, tagged

from odoo.addons.l10n_do_ecf_receiver.tests import fixtures

from . import import_fixtures as imp
from .common import F31_NAME, P31_NAME, ImportCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestImportJourney(ImportCommon, HttpCase):
    """Acceptance tests 2 and 10 as one browser journey (standards/testing.md):
    upload on the vendor bills, see the import with its Spanish reason, open
    the bill, see the PDF preview and the banner."""

    # The side preview of the bill needs a wide screen.
    browser_size = "1920x1080"

    def setUp(self):
        super().setUp()
        self.luis.write({"password": "luis.cuentas", "lang": "es_DO"})
        other_buyer = imp.with_values(
            imp.f31("E310000000102"),
            Encabezado__Comprador__RNCComprador=fixtures.UNKNOWN_RNC,
        )
        self.env["ir.attachment"].with_user(self.luis).create(
            [
                {"name": name, "raw": data, "description": "tour"}
                for name, data in (
                    (F31_NAME, self.f31()),
                    (P31_NAME, self.pdf),
                    ("otro-comprador.xml", self.ecf(other_buyer)),
                )
            ]
        )

    def test_import_journey(self):
        self.start_tour(
            "/odoo/action-account.action_move_in_invoice_type",
            "l10n_do_ecf_receiver_import_tour",
            login="luis.cuentas",
        )
        self.env.invalidate_all()
        record = self.received_record()
        self.assertEqual(record.receipt_state, "imported")
        bill = record.bill_id
        self.assertEqual(bill.message_main_attachment_id.name, P31_NAME)
        batch = self.Batch.search([], order="id desc", limit=1)
        self.assertEqual(batch.user_id, self.luis)
        states = {line.name: line.state for line in batch.line_ids}
        self.assertEqual(
            states,
            {
                F31_NAME: "imported",
                P31_NAME: "imported",
                "otro-comprador.xml": "refused",
            },
        )
