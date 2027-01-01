# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.6 (tests 17-23) and the parts of tests 24, 27 and 28 that need
the acknowledgement and the updates: R40-R46, R70, R72, R73."""

from datetime import datetime

from odoo.exceptions import ValidationError
from odoo.tests import freeze_time, tagged

from odoo.addons.rating.models.rating_data import RATING_NEUTRAL_VALUE

from .common import NOW, WhatsAppHelpdeskCommon

PHONE_P2 = "18095550102"
ACK = "Recibimos su mensaje. Su número de caso es {numero}."
OPT_IN_REASON = "This person has not opted in to WhatsApp messages from Demo Company."


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestUpdates(WhatsAppHelpdeskCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tr = cls._template(
            "Ticket resuelto",
            "utility",
            "Hola {{1}}, dimos por resuelto su caso {{2}}.",
            "300000000000012",
            model="helpdesk.ticket",
            fields={"{{1}}": "partner_id.name", "{{2}}": "number"},
            template_name="ticket_solved",
        )
        cls.to = cls._template(
            "Ticket reabierto",
            "utility",
            "Hola {{1}}, su caso {{2}} está abierto de nuevo.",
            "300000000000013",
            model="helpdesk.ticket",
            fields={"{{1}}": "partner_id.name", "{{2}}": "number"},
            template_name="ticket_reopened",
        )
        cls.tv1 = cls._template(
            "Valoración",
            "utility",
            "Hola {{1}}, valore el caso {{2}}: {{3}}",
            "300000000000014",
            model="helpdesk.ticket",
            fields={"{{1}}": "partner_id.name", "{{2}}": "number", "{{3}}": "number"},
            template_name="ticket_rating",
        )
        cls.tv1.variable_ids.filtered(lambda v: v.name == "{{3}}").write(
            {"value_kind": "rating_link", "field_name": False}
        )

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def first_ticket(self):
        """Test 4: P1's first message opens a ticket."""
        self.post_webhook(self.M())
        return self.tickets_of(self.p1)

    def templates_sent(self):
        return [
            body["template"]["name"]
            for body in self.meta.bodies()
            if body.get("type") == "template"
        ]

    def texts(self):
        return [
            body["text"]["body"]
            for body in self.meta.bodies()
            if body.get("type") == "text"
        ]

    def parameters(self, body=None):
        body = body or self.meta.bodies()[-1]
        return [p["text"] for p in body["template"]["components"][0]["parameters"]]

    def whatsapp_ticket(self, **values):
        """Another ticket of P1 with P1's conversation (a WhatsApp ticket)."""
        ticket = self.ticket(**values)
        ticket.sudo().whatsapp_channel_id = self.conversation()
        return ticket

    # ------------------------------------------------------------------
    # Acknowledgement (R40, R44, R73)
    # ------------------------------------------------------------------
    def test_17_acknowledgement(self):
        """Test 17 (R40, R44): a ticket made by a message is acknowledged
        once, with its number; a ticket of /soporte is not."""
        self.g1.whatsapp_ack_text = ACK
        ticket = self.first_ticket()
        self.assertEqual(
            self.texts(),
            [f"Recibimos su mensaje. Su número de caso es {ticket.number}."],
        )
        self.post_webhook(self.M(id_="wamid.IN2", text="¿Me oyen?"))
        self.assertEqual(len(self.meta.message_calls()), 1)
        # /soporte on a number that keeps conversations only (test 33)
        self.g1.whatsapp_route = "none"
        self.post_webhook(
            self.M(from_=PHONE_P2, id_="wamid.IN20", name="Luis", user_id=False)
        )
        channel = self.conversation(token=PHONE_P2).with_user(self.agent)
        channel.execute_command_soporte(body="/soporte")
        self.assertTrue(self.tickets_of(self.p2))
        self.assertEqual(len(self.meta.message_calls()), 1)

    def test_17_placeholders(self):
        """R44: every placeholder; an unknown one is sent as written."""
        self.c1.write(
            {"street": "Calle Ficticia 10", "street2": False, "city": "Bonao"}
        )
        self.g1.whatsapp_ack_text = "{empresa} ({direccion}) caso {numero} {otro}"
        ticket = self.first_ticket()
        self.assertEqual(
            self.texts(),
            [f"Demo Company (Calle Ficticia 10, Bonao) caso {ticket.number} {{otro}}"],
        )

    def test_28_complaint_period(self):
        """Test 28 (R73): the complaint period follows the acknowledgement in
        the same message."""
        self.g1.write(
            {
                "whatsapp_ack_text": ACK,
                "whatsapp_complaint_notice_mode": "in_ack",
                "whatsapp_complaint_days": 15,
            }
        )
        ticket = self.first_ticket()
        self.assertEqual(
            self.texts(),
            [
                f"Recibimos su mensaje. Su número de caso es {ticket.number}.\n\n"
                "Si desea presentar una reclamación, puede hacerlo por este mismo "
                "medio dentro de 15 días."
            ],
        )

    def test_27_notice_then_acknowledgement(self):
        """Test 27 (R72) with issue #286's rule: the privacy notice and the
        acknowledgement reach the customer in this order, in one message."""
        self.c1.write({"street": "Calle Ficticia 10", "city": "Santo Domingo"})
        self.g1.write(
            {"whatsapp_ack_text": ACK, "whatsapp_privacy_notice_mode": "first_contact"}
        )
        self.post_webhook(
            self.M(from_=PHONE_P2, id_="wamid.IN21", name="Luis", user_id=False)
        )
        ticket = self.tickets_of(self.p2)
        texts = self.texts()
        self.assertEqual(len(texts), 1)
        notice, ack = texts[0].split("\n\n")
        self.assertTrue(notice.startswith("Demo Company usará los datos"))
        self.assertEqual(
            ack, f"Recibimos su mensaje. Su número de caso es {ticket.number}."
        )

    # ------------------------------------------------------------------
    # Updates (R40-R43)
    # ------------------------------------------------------------------
    def test_18_assigned(self):
        """Test 18 (R40, R41): the assignee's name goes to the customer once;
        an empty assignee and a ticket without conversation send nothing."""
        self.g1.whatsapp_update_assigned_template_id = self.ta
        ticket = self.first_ticket().with_user(self.agent)
        ticket.user_id = self.agent2
        self.assertEqual(self.templates_sent(), ["ticket_assigned"])
        self.assertEqual(self.parameters(), ["Ana Pérez", ticket.number, "Marta Díaz"])
        self.assertEqual(self.meta.message_calls()[0]["json"]["to"], "+18095550101")
        message = self.comments(ticket)[-1]
        self.assertIn("Marta Díaz", message.body)
        self.assertEqual(
            self.gateway_notifications(message).notification_status, "sent"
        )
        ticket.user_id = self.agent2
        ticket.user_id = False
        self.assertEqual(len(self.meta.message_calls()), 1)
        by_hand = self.ticket(name="Por teléfono").with_user(self.agent)
        self.assertTrue(self.p1.gateway_channel_ids)
        by_hand.user_id = self.agent2
        self.assertEqual(len(self.meta.message_calls()), 1)

    def test_18_not_at_creation(self):
        """R40: a ticket created with an assignee sends nothing."""
        self.g1.whatsapp_update_assigned_template_id = self.ta
        self.first_ticket()
        self.env["helpdesk.ticket"].create(
            {
                "name": "Nuevo",
                "description": "<p>Nuevo</p>",
                "team_id": self.ts.id,
                "partner_id": self.p1.id,
                "user_id": self.agent2.id,
                "whatsapp_channel_id": self.conversation().id,
            }
        )
        self.assertEqual(self.meta.message_calls(), [])

    def test_19_solved(self):
        """Test 19 (R40): solved in a listed stage; any closed stage when the
        list is empty."""
        self.g1.write(
            {
                "whatsapp_update_solved_template_id": self.tr.id,
                "whatsapp_solved_stage_ids": [(6, 0, self.stage_done.ids)],
            }
        )
        ticket = self.first_ticket().with_user(self.agent)
        ticket.stage_id = self.stage_done
        self.assertEqual(self.templates_sent(), ["ticket_solved"])
        self.assertEqual(self.parameters(), ["Ana Pérez", ticket.number])
        other = self.whatsapp_ticket(name="Otro").with_user(self.agent)
        other.stage_id = self.stage_cancelled
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.g1.whatsapp_solved_stage_ids = False
        third = self.whatsapp_ticket(name="Tercero").with_user(self.agent)
        third.stage_id = self.stage_cancelled
        self.assertEqual(self.templates_sent(), ["ticket_solved", "ticket_solved"])
        # an open stage to another open stage is no event
        fourth = self.whatsapp_ticket(name="Cuarto").with_user(self.agent)
        fourth.stage_id = self.stage_progress
        self.assertEqual(len(self.meta.message_calls()), 2)

    def test_20_reopened(self):
        """Test 20 (R40, R23): reopened by hand, and by a customer message."""
        self.g1.whatsapp_update_reopened_template_id = self.to
        ticket = self.first_ticket().with_user(self.agent)
        ticket.stage_id = self.stage_done
        self.assertEqual(self.meta.message_calls(), [])
        ticket.stage_id = self.stage_progress
        self.assertEqual(self.templates_sent(), ["ticket_reopened"])
        # test 7: a customer message reopens a recently closed ticket
        ticket.sudo().write({"stage_id": self.stage_done.id})
        ticket.sudo().closed_date = datetime(2027, 1, 1, 14)
        with freeze_time("2027-01-04 14:05:00"):
            self.post_webhook(self.M(id_="wamid.IN2"))
        self.assertFalse(ticket.stage_id.closed)
        self.assertEqual(self.templates_sent(), ["ticket_reopened", "ticket_reopened"])
        # the template follows the customer's message on the ticket
        comments = self.comments(ticket)
        self.assertEqual(comments[-1].gateway_type, "whatsapp")
        self.assertIn("abierto de nuevo", comments[-1].body)

    def test_20_one_automatic_message(self):
        """Issue #286: a customer message that reopens a ticket and calls for
        a text (here the privacy notice) gets one automatic message: the
        text."""
        self.g1.write(
            {
                "whatsapp_update_reopened_template_id": self.to.id,
                "whatsapp_privacy_notice_mode": "first_contact",
            }
        )
        x = self.close(self.ticket(), datetime(2027, 1, 1, 14))
        channel = self.env["mail.gateway.whatsapp"]._whatsapp_conversation(
            self.g1, "18095550101", self.p1
        )
        x.sudo().whatsapp_channel_id = channel
        self.post_webhook(self.M())
        self.assertFalse(x.stage_id.closed)
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.assertEqual(self.templates_sent(), [])
        self.assertTrue(self.texts()[0].startswith("Demo Company usará"))

    def test_21_rating(self):
        """Test 21 (R40, R45): after the solved event, a rating request whose
        link opens Community's rating page with the neutral score."""
        self.g1.whatsapp_update_rating_template_id = self.tv1
        ticket = self.first_ticket().with_user(self.agent)
        ticket.stage_id = self.stage_done
        self.assertEqual(self.templates_sent(), ["ticket_rating"])
        link = self.parameters()[2]
        base = ticket.get_base_url()
        prefix = f"{base}/rate/"
        self.assertTrue(link.startswith(prefix), link)
        token, score = link[len(prefix) :].split("/")
        self.assertEqual(int(score), RATING_NEUTRAL_VALUE)
        rating = self.env["rating.rating"].search([("access_token", "=", token)])
        self.assertEqual(rating.res_model, "helpdesk.ticket")
        self.assertEqual(rating.res_id, ticket.id)
        self.assertEqual(rating.partner_id, self.p1)
        ticket.sudo().rating_apply(5, token=token)
        self.assertEqual(rating.rating, 5)
        self.assertEqual(rating.message_id.model, "helpdesk.ticket")
        self.assertEqual(rating.message_id.res_id, ticket.id)
        # solved and rating in the same write, in this order
        self.g1.whatsapp_update_solved_template_id = self.tr
        second = self.whatsapp_ticket(name="Otro").with_user(self.agent)
        second.stage_id = self.stage_done
        self.assertEqual(
            self.templates_sent(), ["ticket_rating", "ticket_solved", "ticket_rating"]
        )

    def test_21_rating_without_contact(self):
        """R45 and section 8: without a contact the link is empty (a space)."""
        self.g1.whatsapp_update_rating_template_id = self.tv1
        ticket = self.first_ticket()
        values = self.tv1.variable_ids._get_variables_value(
            ticket.sudo().with_context(active_test=False)
        )
        self.assertTrue(values["body-{{3}}"].endswith(f"/{RATING_NEUTRAL_VALUE}"))
        nobody = self.ticket(partner_id=False, name="Sin contacto")
        values = self.tv1.variable_ids._get_variables_value(nobody)
        self.assertEqual(values["body-{{3}}"], "")
        self.assertFalse(self.env["rating.rating"].search([("res_id", "=", nobody.id)]))

    def test_22_once_per_minute(self):
        """Test 22 (R42): solved, reopened and solved again within the same
        second sends one solved update."""
        self.g1.write(
            {
                "whatsapp_update_solved_template_id": self.tr.id,
                "whatsapp_solved_stage_ids": [(6, 0, self.stage_done.ids)],
            }
        )
        ticket = self.first_ticket().with_user(self.agent)
        ticket.stage_id = self.stage_done
        ticket.stage_id = self.stage_progress
        ticket.stage_id = self.stage_done
        self.assertEqual(self.templates_sent(), ["ticket_solved"])
        with freeze_time("2027-01-04 14:01:01"):
            ticket.stage_id = self.stage_progress
            ticket.stage_id = self.stage_done
        self.assertEqual(self.templates_sent(), ["ticket_solved", "ticket_solved"])

    def test_23_meta_error(self):
        """Test 23 (R43): an error of Meta leaves a failed notification and
        never stops the user's change."""
        self.g1.whatsapp_update_assigned_template_id = self.ta
        ticket = self.first_ticket().with_user(self.agent)
        self.meta.queue_error(131026, "Message undeliverable", "Receiver is incapable")
        ticket.user_id = self.agent2
        self.assertEqual(ticket.user_id, self.agent2)
        notification = self.gateway_notifications(self.comments(ticket)[-1])
        self.assertEqual(notification.notification_status, "exception")
        self.assertTrue(notification.failure_reason.startswith("[131026]"))

    def test_24_updates_and_the_basis(self):
        """Test 24 (R70, R43): an update to a customer without recorded
        opt-in is sent under the basis ``service_relationship``, and blocked
        with the base's reason under ``recorded_opt_in``."""
        self.g1.whatsapp_update_assigned_template_id = self.ta
        self.post_webhook(
            self.M(from_=PHONE_P2, id_="wamid.IN20", name="Luis", user_id=False)
        )
        t2 = self.tickets_of(self.p2).with_user(self.agent)
        t2.user_id = self.agent2
        self.assertEqual(self.templates_sent(), ["ticket_assigned"])
        self.g1.write(
            {
                "whatsapp_update_consent_basis": "recorded_opt_in",
                "whatsapp_consent_policy": "all_templates",
            }
        )
        with freeze_time("2027-01-04 14:05:00"):
            t2.user_id = self.agent
        self.assertEqual(len(self.meta.message_calls()), 1)
        notification = self.gateway_notifications(self.comments(t2)[-1])
        self.assertEqual(notification.notification_status, "exception")
        self.assertEqual(notification.failure_reason, OPT_IN_REASON)

    def test_gate_no_update(self):
        """Section 12: no update before the legal choices are made."""
        self.g1.whatsapp_update_assigned_template_id = self.ta
        ticket = self.first_ticket().with_user(self.agent)
        self.env.cr.execute(
            "UPDATE mail_gateway SET whatsapp_complaint_notice_mode = NULL "
            "WHERE id = %s",
            (self.g1.id,),
        )
        self.g1.invalidate_recordset()
        ticket.user_id = self.agent2
        self.assertEqual(self.meta.message_calls(), [])

    # ------------------------------------------------------------------
    # Settings (R40, R44, R46)
    # ------------------------------------------------------------------
    def test_40_templates_of_the_gateway(self):
        """R40: update templates are ticket templates of the same gateway."""
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_update_assigned_template_id = self.t1
        g2 = self.env["mail.gateway"].create(
            {"name": "Otro", "gateway_type": "whatsapp", "token": "OTHER"}
        )
        other = self._template(
            "Ajeno",
            "utility",
            "Hola {{1}}.",
            "300000000000031",
            model="helpdesk.ticket",
            fields={"{{1}}": "number"},
            gateway=g2,
            template_name="foreign",
        )
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_update_solved_template_id = other
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_solved_stage_ids = self.stage_progress
        self.g1.whatsapp_update_solved_template_id = self.tr

    def test_44_default_text(self):
        """R44, R74: the default acknowledgement is Spanish."""
        gateway = self.env["mail.gateway"].create(
            {"name": "Nuevo", "gateway_type": "whatsapp", "token": "NEW"}
        )
        self.assertEqual(
            gateway.whatsapp_ack_text,
            "Recibimos su mensaje. Su número de caso es {numero}. Le responderemos "
            "por esta vía.",
        )

    def test_46_templates_render_on_an_empty_ticket(self):
        """R46 and issue #242: each update template, and the demo ones when
        loaded, renders on a ticket whose optional fields are empty."""
        ticket = self.env["helpdesk.ticket"].create(
            {"name": "Vacío", "description": "<p>Vacío</p>", "partner_id": False}
        )
        templates = self.ta | self.tr | self.to | self.tv1
        for xmlid in (
            "template_demo_ticket_assigned",
            "template_demo_ticket_solved",
            "template_demo_ticket_reopened",
            "template_demo_ticket_rating",
        ):
            demo = self.env.ref(
                f"mail_gateway_whatsapp_helpdesk.{xmlid}", raise_if_not_found=False
            )
            if demo:
                self.assertEqual(demo.state, "draft")
                self.assertEqual(demo.model, "helpdesk.ticket")
                self.assertEqual(demo.category, "utility")
                templates |= demo
        for template in templates:
            body = template.with_context(default_res_id=ticket.id).render_body_message()
            self.assertTrue(body)
            components = template.with_context(
                default_res_id=ticket.id
            ).prepare_value_to_send()
            self.assertTrue(components)

    def test_45_rating_link_kind(self):
        """R45: the rating link is a variable kind of any model's template,
        without a field."""
        variable = self.t1.variable_ids[:1]
        variable.write({"value_kind": "rating_link", "field_name": False})
        self.assertEqual(variable.value_kind, "rating_link")
        # a contact rates nobody: no contact to ask, so an empty value
        self.assertEqual(variable._get_variables_value(self.p1)["body-{{1}}"], "")
