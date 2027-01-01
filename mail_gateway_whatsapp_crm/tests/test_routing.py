# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.2 of specs/mail_gateway_whatsapp_helpdesk.md (tests 1 and 2):
the exclusive route, the migration and /ventas (S1-R1 to S1-R4)."""

import importlib.util
import os

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.modules.module import get_module_path
from odoo.tests import freeze_time, new_test_user, tagged
from odoo.tools import html2plaintext

from .common import WhatsAppCrmCommon


def text_of(message):
    return html2plaintext(message.body or "").strip()


def load_migration(version, name):
    path = os.path.join(
        get_module_path("mail_gateway_whatsapp_crm"), "migrations", version, name
    )
    spec = importlib.util.spec_from_file_location("whatsapp_crm_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged("post_install", "-at_install")
@freeze_time("2026-12-01 12:00:00")
class TestRouting(WhatsAppCrmCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.team = cls.env["crm.team"].create(
            {"name": "WhatsApp", "company_id": cls.c1.id}
        )
        cls.Lead = cls.env["crm.lead"].with_context(active_test=False)

    def test_01_route_none_and_sales(self):
        """Test 1 (S1-R1, S1-R2): a lead team alone creates no lead; the route
        ``sales`` does; ``sales`` needs a lead team."""
        self.g1.write({"whatsapp_route": "none", "whatsapp_lead_team_id": self.team.id})
        count = self.Lead.search_count([])
        self.post_webhook(self.M(from_="18095550199", id_="wamid.IN12", user_id=False))
        self.assertEqual(self.Lead.search_count([]), count)
        channel = self.conversation(token="18095550199")
        message = self.comments(channel)[-1]
        self.assertEqual(message.whatsapp_wamid, "wamid.IN12")
        self.assertFalse(message.gateway_message_id)
        self.g1.whatsapp_route = "sales"
        self.post_webhook(self.M(from_="18095550199", id_="wamid.IN13", user_id=False))
        lead = self.Lead.search([("name", "=", "WhatsApp: Ana")])
        self.assertEqual(len(lead), 1)
        self.assertEqual(lead.team_id, self.team)
        self.assertEqual(text_of(self.comments(lead)[-1]), "Hola")
        with self.assertRaises(ValidationError) as error:
            self.g1.whatsapp_lead_team_id = False
        self.assertEqual(
            str(error.exception),
            "Choose the sales team that receives the leads of this number.",
        )
        field = self.env["mail.gateway"]._fields["whatsapp_route"]
        self.assertEqual(field.type, "selection")
        values = dict(field._description_selection(self.env))
        self.assertEqual(values["sales"], "Create or continue a lead")

    def test_02_migration(self):
        """Test 2 (S1-R3): a gateway with a lead team gets the route ``sales``
        from the migration, the others keep ``none``, and its leads keep
        working."""
        g2 = self.env["mail.gateway"].create(
            {"name": "Sin equipo", "gateway_type": "whatsapp", "token": "OTHER"}
        )
        # the state of a database before the update: a lead team, no route
        self.g1.write({"whatsapp_lead_team_id": self.team.id})
        self.env.cr.execute(
            "UPDATE mail_gateway SET whatsapp_route = 'none' WHERE id IN %s",
            [(self.g1.id, g2.id)],
        )
        self.env.invalidate_all()
        self.assertEqual(self.g1.whatsapp_route, "none")
        migration = load_migration("19.0.1.1.0", "post-migrate.py")
        migration.migrate(self.env.cr, "19.0.1.0.0")
        self.env.invalidate_all()
        self.assertEqual(self.g1.whatsapp_route, "sales")
        self.assertEqual(g2.whatsapp_route, "none")
        self.post_webhook(self.M(from_="18095550199", id_="wamid.IN12", user_id=False))
        lead = self.Lead.search([("name", "=", "WhatsApp: Ana")])
        self.assertEqual(len(lead), 1)
        self.assertEqual(lead.team_id, self.team)

    def test_02_ventas_creates_lead(self):
        """Test 2 (S1-R4): /ventas in a conversation linked to P1 makes a lead
        for P1 in the lead team, moves the link and leaves notes, without any
        call to Meta."""
        self.g1.write({"whatsapp_route": "none", "whatsapp_lead_team_id": self.team.id})
        self.send_template(self.p1, self.t1)
        channel = self.conversation()
        self.assertEqual(channel.whatsapp_document_model, "res.partner")
        self.post_webhook(self.M(id_="wamid.IN5", text="Quiero comprar"))
        before_p1 = len(self.p1.message_ids)
        with self.assertNoCall():
            lead_id = channel.with_user(self.agent).execute_command_ventas(
                body="/ventas"
            )
        self.env.invalidate_all()
        lead = self.Lead.browse(lead_id)
        self.assertEqual(lead.partner_id, self.p1)
        self.assertEqual(lead.team_id, self.team)
        self.assertNotEqual(lead, self.l1)
        self.assertIn("Quiero comprar", lead.description)
        self.assertIn("<b>", lead.description)
        self.assertEqual(channel.whatsapp_document_model, "crm.lead")
        self.assertEqual(channel.whatsapp_document_id, lead.id)
        note = channel.message_ids.sorted("id")[-1]
        self.assertEqual(text_of(note), f"Conversation linked to {lead.name}.")
        self.assertEqual(note.author_id, self.agent.partner_id)
        self.assertFalse(note.notification_ids.filtered("gateway_channel_id"))
        p1_note = self.p1.message_ids.sorted("id")[-1]
        self.assertEqual(len(self.p1.message_ids), before_p1 + 1)
        self.assertEqual(
            text_of(p1_note), f"The WhatsApp conversation moved to {lead.name}."
        )
        self.assertTrue(p1_note.subtype_id.internal)
        # a second /ventas finds that open lead in the team
        with self.assertNoCall():
            again = channel.with_user(self.agent).execute_command_ventas(body="/ventas")
        self.assertEqual(again, lead.id)

    def test_02_ventas_with_lead_id(self):
        """S1-R4: /ventas <id> moves the link to that lead, if the user can
        read it; an unknown id changes nothing."""
        self.g1.write({"whatsapp_lead_team_id": self.team.id})
        self.post_webhook(self.M(id_="wamid.IN5"))
        channel = self.conversation()
        with self.assertNoCall():
            channel.with_user(self.agent).execute_command_ventas(
                body=f"/ventas {self.l1.id}"
            )
        self.assertEqual(channel.whatsapp_document_id, self.l1.id)
        self.assertEqual(
            text_of(channel.message_ids.sorted("id")[-1]),
            f"Conversation linked to {self.l1.name}.",
        )
        with self.assertRaises(UserError) as error:
            channel.with_user(self.agent).execute_command_ventas(body="/ventas 999999")
        self.assertEqual(str(error.exception), "No lead 999999 was found.")
        own = new_test_user(
            self.env,
            login="wa_own_seller",
            groups="base.group_user,mail_gateway.gateway_user,"
            "sales_team.group_sale_salesman",
            company_id=self.c1.id,
            company_ids=[(6, 0, self.c1.ids)],
        )
        with self.assertRaises(AccessError):
            channel.with_user(own).execute_command_ventas(body=f"/ventas {self.l1.id}")

    def test_02_ventas_without_lead_team(self):
        """Test 2 (S1-R4): without lead team, /ventas changes nothing and says
        why."""
        self.post_webhook(self.M(id_="wamid.IN5"))
        channel = self.conversation()
        count = self.Lead.search_count([])
        messages = len(channel.message_ids)
        with self.assertNoCall(), self.assertRaises(UserError) as error:
            channel.with_user(self.agent).execute_command_ventas(body="/ventas")
        self.assertEqual(
            str(error.exception), "This number has no sales team for hand-overs."
        )
        self.assertEqual(self.Lead.search_count([]), count)
        self.assertEqual(len(channel.message_ids), messages)
        self.assertFalse(channel.whatsapp_document_model)

    def test_02_ventas_rights(self):
        """S1-R4: only WhatsApp agents who sell use /ventas."""
        self.g1.write({"whatsapp_lead_team_id": self.team.id})
        self.post_webhook(self.M(id_="wamid.IN5"))
        channel = self.conversation()
        seller = new_test_user(
            self.env,
            login="wa_seller_only",
            groups="base.group_user,sales_team.group_sale_salesman_all_leads",
            company_id=self.c1.id,
            company_ids=[(6, 0, self.c1.ids)],
        )
        with self.assertRaises(AccessError):
            channel.with_user(seller).execute_command_ventas(body="/ventas")
        agent_only = new_test_user(
            self.env,
            login="wa_agent_only",
            groups="base.group_user,mail_gateway.gateway_user",
            company_id=self.c1.id,
            company_ids=[(6, 0, self.c1.ids)],
        )
        with self.assertRaises(AccessError):
            channel.with_user(agent_only).execute_command_ventas(body="/ventas")
