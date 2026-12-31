# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Survey V2 (H3), issue #298: the browser side of the form editor and of the
public form."""

from odoo.tests import tagged

from .common import PublicFormCase


@tagged("post_install", "-at_install")
class TestTours(PublicFormCase):
    def test_editor_then_visitor(self):
        """H3: the editor turns the contact form into a ticket form that offers
        public teams only; a visitor, not signed in, sends it."""
        self.start_tour(
            self.env["website"].get_client_action_url("/contactus"),
            "website_helpdesk_mgmt_editor",
            login="admin",
        )
        self.start_tour("/contactus", "website_helpdesk_mgmt_visitor")
        ticket = self._tickets()
        self.assertEqual(len(ticket), 1)
        self.assertEqual(ticket.name, "Impresora no imprime")
        self.assertEqual(ticket.partner_name, "Ana Ficticia")
        self.assertEqual(ticket.team_id, self.public_team)
        self.assertIn("La impresora de la oficina no imprime.", ticket.description)
