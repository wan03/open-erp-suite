# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec 10.3 (tests 12 and 14), 10.6 and 10.9 (test 43): R13, R25-R26,
R41-R43, R60-R64, R70-R71."""

from datetime import datetime

from odoo.exceptions import AccessError
from odoo.modules.module import get_module_path
from odoo.tests import freeze_time, new_test_user, tagged
from odoo.tools import convert_file, html2plaintext

from .common import WhatsAppCrmCommon

LEAD_TEXT = "Hola Ana Pérez, gracias por su interés. ¿Le podemos llamar hoy?"


def text_of(message):
    return html2plaintext(message.body or "").strip()


@tagged("post_install", "-at_install")
@freeze_time("2026-12-01 12:00:00")
class TestCrm(WhatsAppCrmCommon):
    def test_12_lead_uses_contact_link(self):
        """Test 12 (R13): a lead of a linked contact uses the link's number."""
        self.env["res.partner.gateway.channel"].create(
            {
                "partner_id": self.p1.id,
                "gateway_id": self.g1.id,
                "gateway_token": "18095550101",
            }
        )
        self.l1.phone = "+1 809 555 0111"
        composer = self.composer(self.l1)
        self.assertEqual(composer.partner_id, self.p1)
        self.assertEqual(composer.phone, "+18095550101")
        self.assertTrue(composer.phone_readonly)
        self.send_template(self.l1, self.t_lead)
        self.assertEqual(self.meta.bodies()[-1]["to"], "+18095550101")
        self.assertEqual(len(self.p1.gateway_channel_ids), 1)

    def test_14_document_link_variable(self):
        """Test 14 (R25, R63): the portal link of the order is sent."""
        self.send_template(self.s1, self.t3)
        parameters = self.meta.bodies()[-1]["template"]["components"][0]["parameters"]
        url = self.s1.get_base_url() + self.s1.get_portal_url()
        self.assertEqual([p["text"] for p in parameters], ["Ana Pérez", "S00042", url])
        self.assertIn("access_token=", parameters[2]["text"])
        message = self.comments(self.s1)[-1]
        self.assertIn("S00042", text_of(message))

    def test_32_replies_follow_the_document(self):
        """Test 32 (R41, R42, R43): replies go to the linked lead while the link
        is younger than 30 days."""
        self.send_template(self.l1, self.t_lead)
        channel = self.conversation()
        self.assertEqual(channel.whatsapp_document_model, "crm.lead")
        self.assertEqual(channel.whatsapp_document_id, self.l1.id)
        self.assertEqual(channel.whatsapp_document_date, datetime(2026, 12, 1, 12))
        before_p1 = len(self.comments(self.p1))
        self.post_webhook(self.M(id_="wamid.IN8", ts="1796205600", text="Sí, a las 3"))
        copy = self.comments(self.l1)[-1]
        self.assertEqual(text_of(copy), "Sí, a las 3")
        self.assertEqual(copy.author_id, self.p1)
        self.assertEqual(copy.gateway_type, "whatsapp")
        self.assertEqual(copy.date, datetime(2026, 12, 2, 10))
        self.assertIn(self.agent.partner_id, copy.notification_ids.res_partner_id)
        conversation_message = self.comments(channel)[-1]
        self.assertEqual(conversation_message.whatsapp_wamid, "wamid.IN8")
        self.assertEqual(conversation_message.gateway_message_id, copy)
        self.assertEqual(len(self.comments(self.p1)), before_p1)
        count = len(self.comments(self.l1))
        with freeze_time("2027-01-01 12:00:01"):
            self.post_webhook(self.M(id_="wamid.IN9", ts="1798804801", text="¿Hola?"))
        self.assertEqual(len(self.comments(self.l1)), count)
        self.assertEqual(self.comments(channel)[-1].whatsapp_wamid, "wamid.IN9")

    def test_33_link_moves_and_quotes_win(self):
        """Test 33 (R41, R42): the link moves with the last document; a quoted
        message wins over the link."""
        self.send_template(self.l1, self.t_lead)
        self.send_template(self.s1, self.t3)
        channel = self.conversation()
        self.assertEqual(channel.whatsapp_document_model, "sale.order")
        self.post_webhook(self.M(id_="wamid.IN10", text="Recibido"))
        self.assertEqual(text_of(self.comments(self.s1)[-1]), "Recibido")
        lead_count = len(self.comments(self.l1))
        order_count = len(self.comments(self.s1))
        self.post_webhook(
            self.M(
                id_="wamid.IN11",
                text="Sobre la mesa",
                context={"from": "18095550000", "id": "wamid.OUT1"},
            )
        )
        self.assertEqual(len(self.comments(self.l1)), lead_count + 1)
        self.assertEqual(text_of(self.comments(self.l1)[-1]), "Sobre la mesa")
        self.assertEqual(len(self.comments(self.s1)), order_count)

    def test_34_leads_from_new_conversations(self):
        """Test 34 (R61): a gateway with a lead team and the route "sales"
        creates leads for new conversations, or uses the contact's open lead."""
        team = self.env["crm.team"].create(
            {"name": "WhatsApp", "company_id": self.c1.id}
        )
        # S1-R2 (specs/mail_gateway_whatsapp_helpdesk.md): leads need the
        # route "sales" as well as the team
        self.g1.write({"whatsapp_lead_team_id": team.id, "whatsapp_route": "sales"})
        Lead = self.env["crm.lead"].with_context(active_test=False)
        other = "DO.1000000000000000099"
        self.post_webhook(
            self.M(
                from_="18095550199",
                id_="wamid.IN12",
                text="Quiero información",
                name="Carla",
                user_id=other,
            )
        )
        lead = Lead.search([("name", "=", "WhatsApp: Carla")])
        self.assertEqual(len(lead), 1)
        self.assertEqual(lead.type, "lead")
        self.assertEqual(lead.team_id, team)
        self.assertEqual(lead.company_id, self.c1)
        self.assertFalse(lead.partner_id)
        self.assertEqual(lead.contact_name, "Carla")
        self.assertEqual(lead.phone, "+18095550199")
        self.assertEqual(
            lead.medium_id,
            self.env.ref("mail_gateway_whatsapp_crm.utm_medium_whatsapp"),
        )
        self.assertFalse(lead.source_id)
        copy = self.comments(lead)[-1]
        self.assertEqual(text_of(copy), "Quiero información")
        self.assertFalse(copy.author_id)
        self.assertEqual(copy.email_from, "Carla (WhatsApp +18095550199)")
        channel = self.conversation(token="18095550199")
        self.assertEqual(channel.whatsapp_document_id, lead.id)
        with freeze_time("2026-12-01 12:05:00"):
            self.post_webhook(
                self.M(
                    from_="18095550199",
                    id_="wamid.IN13",
                    text="¿Hay alguien?",
                    name="Carla",
                    user_id=other,
                )
            )
        self.assertEqual(Lead.search_count([("name", "like", "WhatsApp:")]), 1)
        self.assertEqual(text_of(self.comments(lead)[-1]), "¿Hay alguien?")
        # P1 has an open lead and no document link
        self.post_webhook(self.M(text="Hola de nuevo"))
        self.assertEqual(text_of(self.comments(self.l1)[-1]), "Hola de nuevo")
        self.assertEqual(Lead.search_count([("name", "like", "WhatsApp:")]), 1)
        # P1 whose only lead is won
        self.l1.action_set_won()
        self.conversation().sudo().write({"whatsapp_document_model": False})
        self.post_webhook(self.M(id_="wamid.IN14", text="Otra cosa"))
        new_lead = Lead.search(
            [("partner_id", "=", self.p1.id), ("id", "!=", self.l1.id)]
        )
        self.assertEqual(len(new_lead), 1)
        self.assertEqual(text_of(self.comments(new_lead)[-1]), "Otra cosa")
        # no lead team (so no route "sales", S1-R2), no lead
        self.g1.write({"whatsapp_lead_team_id": False, "whatsapp_route": "none"})
        count = Lead.search_count([])
        self.post_webhook(
            self.M(
                from_="18095550198",
                id_="wamid.IN15",
                name="Pablo",
                user_id="DO.1000000000000000098",
            )
        )
        self.assertEqual(Lead.search_count([]), count)
        self.assertTrue(self.conversation(token="18095550198"))

    def test_35_lead_without_contact(self):
        """Test 35 (R62): the contact is created from the lead at send time."""
        lead = self.env["crm.lead"].create(
            {
                "name": "Pedro Ruiz – sillas",
                "contact_name": "Pedro Ruiz",
                "phone": "+1 809 555 0103",
                "company_id": self.c1.id,
                "user_id": self.agent.id,
            }
        )
        self.env["mail.whatsapp.consent"].create(
            {"phone_sanitized": "+18095550103", "state": "opt_in", "source": "written"}
        )
        composer = self.composer(lead, template_id=self.t_lead.id)
        self.assertTrue(composer.will_create_partner)
        self.assertFalse(composer.partner_id)
        self.assertEqual(composer.phone, "+18095550103")
        self.assertFalse(composer.block_reason)
        composer.action_send_whatsapp()
        self.env.invalidate_all()
        partner = lead.partner_id
        self.assertEqual(partner.name, "Pedro Ruiz")
        self.assertEqual(partner.phone, "+1 809 555 0103")
        link = partner.gateway_channel_ids
        self.assertEqual(link.gateway_token, "18095550103")
        body = self.meta.bodies()[-1]
        self.assertEqual(body["to"], "+18095550103")
        self.assertEqual(
            body["template"]["components"][0]["parameters"][0]["text"], "Pedro Ruiz"
        )

    def test_36_buttons(self):
        """Test 36 (R60, R70): the WhatsApp button on leads, orders and customer
        invoices, for agents only."""
        invoice = self.env["account.move"].create(
            {"move_type": "out_invoice", "partner_id": self.p1.id}
        )
        bill = self.env["account.move"].create(
            {"move_type": "in_invoice", "partner_id": self.p1.id}
        )
        views = [
            ("crm.lead", "crm.crm_lead_view_form"),
            ("sale.order", "sale.view_order_form"),
            ("account.move", "account.view_move_form"),
        ]
        seller = new_test_user(
            self.env,
            login="wa_seller",
            groups="base.group_user,sales_team.group_sale_salesman_all_leads,"
            "account.group_account_invoice",
            company_id=self.c1.id,
            company_ids=[(6, 0, self.c1.ids)],
        )
        for model, xmlid in views:
            view_id = self.env.ref(xmlid).id
            arch = (
                self.env[model].with_user(self.agent).get_view(view_id, "form")["arch"]
            )
            self.assertIn('name="action_whatsapp_open_composer"', arch, model)
            arch = self.env[model].with_user(seller).get_view(view_id, "form")["arch"]
            self.assertNotIn('name="action_whatsapp_open_composer"', arch, model)
        for record in (self.l1, self.s1, invoice):
            self.assertTrue(record.with_user(self.agent).whatsapp_available)
        self.assertFalse(bill.with_user(self.agent).whatsapp_available)
        invoice.button_cancel()
        self.assertFalse(invoice.with_user(self.agent).whatsapp_available)
        with self.assertRaises(AccessError):
            self.l1.with_user(seller).action_whatsapp_open_composer()
        self.assertFalse(self.l1.with_user(seller).whatsapp_available)

    def test_37_post_access(self):
        """Test 37 (R71): own-documents salesmen cannot send from others' leads."""
        own = new_test_user(
            self.env,
            login="wa_own",
            groups="base.group_user,mail_gateway.gateway_user,"
            "sales_team.group_sale_salesman",
            company_id=self.c1.id,
            company_ids=[(6, 0, self.c1.ids)],
        )
        with self.assertRaises(AccessError):
            self.send_template(self.l1, self.t_lead, user=own)
        self.assertFalse(self.meta.message_calls())

    def test_43_recipient_language(self):
        """Test 43 (R26): values are rendered in the contact's language."""
        template = self._template(
            "Tipo",
            "utility",
            "Tipo {{1}}",
            "300000000000005",
            model="crm.lead",
            fields={"{{1}}": "type"},
        )
        self.assertEqual(self.agent.lang, "en_US")
        self.send_template(self.l1, template)
        parameters = self.meta.bodies()[-1]["template"]["components"][0]["parameters"]
        self.assertEqual(parameters[0]["text"], "Oportunidad")

    def test_64_demo_templates(self):
        """R64: the demo templates load, as drafts, with their variables bound."""
        # The test data removed the demo gateway (if demo data was loaded), so
        # the file is loaded again here.
        self.env["ir.model.data"].search(
            [("module", "=", "mail_gateway_whatsapp_crm"), ("model", "like", "mail.")]
        ).unlink()
        path = get_module_path("mail_gateway_whatsapp_crm")
        convert_file(
            self.env,
            "mail_gateway_whatsapp_crm",
            f"{path}/demo/mail_whatsapp_template_demo.xml",
            {},
            mode="init",
            noupdate=True,
        )
        for xmlid in ("lead", "sale_order", "invoice"):
            template = self.env.ref(
                f"mail_gateway_whatsapp_crm.mail_whatsapp_template_demo_{xmlid}"
            )
            self.assertEqual(template.state, "draft")
            self.assertEqual(template.language, "es")
            self.assertTrue(template.variable_ids)
            for variable in template.variable_ids:
                self.assertTrue(
                    variable.field_name or variable.value_kind == "document_link"
                )
