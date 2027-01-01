# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Sections 10.4 and 10.9 (tests 4-11 and 31): R12, R13, R20-R25, R30, R53."""

from datetime import datetime
from unittest.mock import patch

from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import NOW, PHONE_P1, TS_DATE, WhatsAppHelpdeskCommon, text_of

SERVICE = "odoo.addons.mail_gateway_whatsapp_helpdesk.models.mail_gateway_whatsapp"


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestRouting(WhatsAppHelpdeskCommon):
    def test_04_new_ticket(self):
        """Test 4 (R20, R24, R12, R13, R30): a first message opens a ticket of
        the support team, unassigned, on channel WhatsApp."""
        self.assertTrue(self.c1.helpdesk_mgmt_ticket_auto_assign)
        self.ts.message_subscribe(partner_ids=self.agent2.partner_id.ids)
        response = self.post_webhook(self.M())
        self.assertEqual(response.status_code, 200)
        ticket = self.tickets_of(self.p1)
        self.assertEqual(len(ticket), 1)
        self.assertEqual(ticket.name, "Ana Pérez: Hola")
        self.assertEqual(ticket.description, "<p>Hola</p>")
        self.assertEqual(ticket.team_id, self.ts)
        self.assertEqual(ticket.company_id, self.c1)
        self.assertFalse(ticket.user_id)
        self.assertEqual(ticket.channel_id, self.channel_whatsapp)
        self.assertEqual(ticket.stage_id, self.stage_new)
        channel = self.conversation()
        self.assertEqual(ticket.whatsapp_channel_id, channel)
        self.assertEqual(ticket.whatsapp_gateway_id, self.g1)
        self.assertEqual(ticket.whatsapp_last_message_date, TS_DATE)
        self.assertTrue(ticket.whatsapp_created_by_route)
        copy = self.comments(ticket).filtered(lambda m: m.gateway_type)
        self.assertEqual(len(copy), 1)
        self.assertEqual(text_of(copy), "Hola")
        self.assertEqual(copy.author_id, self.p1)
        self.assertEqual(copy.gateway_type, "whatsapp")
        self.assertEqual(channel.whatsapp_document_model, "helpdesk.ticket")
        self.assertEqual(channel.whatsapp_document_id, ticket.id)
        self.assertEqual(self.comments(channel)[-1].gateway_message_id, copy)
        created = ticket.message_ids.filtered(
            lambda m: m.subtype_id == self.env.ref("helpdesk_mgmt.hlp_tck_created")
        )
        self.assertIn(self.agent2.partner_id, created.notification_ids.res_partner_id)
        self.assertNotIn(self.hook.partner_id, ticket.message_partner_ids)
        self.assertEqual(self.meta.calls, [])

    def test_05_open_ticket_gets_the_message(self):
        """Test 5 (R22): the next message joins the open ticket."""
        self.post_webhook(self.M())
        self.post_webhook(
            self.M(id_="wamid.IN2", ts="1799070960", text="Sigue sin funcionar")
        )
        ticket = self.tickets_of(self.p1)
        self.assertEqual(len(ticket), 1)
        self.assertEqual(text_of(self.comments(ticket)[-1]), "Sigue sin funcionar")
        self.assertEqual(
            ticket.whatsapp_last_message_date, datetime(2027, 1, 4, 13, 56)
        )

    def test_06_long_title(self):
        """Test 6 (R24): the title keeps 60 characters of the text and "…"."""
        text = (
            "La impresora del segundo piso no imprime desde ayer en la tarde y ya "
            "la reiniciamos"
        )
        self.post_webhook(self.M(text=text))
        ticket = self.tickets_of(self.p1)
        # The spec's example title keeps 67 characters, against its own rule of 60
        # (R24, and test 6 itself): the rule is followed, and the maintainer asked.
        self.assertEqual(
            ticket.name,
            "Ana Pérez: La impresora del segundo piso no imprime desde ayer en la ta…",
        )
        self.assertEqual(len(ticket.name.split(": ", 1)[1]), 60 + 1)
        self.post_webhook(self.M(id_="wamid.IN2", text="Línea uno\nLínea dos"))
        self.assertEqual(len(self.tickets_of(self.p1)), 1)
        ticket.stage_id = self.stage_cancelled
        self.g1.whatsapp_reopen_days = 0
        self.post_webhook(self.M(id_="wamid.IN3", text="Línea uno\nLínea dos"))
        self.assertEqual(
            self.tickets_of(self.p1)[-1].name, "Ana Pérez: Línea uno Línea dos"
        )

    def test_07_reopen(self):
        """Test 7 (R23): a ticket closed three days ago is reopened, in the
        first open stage or in the gateway's reopen stage."""
        x = self.close(self.ticket(), datetime(2027, 1, 1, 14))
        self.post_webhook(self.M())
        self.assertEqual(self.tickets_of(self.p1), x)
        self.assertEqual(x.stage_id, self.stage_new)
        comments = self.comments(x)
        self.assertEqual(text_of(comments[-2]), "Hola")
        self.assertEqual(
            text_of(comments[-1]), "Reopened by a WhatsApp message from the customer."
        )
        self.assertEqual(comments[-1].subtype_id, self.env.ref("mail.mt_note"))
        self.assertEqual(self.conversation().whatsapp_document_id, x.id)
        self.assertEqual(x.whatsapp_channel_id, self.conversation())
        # with a reopen stage
        self.close(x, datetime(2027, 1, 1, 14))
        self.conversation().sudo().whatsapp_document_model = False
        self.g1.whatsapp_reopen_stage_id = self.stage_progress
        self.post_webhook(self.M(id_="wamid.IN2"))
        self.assertEqual(x.stage_id, self.stage_progress)
        self.assertEqual(self.tickets_of(self.p1), x)

    def test_08_new_ticket_after_old_one(self):
        """Test 8 (R23, R25): a ticket closed ten days ago stays closed; the new
        ticket and the old one point at each other."""
        x = self.close(self.ticket(), datetime(2026, 12, 25, 14))
        self.post_webhook(self.M())
        y = self.tickets_of(self.p1) - x
        self.assertEqual(len(y), 1)
        self.assertTrue(x.stage_id.closed)
        self.assertEqual(
            text_of(self.notes(y)[-1]), f"Continues from ticket {x.number}."
        )
        self.assertIn(f'data-oe-id="{x.id}"', self.notes(y)[-1].body)
        self.assertEqual(
            text_of(self.notes(x)[-1]),
            f"The customer wrote again on WhatsApp; ticket {y.number} was opened.",
        )
        # reopen days 0, a ticket closed one hour ago
        self.g1.whatsapp_reopen_days = 0
        y.stage_id = self.stage_done
        y.closed_date = datetime(2027, 1, 4, 13)
        self.post_webhook(self.M(id_="wamid.IN2"))
        z = self.tickets_of(self.p1) - x - y
        self.assertEqual(len(z), 1)
        self.assertTrue(y.stage_id.closed)

    def test_09_linked_ticket(self):
        """Test 9 (R21): a linked closed ticket is reopened, never silently
        given the message; a linked open ticket gets it whatever the link's
        age."""
        x = self.close(self.ticket(), datetime(2027, 1, 3, 12))
        channel = self.env["mail.gateway.whatsapp"]._whatsapp_conversation(
            self.g1, PHONE_P1, self.p1
        )
        channel.sudo().write(
            {
                "whatsapp_document_model": "helpdesk.ticket",
                "whatsapp_document_id": x.id,
                "whatsapp_document_date": datetime(2027, 1, 3, 12),
            }
        )
        self.post_webhook(self.M())
        self.assertFalse(x.stage_id.closed)
        self.assertEqual(
            text_of(self.comments(x)[-1]),
            "Reopened by a WhatsApp message from the customer.",
        )
        z = self.ticket(name="Otro")
        x.stage_id = self.stage_done
        channel.sudo().write(
            {
                "whatsapp_document_model": "helpdesk.ticket",
                "whatsapp_document_id": z.id,
                "whatsapp_document_date": datetime(2026, 11, 1),
            }
        )
        self.post_webhook(self.M(id_="wamid.IN2", text="Para Z"))
        self.assertEqual(text_of(self.comments(z)[-1]), "Para Z")

    def test_10_several_open_tickets(self):
        """Test 10 (R22): the open ticket with the latest WhatsApp activity,
        then the latest created; only tickets of the gateway's team."""
        with freeze_time("2027-01-02 10:00:00"):
            a = self.ticket(name="A")
        with freeze_time("2027-01-03 10:00:00"):
            b = self.ticket(name="B")
        a.whatsapp_last_message_date = datetime(2027, 1, 3, 10)
        b.whatsapp_last_message_date = datetime(2027, 1, 2, 10)
        self.post_webhook(self.M())
        self.assertEqual(text_of(self.comments(a)[-1]), "Hola")
        self.assertNotIn("Hola", [text_of(m) for m in self.comments(b)])
        (a | b).write({"whatsapp_last_message_date": False})
        self.conversation().sudo().whatsapp_document_model = False
        self.post_webhook(self.M(id_="wamid.IN2", text="Otra vez"))
        self.assertEqual(text_of(self.comments(b)[-1]), "Otra vez")
        # P1's only open ticket is in another team
        (a | b).write({"stage_id": self.stage_cancelled.id})
        self.g1.whatsapp_reopen_days = 0
        tv_ticket = self.ticket(name="TV", team_id=self.tv.id)
        self.conversation().sudo().whatsapp_document_model = False
        self.post_webhook(self.M(id_="wamid.IN3", text="Nuevo"))
        new = self.tickets_of(self.p1) - a - b - tv_ticket
        self.assertEqual(len(new), 1)
        self.assertEqual(new.team_id, self.ts)
        self.assertNotIn("Nuevo", [text_of(m) for m in self.comments(tv_ticket)])

    def _sticker(self, id_):
        self.meta.get_answers["https://graph.facebook.com/v27.0/777"] = (500, {})
        message = self.message(id_=id_, ts="1799070900", text=None)
        message.update({"type": "sticker", "sticker": {"id": "777"}})
        return self.envelope({"contacts": [self.contact()], "messages": [message]})

    @mute_logger(SERVICE)
    def test_11_keywords_and_stickers(self):
        """Test 11 (R20): a keyword or a sticker opens no ticket; a reaction
        joins the open ticket and opens none."""
        self.post_webhook(self.M(text="BAJA"))
        self.assertEqual(self.k1.state, "opt_out")
        self.assertFalse(self.tickets_of(self.p1))
        self.post_webhook(self._sticker("wamid.IN2"))
        self.assertFalse(self.tickets_of(self.p1))
        ticket = self.ticket()
        reaction = self.message(id_="wamid.IN3", ts="1799070900", text=None)
        reaction.update(
            {"type": "reaction", "reaction": {"message_id": "wamid.IN2", "emoji": "👍"}}
        )
        self.post_webhook(
            self.envelope({"contacts": [self.contact()], "messages": [reaction]})
        )
        self.assertEqual(self.tickets_of(self.p1), ticket)
        # R57: a keyword with an open ticket is posted on it as usual
        self.post_webhook(self.M(id_="wamid.IN4", text="ALTA"))
        self.assertEqual(text_of(self.comments(ticket)[-1]), "ALTA")
        self.assertEqual(self.tickets_of(self.p1), ticket)

    def test_31_unknown_number(self):
        """Test 31 (R53): an unknown number gets a contact and a ticket; the
        ticket message's author is that contact."""
        self.post_webhook(
            self.M(from_="18095550199", id_="wamid.IN30", name="Carla", user_id=False)
        )
        partner = self.env["res.partner"].search([("phone", "=", "+18095550199")])
        self.assertEqual(len(partner), 1)
        self.assertEqual(partner.name, "Carla")
        self.assertTrue(partner.whatsapp_auto_created)
        self.assertFalse(partner.company_id)
        link = partner.gateway_channel_ids
        self.assertEqual(link.gateway_id, self.g1)
        self.assertEqual(link.gateway_token, "18095550199")
        ticket = self.tickets_of(partner)
        self.assertEqual(ticket.name, "Carla: Hola")
        self.assertEqual(self.comments(ticket)[-1].author_id, partner)
        self.post_webhook(
            self.M(from_="18095550199", id_="wamid.IN31", text="¿Hola?", user_id=False)
        )
        self.assertEqual(self.tickets_of(partner), ticket)
        self.assertEqual(self.comments(ticket)[-1].author_id, partner)
        found = self.env["res.partner"].search([("whatsapp_auto_created", "=", True)])
        self.assertEqual(found, partner)
        # an empty profile name
        self.post_webhook(
            self.M(from_="18095550198", id_="wamid.IN32", name="", user_id=False)
        )
        other = self.env["res.partner"].search([("phone", "=", "+18095550198")])
        self.assertEqual(other.name, "+18095550198")
        self.assertEqual(self.tickets_of(other).name, "+18095550198: Hola")

    def test_exclusive_route(self):
        """S1-R1, section 2: on a support gateway the handler of another route
        never runs, so one message never makes a lead and a ticket."""
        Service = type(self.env["mail.gateway.whatsapp"])
        calls = []
        with patch.object(
            Service,
            "_whatsapp_incoming_document_sales",
            lambda self, *args: calls.append(args) or None,
            create=True,
        ):
            self.post_webhook(self.M())
        self.assertEqual(calls, [])
        self.assertEqual(len(self.tickets_of(self.p1)), 1)

    def test_same_webhook_twice(self):
        """Issue #274: the same delivery received twice, and two messages of a
        new number in one delivery, make one ticket."""
        payload = self.M(from_="18095550197", id_="wamid.IN50", user_id=False)
        self.post_webhook(payload)
        # the delivery took its sender's row (test_concurrency checks what the
        # row does when two deliveries meet)
        lock = self.env["mail.whatsapp.identity.lock"].sudo()
        self.assertEqual(
            lock.search_count(
                [("gateway_id", "=", self.g1.id), ("identity", "=", "18095550197")]
            ),
            1,
        )
        self.post_webhook(payload)
        partner = self.env["res.partner"].search([("phone", "=", "+18095550197")])
        self.assertEqual(len(partner), 1)
        ticket = self.tickets_of(partner)
        self.assertEqual(len(ticket), 1)
        self.assertEqual(
            [text_of(m) for m in self.comments(ticket) if m.gateway_type], ["Hola"]
        )
        both = self.envelope(
            {
                "contacts": [self.contact("18095550196", name="Pía", user_id=False)],
                "messages": [
                    self.message(
                        "18095550196", "wamid.IN51", "1799070900", "Uno", False
                    ),
                    self.message(
                        "18095550196", "wamid.IN52", "1799070901", "Dos", False
                    ),
                ],
            }
        )
        self.post_webhook(both)
        partner = self.env["res.partner"].search([("phone", "=", "+18095550196")])
        self.assertEqual(len(partner), 1)
        ticket = self.tickets_of(partner)
        self.assertEqual(len(ticket), 1)
        self.assertEqual(
            [text_of(m) for m in self.comments(ticket) if m.gateway_type],
            ["Uno", "Dos"],
        )
