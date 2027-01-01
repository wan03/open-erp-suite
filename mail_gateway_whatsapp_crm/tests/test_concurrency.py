# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Two deliveries for the same identity at the same time never make two leads
(issue #286, question 2 of #274), on a gateway whose route is ``sales``."""

from odoo import api
from odoo.tests import TransactionCase, tagged

from odoo.addons.mail_gateway_whatsapp_document.tests.test_concurrency import (
    PHONE,
    RaceMixin,
)


@tagged("post_install", "-at_install")
class TestConcurrency(RaceMixin, TransactionCase):
    PHONE_NUMBER_ID = "100000000000178"

    def _race_gateway_values(self, env):
        team = env["crm.team"].create({"name": "WhatsApp (carrera)"})
        self.team_id = team.id
        return {"whatsapp_route": "sales", "whatsapp_lead_team_id": team.id}

    def _race_cleanup_records(self, env):
        env["crm.lead"].with_context(active_test=False).search(
            [("team_id", "=", self.team_id)]
        ).unlink()
        env["crm.team"].browse(self.team_id).unlink()

    def leads(self):
        """(name, copied texts) of the leads, as committed."""
        with self.registry.cursor() as cr:
            env = api.Environment(cr, api.SUPERUSER_ID, {})
            leads = env["crm.lead"].search([("team_id", "=", self.team_id)])
            return [
                (
                    lead.name,
                    sorted(lead.message_ids.filtered("gateway_type").mapped("body")),
                )
                for lead in leads
            ]

    def test_one_lead(self):
        """Two messages of a new number delivered at the same time make one
        conversation and one lead holding both."""
        self.race()
        self.assertEqual(
            self.conversations(), [(PHONE, ["wamid.RACE1", "wamid.RACE2"])]
        )
        self.assertEqual(
            self.leads(), [("WhatsApp: Rosa", ["<p>Dos</p>", "<p>Uno</p>"])]
        )
