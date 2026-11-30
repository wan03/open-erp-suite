from odoo.tests import HttpCase, tagged

from .common import RncCommon
from .fixtures import L1, csv_zip


@tagged("post_install", "-at_install")
class TestTour(RncCommon, HttpCase):
    def test_at18_partner_tour(self):
        """AT-18 (R54, R55, R57), tour: a new partner gets its name and status
        from the registry."""
        run = self.upload(csv_zip(L1))
        self.assertEqual(run.state, "done", run.message)
        self.start_tour(
            "/odoo/action-base.action_partner_form/new",
            "l10n_do_rnc_registry_partner_tour",
            login="admin",
        )
        partner = self.env["res.partner"].search([("vat", "=", "199000005")])
        self.assertEqual(partner.name, "ALFA PRUEBA SRL")
