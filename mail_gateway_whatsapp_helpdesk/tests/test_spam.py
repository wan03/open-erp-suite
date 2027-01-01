# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.9 (tests 32, 35-37) and the blocking part of test 40: R20, R53
``conversation_only``, R54-R57, R63."""

from datetime import datetime

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, freeze_time, tagged

from .common import LEGAL, NOW, WhatsAppHelpdeskCommon, text_of

SERVICE = "odoo.addons.mail_gateway_whatsapp_helpdesk.models.mail_gateway_whatsapp"


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestSpam(WhatsAppHelpdeskCommon):
    def setUp(self):
        super().setUp()
        # R55 warns once per hour and gateway: start every test afresh
        self.env["mail.gateway.whatsapp"]._whatsapp_unknown_warned_reset()

    def unknown(self, number, wamid, name="Desconocido"):
        return self.M(from_=number, id_=wamid, name=name, user_id=False)

    def partner_of(self, number):
        return self.env["res.partner"].search([("phone", "=", f"+{number}")])

    # ------------------------------------------------------------------
    # R53: unknown numbers
    # ------------------------------------------------------------------
    def test_32_conversation_only(self):
        """Test 32 (R53, R20 item 5): no contact and no ticket for an unknown
        number; the message stays in the conversation."""
        self.g1.whatsapp_unknown_policy = "conversation_only"
        self.post_webhook(self.unknown("18095550198", "wamid.IN31"))
        self.assertFalse(self.partner_of("18095550198"))
        self.assertFalse(self.Ticket.search([("name", "like", "Hola")]))
        channel = self.conversation(token="18095550198")
        self.assertEqual(text_of(self.comments(channel)[-1]), "Hola")
        # a known contact still gets a ticket
        self.post_webhook(self.M())
        self.assertTrue(self.tickets_of(self.p1))

    def test_33_soporte_with_conversation_only(self):
        """Test 33 (R26): the agent decides with /soporte, which makes the
        contact and the ticket."""
        self.g1.whatsapp_unknown_policy = "conversation_only"
        self.post_webhook(self.unknown("18095550198", "wamid.IN31", name="Ana"))
        channel = self.conversation(token="18095550198")
        with self.assertNoCall():
            ticket_id = channel.with_user(self.agent).execute_command_soporte(
                body="/soporte"
            )
        ticket = self.Ticket.browse(ticket_id)
        self.assertEqual(ticket.partner_id, self.partner_of("18095550198"))
        self.assertEqual(ticket.partner_id.name, "Ana")
        self.assertIn("<b>04/01/2027 09:55 Ana:</b> Hola", ticket.description)

    # ------------------------------------------------------------------
    # R54: tickets per number in 24 hours
    # ------------------------------------------------------------------
    def routed_ticket(self, created, **values):
        """A closed ticket of P1 opened by a WhatsApp message at ``created``."""
        channel = self.env["mail.gateway.whatsapp"]._whatsapp_conversation(
            self.g1, "18095550101", self.p1
        )
        ticket = self.ticket(**values)
        ticket.sudo().write(
            {
                "whatsapp_channel_id": channel.id,
                "whatsapp_created_by_route": True,
                "whatsapp_route_date": created,
            }
        )
        return self.close(ticket, created)

    def test_35_ticket_limit(self):
        """Test 35 (R54): a fourth ticket in 24 hours is not created; the
        conversation says why."""
        self.g1.whatsapp_reopen_days = 0
        for hour in (15, 18, 21):
            self.routed_ticket(datetime(2027, 1, 3, hour))
        before = self.tickets_of(self.p1)
        self.post_webhook(self.M())
        self.assertEqual(self.tickets_of(self.p1), before)
        channel = self.conversation()
        note = channel.message_ids.sorted("id")[-1]
        self.assertEqual(
            text_of(note),
            "No ticket was created: this number already opened 3 tickets in 24 hours.",
        )
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))
        self.assertEqual(text_of(self.comments(channel)[-1]), "Hola")
        self.assertEqual(self.meta.calls, [])
        # 0 is no limit
        self.g1.whatsapp_ticket_limit_per_day = 0
        self.post_webhook(self.M(id_="wamid.IN2"))
        self.assertEqual(len(self.tickets_of(self.p1)), 4)

    def test_35_older_tickets_do_not_count(self):
        """Test 35, second part (R54): a ticket of more than 24 hours ago does
        not count."""
        self.g1.whatsapp_reopen_days = 0
        for when in (
            datetime(2027, 1, 3, 13),
            datetime(2027, 1, 3, 18),
            datetime(2027, 1, 3, 21),
        ):
            self.routed_ticket(when)
        self.post_webhook(self.M())
        self.assertEqual(len(self.tickets_of(self.p1)), 4)

    # ------------------------------------------------------------------
    # R55: new contacts per hour
    # ------------------------------------------------------------------
    def test_36_unknown_limit(self):
        """Test 36 (R55): over the hourly limit an unknown number gets no
        contact and no ticket, and one warning names the gateway."""
        self.g1.whatsapp_unknown_limit_per_hour = 2
        self.post_webhook(self.unknown("18095550191", "wamid.IN32"))
        self.post_webhook(self.unknown("18095550192", "wamid.IN33"))
        with self.assertLogs(SERVICE, "WARNING") as logs:
            self.post_webhook(self.unknown("18095550193", "wamid.IN34"))
        self.assertEqual(len(logs.output), 1)
        self.assertIn("Soporte", logs.output[0])
        for number in ("18095550191", "18095550192"):
            partner = self.partner_of(number)
            self.assertEqual(len(partner), 1)
            self.assertTrue(self.tickets_of(partner))
        self.assertFalse(self.partner_of("18095550193"))
        self.assertTrue(self.conversation(token="18095550193"))
        # once per hour
        with self.assertNoLogs(SERVICE, "WARNING"):
            self.post_webhook(self.unknown("18095550194", "wamid.IN35"))
        self.assertFalse(self.partner_of("18095550194"))
        # contacts of more than an hour before the message do not count
        with freeze_time("2027-01-04 15:00:00"):
            self.post_webhook(
                self.M(
                    from_="18095550195",
                    id_="wamid.IN36",
                    ts="1799074800",  # 15:00 UTC
                    user_id=False,
                )
            )
        self.assertTrue(self.partner_of("18095550195"))

    def test_limits_are_not_negative(self):
        """R54, R55: limits are 0 (none) or more."""
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_ticket_limit_per_day = -1
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_unknown_limit_per_hour = -1

    # ------------------------------------------------------------------
    # R56: blocking
    # ------------------------------------------------------------------
    def block(self, ticket, reason="Mensajes ofensivos", user=None):
        action = ticket.with_user(user or self.agent).action_whatsapp_support_block()
        wizard = Form(
            self.env[action["res_model"]]
            .with_user(user or self.agent)
            .with_context(**action["context"])
        )
        wizard.reason = reason
        return wizard.save().action_block()

    def test_37_block(self):
        """Test 37 (R56): a blocked number reaches only the conversation; only
        a helpdesk manager unblocks it."""
        self.g1.write(
            {
                "whatsapp_ack_text": "Caso {numero}",
                "whatsapp_update_assigned_template_id": self.ta.id,
            }
        )
        self.post_webhook(self.M())
        ticket = self.tickets_of(self.p1)
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.block(ticket)
        self.assertTrue(self.k1.support_blocked)
        self.assertEqual(self.k1.support_block_reason, "Mensajes ofensivos")
        self.assertEqual(self.k1.support_block_user_id, self.agent)
        self.assertEqual(self.k1.support_block_date, datetime(2027, 1, 4, 14))
        self.assertEqual(self.k1.state, "opt_in")
        count = len(self.comments(ticket))
        ticket.stage_id = self.stage_done
        self.post_webhook(self.M(id_="wamid.IN40", text="Otra vez"))
        channel = self.conversation()
        self.assertEqual(text_of(self.comments(channel)[-1]), "Otra vez")
        self.assertEqual(len(self.comments(ticket)), count)
        self.assertEqual(self.tickets_of(self.p1), ticket)
        self.assertTrue(ticket.stage_id.closed)
        ticket.with_user(self.agent).user_id = self.agent2
        self.assertEqual(len(self.meta.message_calls()), 1)
        # only managers unblock
        with self.assertRaises(AccessError):
            self.k1.with_user(self.agent).action_whatsapp_support_unblock()
        with self.assertRaises(AccessError):
            self.k1.with_user(self.agent).write({"support_blocked": False})
        self.assertTrue(self.k1.support_blocked)
        self.k1.with_user(self.manager).action_whatsapp_support_unblock()
        self.assertFalse(self.k1.support_blocked)
        self.post_webhook(self.M(id_="wamid.IN41", text="Perdón"))
        # the ticket closed above is reopened by the message (R23)
        self.assertEqual(
            [text_of(m) for m in self.comments(ticket)[-2:]],
            ["Perdón", "Reopened by a WhatsApp message from the customer."],
        )
        self.assertFalse(ticket.stage_id.closed)

    def test_37_block_creates_the_consent(self):
        """R56: the consent of the gateway's company is created if missing;
        opt-in and opt-out are untouched."""
        self.post_webhook(
            self.M(from_="18095550102", id_="wamid.IN20", name="Luis", user_id=False)
        )
        ticket = self.tickets_of(self.p2)
        self.block(ticket, "Spam")
        consent = self.env["mail.whatsapp.consent"]._whatsapp_find(
            self.c1, "+18095550102", False
        )
        self.assertTrue(consent.support_blocked)
        self.assertFalse(consent.state)
        self.post_webhook(
            self.M(from_="18095550102", id_="wamid.IN21", name="Luis", user_id=False)
        )
        self.assertEqual(len(self.tickets_of(self.p2)), 1)

    def test_37_block_needs_a_conversation_and_a_reason(self):
        """R56, R61: blocking needs the ticket's conversation, a reason and
        the gateway group."""
        ticket = self.ticket()
        with self.assertRaises(UserError):
            self.block(ticket)
        self.post_webhook(self.M())
        ticket = self.tickets_of(self.p1)
        with self.assertRaises(AssertionError):
            # the reason is required in the form
            self.block(ticket, reason=False)
        with self.assertRaises(AccessError):
            ticket.with_user(self.plain).action_whatsapp_support_block()

    def test_40_block_per_company(self):
        """Test 40, last part (R56, R63): a block in C1 does not block the
        number on a gateway of C2."""
        ts2 = self.env["helpdesk.ticket.team"].create(
            {"name": "Soporte C2", "company_id": self.c2.id}
        )
        self.env["mail.gateway"].create(
            {
                "name": "Soporte C2",
                "gateway_type": "whatsapp",
                "token": "TEST-TOKEN-2",
                "whatsapp_from_phone": "100000000000002",
                "whatsapp_account_id": "200000000000001",
                "whatsapp_version": "27.0",
                "company_id": self.c2.id,
                "webhook_user_id": self.hook.id,
                "whatsapp_route": "support",
                "whatsapp_ticket_team_id": ts2.id,
                **LEGAL,
            }
        )
        self.k1.sudo().support_blocked = True
        self.post_webhook(self.M())
        self.assertFalse(self.tickets_of(self.p1))
        self.post_webhook(self.M(id_="wamid.IN2", phone_number_id="100000000000002"))
        self.assertEqual(self.tickets_of(self.p1).team_id, ts2)

    def test_57_opt_out_keyword(self):
        """R57: an opt-out keyword joins the open ticket, opens none, and gets
        no automatic text."""
        self.g1.whatsapp_ack_text = "Caso {numero}"
        self.post_webhook(self.M(text="BAJA"))
        self.assertFalse(self.tickets_of(self.p1))
        ticket = self.ticket()
        ticket.sudo().whatsapp_channel_id = self.conversation()
        self.post_webhook(self.M(id_="wamid.IN2", text="STOP"))
        self.assertEqual(text_of(self.comments(ticket)[-1]), "STOP")
        self.assertEqual(self.meta.calls, [])
