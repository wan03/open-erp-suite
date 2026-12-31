# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from types import SimpleNamespace

from odoo.tests import HttpCase

LIMIT_PARAM = "website_helpdesk_mgmt.max_tickets_per_hour"


class PublicFormCase(HttpCase):
    """Made-up teams and categories: one of each open to the public form, one
    of each internal."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env["website"].get_current_website()
        cls.company = cls.website.company_id
        Team = cls.env["helpdesk.ticket.team"]
        cls.public_team = Team.create(
            {
                "name": "Soporte Público",
                "company_id": cls.company.id,
                "show_in_website_form": True,
            }
        )
        cls.internal_team = Team.create(
            {"name": "Equipo Interno Ficticio", "company_id": cls.company.id}
        )
        Category = cls.env["helpdesk.ticket.category"]
        cls.public_category = Category.create(
            {"name": "Facturación Ficticia", "company_id": cls.company.id}
        )
        cls.internal_category = Category.create(
            {
                "name": "Categoría Interna",
                "company_id": cls.company.id,
                "show_in_portal": False,
            }
        )
        cls.env["ir.config_parameter"].sudo().set_param(LIMIT_PARAM, "5")

    def _form_data(self, **extra):
        data = {
            "partner_name": "Ana Ficticia",
            "partner_email": "ana.ficticia@example.com",
            "name": "Impresora no imprime",
            "description": "La impresora de la oficina no imprime.",
        }
        data.update(extra)
        return data

    def _post_form(self, **extra):
        return self.url_open(
            "/website/form/helpdesk.ticket", data=self._form_data(**extra)
        )

    def _tickets(self):
        return self.env["helpdesk.ticket"].search(
            [("partner_email", "=", "ana.ficticia@example.com")]
        )

    def _fake_request(self, website=None, address="192.0.2.10"):
        return SimpleNamespace(
            website=website or self.website,
            httprequest=SimpleNamespace(remote_addr=address),
        )
