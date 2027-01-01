# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.11 (tours 41 and 42): R10, R12, R14, R26, as an agent who reads
Spanish (es_DO), so that the tours see the spec's texts."""

from odoo.tests import freeze_time, tagged

from .common import NOW, WhatsAppHelpdeskCommon, text_of


@tagged("post_install", "-at_install")
# The clock starts at NOW and runs, so that the browser can be stopped at the end
@freeze_time(NOW, tick=True)
class TestTour(WhatsAppHelpdeskCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["mail_gateway_whatsapp_document", "mail_gateway_whatsapp_helpdesk"],
            ["es_DO"],
            overwrite=True,
        )
        (cls.agent | cls.admin2).write({"lang": "es_DO"})

    def test_41_reply_from_ticket(self):
        """Tour 41: an agent answers from the ticket of test 4."""
        self.post_webhook(self.M())
        ticket = self.tickets_of(self.p1)
        self.start_tour(
            f"/odoo/action-helpdesk_mgmt.helpdesk_ticket_action/{ticket.id}",
            "whatsapp_helpdesk_reply",
            login="wa_agent",
        )
        message = self.comments(ticket)[-1]
        self.assertEqual(text_of(message), "Ya lo revisamos")
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.assertEqual(
            self.gateway_notifications(message).notification_status, "sent"
        )

    def test_42_soporte_in_discuss(self):
        """Tour 42: an agent types /soporte in P2's conversation and opens the
        ticket from the note (on a number that keeps conversations only, so
        that the message made no ticket)."""
        self.g1.whatsapp_route = "none"
        self.post_webhook(
            self.M(
                from_="18095550102",
                id_="wamid.IN20",
                text="Mi pedido no llegó",
                name="Luis",
                user_id=False,
            )
        )
        channel = self.conversation(token="18095550102")
        self.assertFalse(self.tickets_of(self.p2))
        self.start_tour(
            f"/odoo/action-mail.action_discuss?active_id=discuss.channel_{channel.id}",
            "whatsapp_helpdesk_command",
            login="wa_agent",
        )
        ticket = self.tickets_of(self.p2)
        self.assertEqual(len(ticket), 1)
        self.assertEqual(channel.whatsapp_document_id, ticket.id)
        self.assertFalse(self.meta.message_calls())

    def test_gateway_form(self):
        """Section 6: on the gateway form, the support group appears with the
        route "support" (R2, R23); the administrator names the team."""
        self.g1.write({"whatsapp_route": "none", "whatsapp_ticket_team_id": False})
        self.admin2.group_ids |= self.env.ref("helpdesk_mgmt.group_helpdesk_manager")
        self.start_tour(
            f"/odoo/action-mail_gateway.mail_gateway_act_window/{self.g1.id}",
            "whatsapp_helpdesk_gateway",
            login="wa_admin2",
        )
        self.assertEqual(self.g1.whatsapp_route, "support")
        self.assertEqual(self.g1.whatsapp_ticket_team_id, self.ts)

    def test_legal_choices(self):
        """Section 6, test 26 (R70-R73, R71): the administrator makes a legal
        choice on the gateway form, sees who made it and opens the log; R50-R52:
        and sets the opening hours."""
        calendar = self.env["resource.calendar"].create(
            {"name": "Horario de soporte", "company_id": self.c1.id}
        )
        self.g1.whatsapp_closed_hours_text = (
            "Gracias por escribirnos. Estamos fuera de horario y le responderemos "
            "a partir del {apertura}."
        )
        self.start_tour(
            f"/odoo/action-mail_gateway.mail_gateway_act_window/{self.g1.id}",
            "whatsapp_helpdesk_legal",
            login="wa_admin2",
        )
        self.assertEqual(self.g1.whatsapp_privacy_notice_mode, "first_contact")
        self.assertEqual(self.g1.whatsapp_privacy_notice_mode_by, self.admin2)
        self.assertEqual(self.g1.whatsapp_update_assigned_template_id, self.ta)
        self.assertEqual(self.g1.whatsapp_support_calendar_id, calendar)

    def test_block_and_unblock(self):
        """Section 6, test 37 (R56): an agent blocks the number of a ticket
        from its action menu; a manager unblocks it on the consent."""
        self.post_webhook(self.M())
        ticket = self.tickets_of(self.p1)
        self.start_tour(
            f"/odoo/action-helpdesk_mgmt.helpdesk_ticket_action/{ticket.id}",
            "whatsapp_helpdesk_block",
            login="wa_agent",
        )
        self.assertTrue(self.k1.support_blocked)
        self.assertEqual(self.k1.support_block_reason, "Mensajes ofensivos")
        self.assertEqual(self.k1.support_block_user_id, self.agent)
        self.manager.lang = "es_DO"
        self.start_tour(
            "/odoo/action-mail_gateway_whatsapp_document.mail_whatsapp_consent_action/"
            f"{self.k1.id}",
            "whatsapp_helpdesk_unblock",
            login="wa_manager",
        )
        self.assertFalse(self.k1.support_blocked)

    def test_ticket_views(self):
        """Section 6: the ticket list shows the last WhatsApp message, filters
        the WhatsApp tickets, and the kanban card has the icon (R13, R15)."""
        self.post_webhook(self.M())
        self.ticket(self.p2, name="Impresora rota")
        self.start_tour(
            "/odoo/action-helpdesk_mgmt.helpdesk_ticket_action",
            "whatsapp_helpdesk_ticket_views",
            login="wa_agent",
        )
