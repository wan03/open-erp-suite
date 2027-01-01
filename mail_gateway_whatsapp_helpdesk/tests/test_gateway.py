# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.3 (test 3, without R5's legal check, which is step 6): R1-R4."""

from lxml import etree

from odoo.exceptions import ValidationError
from odoo.tests import freeze_time, tagged

from .common import LEGAL, NOW, WhatsAppHelpdeskCommon


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestGateway(WhatsAppHelpdeskCommon):
    def test_03_route_and_team(self):
        """Test 3 (R1-R4): the route ``support`` needs a team of the gateway's
        company; a team may serve two gateways; a team may be set with another
        route."""
        field = self.env["mail.gateway"]._fields["whatsapp_route"]
        values = dict(field._description_selection(self.env))
        self.assertEqual(values["support"], "Create or continue a ticket")
        self.assertEqual(self.g1.whatsapp_route, "support")
        with self.assertRaises(ValidationError) as error:
            self.g1.whatsapp_ticket_team_id = False
        self.assertEqual(
            str(error.exception),
            "Choose the support team that receives the tickets of this number.",
        )
        team_c2 = self.env["helpdesk.ticket.team"].create(
            {"name": "Soporte C2", "company_id": self.c2.id}
        )
        with self.assertRaises(ValidationError) as error:
            self.g1.whatsapp_ticket_team_id = team_c2
        self.assertEqual(
            str(error.exception),
            "The support team must belong to the same company as the WhatsApp number.",
        )
        # a team without company fits any gateway
        team_any = self.env["helpdesk.ticket.team"].create(
            {"name": "Soporte general", "company_id": False}
        )
        self.g1.whatsapp_ticket_team_id = team_any
        self.g1.whatsapp_ticket_team_id = self.ts
        # R4: a second number for the same team, and a team on a number
        # without the support route (it serves /soporte only)
        g2 = self.env["mail.gateway"].create(
            {
                "name": "Soporte 2",
                "gateway_type": "whatsapp",
                "token": "OTHER",
                "company_id": self.c1.id,
                "whatsapp_route": "support",
                **LEGAL,
                "whatsapp_ticket_team_id": self.ts.id,
            }
        )
        self.assertEqual(g2.whatsapp_ticket_team_id, self.ts)
        g2.whatsapp_route = "none"
        self.assertEqual(g2.whatsapp_ticket_team_id, self.ts)
        self.assertEqual(g2.whatsapp_reopen_days, 7)

    def test_03_reopen_settings(self):
        """R23: reopen days are not negative and the reopen stage is open."""
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_reopen_days = -1
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_reopen_stage_id = self.stage_done
        self.g1.whatsapp_reopen_stage_id = self.stage_progress

    def test_03_form(self):
        """Section 6: the support group follows the route on the WhatsApp page
        of the gateway form."""
        arch = self.env["mail.gateway"].get_view(
            self.env.ref("mail_gateway_whatsapp_document.mail_gateway_form_view").id,
            "form",
        )["arch"]
        self.assertIn('name="whatsapp_support"', arch)
        group = etree.fromstring(arch).xpath("//group[@name='whatsapp_support']")[0]
        self.assertEqual(
            group.get("invisible"),
            "whatsapp_route != 'support' and not whatsapp_ticket_team_id",
        )
        self.assertLess(
            arch.index('name="whatsapp_route"'), arch.index('name="whatsapp_support"')
        )
        for name in (
            "whatsapp_ticket_team_id",
            "whatsapp_reopen_days",
            "whatsapp_reopen_stage_id",
        ):
            self.assertIn(f'name="{name}"', arch)
