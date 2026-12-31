# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Sections 10.3 (test 3, last part) and 10.7 (tests 24-28): R5, R70-R76, and
the gate of section 12 (no automatic text before the legal choices)."""

from datetime import datetime

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import freeze_time, tagged

from .common import LEGAL, NOW, WhatsAppHelpdeskCommon

PHONE_P2 = "18095550102"
NOTICE = (
    "Demo Company usará los datos de esta conversación para atender su solicitud "
    "y los guardará en su sistema de atención al cliente. Responsable: Demo "
    "Company, Calle Ficticia 10, Santo Domingo. Puede pedir acceso, corrección o "
    "eliminación de sus datos respondiendo a este chat."
)
OPT_IN_REASON = "This person has not opted in to WhatsApp messages from Demo Company."
OPT_OUT_REASON = "This person opted out of WhatsApp messages from Demo Company."


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestLegal(WhatsAppHelpdeskCommon):
    def message_of_p2(self, id_="wamid.IN20", text="Hola"):
        return self.M(from_=PHONE_P2, id_=id_, text=text, name="Luis", user_id=False)

    def composer_of(self, ticket, template):
        composer = self.composer(ticket, template_id=template.id)
        composer.onchange_template_id()
        return composer

    def texts(self):
        return [
            body["text"]["body"]
            for body in self.meta.bodies()
            if body.get("type") == "text"
        ]

    # ------------------------------------------------------------------
    # R5, R71: the choices on the gateway
    # ------------------------------------------------------------------
    def test_03_support_needs_the_choices(self):
        """Test 3, last part (R5): a support gateway cannot be saved until
        the three legal choices have a value; each missing one is named."""
        values = {
            "name": "Soporte 2",
            "gateway_type": "whatsapp",
            "token": "OTHER",
            "company_id": self.c1.id,
            "whatsapp_route": "support",
            "whatsapp_ticket_team_id": self.ts.id,
        }
        Gateway = self.env["mail.gateway"]
        with self.assertRaises(ValidationError) as error:
            Gateway.create(
                dict(values, **dict(LEGAL, whatsapp_update_consent_basis=False)),
            )
        self.assertIn("Basis for ticket notices", str(error.exception))
        self.assertNotIn("Privacy notice", str(error.exception))
        with self.assertRaises(ValidationError) as error:
            Gateway.create(values)
        for label in ("Basis for ticket notices", "Privacy notice", "Complaint period"):
            self.assertIn(label, str(error.exception))
        gateway = Gateway.create(dict(values, **LEGAL))
        self.assertFalse(gateway.whatsapp_legal_missing)
        # a choice cannot be emptied while the number serves support...
        with self.assertRaises(ValidationError):
            gateway.whatsapp_privacy_notice_mode = False
        # ...but may be with another route, and the route needs it again
        gateway.write({"whatsapp_route": "none", "whatsapp_privacy_notice_mode": False})
        with self.assertRaises(ValidationError):
            gateway.whatsapp_route = "support"
        # other routes never need the choices
        Gateway.create(dict(values, whatsapp_route="none", token="OTHER2"))

    def test_26_record_of_each_choice(self):
        """Test 26 (R71, R62): who chose and when, and a log line per choice
        that nobody can change or delete."""
        self.assertEqual(
            self.g1.whatsapp_update_consent_basis_by, self.env.ref("base.user_admin")
        )
        self.assertEqual(
            self.g1.whatsapp_update_consent_basis_date, datetime(2027, 1, 1, 12)
        )
        Log = self.env["mail.gateway.legal.choice"]
        self.assertEqual(
            sorted(Log.search([("gateway_id", "=", self.g1.id)]).mapped("setting")),
            ["complaint_notice_mode", "privacy_notice_mode", "update_consent_basis"],
        )
        gateway = self.g1.with_user(self.admin2)
        gateway.whatsapp_privacy_notice_mode = "first_contact"
        self.assertEqual(self.g1.whatsapp_privacy_notice_mode_by, self.admin2)
        self.assertEqual(
            self.g1.whatsapp_privacy_notice_mode_date, datetime(2027, 1, 4, 14)
        )
        self.assertEqual(
            gateway.whatsapp_privacy_notice_mode_chosen,
            "Chosen by Admin Dos on 04/01/2027 10:00",
        )
        line = Log.search(
            [("gateway_id", "=", self.g1.id), ("setting", "=", "privacy_notice_mode")],
            order="id desc",
            limit=1,
        )
        self.assertRecordValues(
            line,
            [
                {
                    "gateway_id": self.g1.id,
                    "setting": "privacy_notice_mode",
                    "value": "first_contact",
                    "user_id": self.admin2.id,
                    "date": datetime(2027, 1, 4, 14),
                    "company_id": self.c1.id,
                }
            ],
        )
        self.assertTrue(line.value_label)
        self.assertTrue(line.source)
        first = line.read(["value", "value_label", "source", "date"])
        with freeze_time("2027-01-04 15:00:00"):
            gateway.whatsapp_privacy_notice_mode = "elsewhere"
        lines = Log.search(
            [("gateway_id", "=", self.g1.id), ("setting", "=", "privacy_notice_mode")],
            order="id",
        )
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[-1].value, "elsewhere")
        self.assertEqual(line.read(["value", "value_label", "source", "date"]), first)
        # back to a former value is a choice too
        gateway.whatsapp_privacy_notice_mode = "first_contact"
        self.assertEqual(Log.search_count([("gateway_id", "=", self.g1.id)]), 6)
        # R62: read by administrators and helpdesk managers, written by nobody
        with self.assertRaises(AccessError):
            Log.with_user(self.agent).search([]).read(["value"])
        self.assertTrue(
            Log.with_user(self.manager).search([("gateway_id", "=", self.g1.id)])
        )
        for user in (self.admin2, self.manager):
            with self.assertRaises(AccessError):
                line.with_user(user).write({"value": "elsewhere"})
            with self.assertRaises(AccessError):
                line.with_user(user).unlink()
            with self.assertRaises(AccessError):
                Log.with_user(user).create(
                    {"gateway_id": self.g1.id, "setting": "privacy_notice_mode"}
                )
        action = gateway.action_whatsapp_legal_history()
        self.assertEqual(action["res_model"], "mail.gateway.legal.choice")
        self.assertEqual(
            Log.search(action["domain"]), Log.search([("gateway_id", "=", self.g1.id)])
        )

    def test_choices_show_their_sources(self):
        """Section 7.2: each choice lists its options with their source, in
        the order of the spec."""
        options = self.g1._whatsapp_legal_options("update_consent_basis")
        self.assertEqual(
            [value for value, _label, _source in options],
            ["recorded_opt_in", "service_relationship"],
        )
        self.assertEqual(
            [
                value
                for value, _l, _s in self.g1._whatsapp_legal_options(
                    "privacy_notice_mode"
                )
            ],
            ["first_contact", "elsewhere"],
        )
        self.assertEqual(
            [
                value
                for value, _l, _s in self.g1._whatsapp_legal_options(
                    "complaint_notice_mode"
                )
            ],
            ["in_ack", "not_in_ack"],
        )
        sources = self.g1.whatsapp_privacy_notice_mode_sources
        self.assertIn("Law 172-13, art. 5, numeral 3.", sources)
        self.assertIn("Law 172-13, art. 27, numeral 4", sources)
        # nothing is chosen for a new gateway (section 7.2: no default)
        gateway = self.env["mail.gateway"].create(
            {"name": "Nuevo", "gateway_type": "whatsapp", "token": "NEW"}
        )
        self.assertFalse(gateway.whatsapp_update_consent_basis)
        self.assertFalse(gateway.whatsapp_privacy_notice_mode)
        self.assertFalse(gateway.whatsapp_complaint_notice_mode)
        self.assertFalse(gateway.whatsapp_update_consent_basis_chosen)

    # ------------------------------------------------------------------
    # R70, R76: basis for ticket updates
    # ------------------------------------------------------------------
    def test_24_service_relationship(self):
        """Test 24 (R70, R76): a utility template sent from a WhatsApp ticket
        whose customer wrote needs no recorded opt-in under the basis
        ``service_relationship``; it does under ``recorded_opt_in``; an
        opt-out blocks under both."""
        self.post_webhook(self.message_of_p2())
        t2 = self.tickets_of(self.p2)
        self.assertEqual(len(t2), 1)
        self.assertFalse(
            self.env["mail.whatsapp.consent"]
            ._whatsapp_find(self.c1, "+18095550102", False)
            .state
        )
        composer = self.composer_of(t2, self.ta)
        self.assertFalse(composer.block_reason)
        composer.action_send_whatsapp()
        self.env.invalidate_all()
        self.assertEqual(self.meta.bodies()[-1]["template"]["name"], "ticket_assigned")
        sent = self.gateway_notifications(self.comments(t2)[-1])
        self.assertEqual(sent.notification_status, "sent")
        # the same basis on the send itself (as updates and retries use it)
        self.g1.whatsapp_update_consent_basis = "recorded_opt_in"
        self.g1.whatsapp_consent_policy = "all_templates"
        composer = self.composer_of(t2, self.ta)
        self.assertEqual(composer.block_reason, OPT_IN_REASON)
        with self.assertRaises(UserError), self.assertNoCall():
            composer.action_send_whatsapp()
        # an opt-out blocks under both bases (R76)
        self.k1.state = "opt_out"
        self.post_webhook(self.M(id_="wamid.IN21"))
        t1 = self.tickets_of(self.p1)
        for basis in ("recorded_opt_in", "service_relationship"):
            self.g1.whatsapp_update_consent_basis = basis
            composer = self.composer_of(t1, self.ta)
            self.assertEqual(composer.block_reason, OPT_OUT_REASON)

    def test_24_deliver_checks_the_basis(self):
        """R70 on the send path (updates, retries): the block reason Meta's
        send gets for a ticket message depends on the basis."""
        self.post_webhook(self.message_of_p2())
        t2 = self.tickets_of(self.p2)
        self.send_template(t2, self.ta)
        message = self.comments(t2)[-1]
        notification = self.gateway_notifications(message)
        self.assertEqual(notification.notification_status, "sent")
        # a retry under the other basis is blocked by the base's check
        self.g1.whatsapp_update_consent_basis = "recorded_opt_in"
        channel_notification = message.gateway_message_ids.notification_ids.filtered(
            lambda n: n.notification_type == "gateway"
        )
        with self.assertNoCall():
            self.env["mail.gateway.whatsapp"]._whatsapp_deliver(
                self.g1, channel_notification, self.ta, retry=True
            )
        self.assertEqual(channel_notification.notification_status, "exception")
        self.assertEqual(channel_notification.failure_reason, OPT_IN_REASON)

    def test_25_other_documents(self):
        """Test 25 (R70): the basis covers neither a ticket without
        conversation nor a marketing template."""
        self.post_webhook(self.message_of_p2())
        t2 = self.tickets_of(self.p2)
        by_hand = self.ticket(self.p2, name="Por teléfono")
        composer = self.composer_of(by_hand, self.ta)
        self.assertEqual(composer.block_reason, OPT_IN_REASON)
        with self.assertRaises(UserError), self.assertNoCall():
            composer.action_send_whatsapp()
        marketing = self._template(
            "Oferta de soporte",
            "marketing",
            "Hola {{1}}, renueve su plan.",
            "300000000000021",
            model="helpdesk.ticket",
            fields={"{{1}}": "partner_id.name"},
            template_name="support_offer",
        )
        composer = self.composer_of(t2, marketing)
        self.assertEqual(composer.block_reason, OPT_IN_REASON)
        # a ticket whose conversation has no message of the customer
        self.env["mail.message"].search(
            [
                ("model", "=", "discuss.channel"),
                ("res_id", "=", t2.whatsapp_channel_id.id),
                ("whatsapp_wamid", "!=", False),
            ]
        ).unlink()
        composer = self.composer_of(t2, self.ta)
        self.assertEqual(composer.block_reason, OPT_IN_REASON)

    # ------------------------------------------------------------------
    # R72, R75: privacy notice
    # ------------------------------------------------------------------
    def privacy_on(self):
        self.c1.write({"street": "Calle Ficticia 10", "city": "Santo Domingo"})
        self.g1.whatsapp_privacy_notice_mode = "first_contact"

    def test_27_privacy_notice(self):
        """Test 27 (R72, R75): the first message of an identity gets the
        notice once, in Spanish, with the company's name and address; its
        consent keeps the date and no state."""
        self.privacy_on()
        self.post_webhook(self.message_of_p2("wamid.IN21"))
        self.assertTrue(self.tickets_of(self.p2))
        self.assertEqual(self.texts(), [NOTICE])
        self.assertEqual(self.meta.message_calls()[0]["json"]["to"], "+18095550102")
        consent = self.env["mail.whatsapp.consent"]._whatsapp_find(
            self.c1, "+18095550102", False
        )
        self.assertEqual(consent.privacy_notice_date, datetime(2027, 1, 4, 14))
        self.assertFalse(consent.state)
        # the notice is kept on the ticket, as a WhatsApp message of it
        ticket = self.tickets_of(self.p2)
        self.assertIn("Responsable: Demo Company", self.comments(ticket)[-1].body)
        self.post_webhook(self.message_of_p2("wamid.IN22"))
        self.assertEqual(len(self.meta.message_calls()), 1)
        # another number of the same company does not send it again
        g3 = self.env["mail.gateway"].create(
            {
                "name": "Soporte 3",
                "gateway_type": "whatsapp",
                "token": "THIRD",
                "whatsapp_from_phone": "100000000000003",
                "whatsapp_account_id": "200000000000001",
                "company_id": self.c1.id,
                "webhook_user_id": self.hook.id,
                "whatsapp_route": "support",
                "whatsapp_ticket_team_id": self.ts.id,
                **dict(LEGAL, whatsapp_privacy_notice_mode="first_contact"),
            }
        )
        self.post_webhook(
            self.M(
                from_=PHONE_P2,
                id_="wamid.IN23",
                name="Luis",
                user_id=False,
                phone_number_id=g3.whatsapp_from_phone,
            )
        )
        self.assertEqual(len(self.meta.message_calls()), 1)

    def test_27_empty_address(self):
        """R44: empty parts of the address are left out."""
        self.g1.whatsapp_privacy_notice_mode = "first_contact"
        self.c1.write({"street": False, "street2": False, "city": "Santiago"})
        self.post_webhook(self.message_of_p2())
        self.assertIn("Responsable: Demo Company, Santiago. Puede", self.texts()[0])

    def test_privacy_never_after_opt_out(self):
        """R76 and issue #286: no automatic text after an opt-out, nor for the
        opt-out message itself, nor for a blocked or keyword message."""
        self.privacy_on()
        self.post_webhook(self.M(text="BAJA"))
        self.assertEqual(self.k1.state, "opt_out")
        self.assertEqual(self.texts(), [])
        self.post_webhook(self.M(id_="wamid.IN2", text="Mi equipo no enciende"))
        self.assertTrue(self.tickets_of(self.p1))
        self.assertEqual(self.texts(), [])

    def test_gate_without_choices(self):
        """Section 12: a support gateway whose choices are missing (set to
        support before step 6) creates tickets but sends nothing, and its
        form says so."""
        self.privacy_on()
        self.env.cr.execute(
            "UPDATE mail_gateway SET whatsapp_update_consent_basis = NULL "
            "WHERE id = %s",
            (self.g1.id,),
        )
        self.g1.invalidate_recordset()
        self.assertTrue(self.g1.whatsapp_legal_missing)
        self.post_webhook(self.message_of_p2())
        self.assertTrue(self.tickets_of(self.p2))
        self.assertEqual(self.meta.calls, [])
        # nor does the basis relax the consent check
        composer = self.composer_of(self.tickets_of(self.p2), self.ta)
        self.assertEqual(composer.block_reason, OPT_IN_REASON)

    def test_28_complaint_days_required(self):
        """Test 28, first part (R73): stating the complaint period needs the
        number of days."""
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_complaint_notice_mode = "in_ack"
        with self.assertRaises(ValidationError):
            self.g1.write(
                {
                    "whatsapp_complaint_notice_mode": "in_ack",
                    "whatsapp_complaint_days": 0,
                }
            )
        self.g1.write(
            {"whatsapp_complaint_notice_mode": "in_ack", "whatsapp_complaint_days": 15}
        )
        self.assertEqual(self.g1.whatsapp_complaint_days, 15)

    def test_default_texts(self):
        """R72, R73, R74: the default texts sent to customers are Spanish."""
        gateway = self.env["mail.gateway"].create(
            {"name": "Nuevo", "gateway_type": "whatsapp", "token": "NEW"}
        )
        self.assertEqual(
            gateway.whatsapp_privacy_notice_text,
            "{empresa} usará los datos de esta conversación para atender su "
            "solicitud y los guardará en su sistema de atención al cliente. "
            "Responsable: {empresa}, {direccion}. Puede pedir acceso, corrección o "
            "eliminación de sus datos respondiendo a este chat.",
        )
        self.assertEqual(
            gateway.whatsapp_complaint_text,
            "Si desea presentar una reclamación, puede hacerlo por este mismo medio "
            "dentro de {dias} días.",
        )
