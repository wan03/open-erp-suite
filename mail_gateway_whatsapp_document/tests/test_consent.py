# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec 10.4 and 10.9: consent (R30-R40, R72)."""

from datetime import datetime

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError
from odoo.tests import freeze_time, new_test_user, tagged
from odoo.tools import mute_logger

from .common import WhatsAppCommon

NOT_OPTED_IN = "This person has not opted in to WhatsApp messages from Demo Company."
OPTED_OUT = "This person opted out of WhatsApp messages from Demo Company."
STOPPED = "This person stopped marketing messages in WhatsApp."


@tagged("post_install", "-at_install")
@freeze_time("2026-12-01 12:00:00")
class TestConsent(WhatsAppCommon):
    def consent(self, phone, company=None):
        return self.env["mail.whatsapp.consent"].search(
            [
                ("phone_sanitized", "=", phone),
                ("company_id", "=", (company or self.c1).id),
            ]
        )

    def test_17_record_opt_in(self):
        """Test 17 (R32, R33, R34, R35): no consent blocks a template; recording
        the opt-in by hand unblocks it."""
        composer = self.composer(self.p2, template_id=self.t1.id)
        composer.onchange_template_id()
        self.assertEqual(composer.consent_summary, "No consent recorded")
        self.assertEqual(composer.block_reason, NOT_OPTED_IN)
        with self.assertNoCall(), self.assertRaises(UserError):
            composer.action_send_whatsapp()
        action = composer.action_record_opt_in()
        self.assertEqual(action["res_model"], "whatsapp.consent.record")
        wizard = (
            self.env["whatsapp.consent.record"]
            .with_user(self.agent)
            .with_context(**action["context"])
            .create({"source": "in_person", "note": "Firmó en tienda"})
        )
        back = wizard.action_confirm()
        self.assertEqual(back["res_model"], "whatsapp.composer")
        self.assertEqual(back["res_id"], composer.id)
        consent = self.consent("+18095550102")
        self.assertEqual(consent.state, "opt_in")
        self.assertEqual(consent.source, "in_person")
        self.assertEqual(consent.note, "Firmó en tienda")
        self.assertEqual(consent.change_user_id, self.agent)
        self.assertEqual(consent.change_date, datetime(2026, 12, 1, 12))
        self.assertEqual(consent.partner_id, self.p2)
        composer.invalidate_recordset()
        self.assertFalse(composer.block_reason)
        self.assertTrue(composer.consent_summary.startswith("Opted in on "))
        composer.action_send_whatsapp()
        self.assertEqual(len(self.meta.message_calls()), 1)

    def test_18_marketing_policy(self):
        """Test 18 (R32): under the marketing policy a utility template needs no
        opt-in, a marketing one does."""
        self.g1.whatsapp_consent_policy = "marketing"
        self.send_template(self.p2, self.t1)
        self.assertEqual(len(self.meta.message_calls()), 1)
        composer = self.composer(self.p2, template_id=self.t2.id)
        self.assertEqual(composer.block_reason, NOT_OPTED_IN)

    def test_19_opt_out(self):
        """Test 19 (R32, R34): an opt-out blocks every template under both
        policies, but not free text inside the window."""
        self.k1.state = "opt_out"
        for policy in ("all_templates", "marketing"):
            self.g1.whatsapp_consent_policy = policy
            for template in (self.t1, self.t2):
                composer = self.composer(self.p1, template_id=template.id)
                self.assertEqual(composer.block_reason, OPTED_OUT)
        self.post_webhook(self.M())
        composer = self.composer(self.p1, body="Gracias por escribir")
        self.assertFalse(composer.block_reason)
        composer.action_send_whatsapp()
        self.assertEqual(self.meta.bodies()[-1]["type"], "text")

    def test_20_server_action(self):
        """Test 20 (R34): a server action is blocked by consent too."""
        action = self.env["ir.actions.server"].create(
            {
                "name": "WhatsApp T1",
                "model_id": self.env["ir.model"]._get_id("res.partner"),
                "state": "whatsapp",
                "whatsapp_gateway_id": self.g1.id,
                "whatsapp_template_id": self.t1.id,
                "whatsapp_partner": "{{ object.id }}",
            }
        )
        with self.assertNoCall():
            action.with_context(active_model="res.partner", active_id=self.p2.id).run()
        self.env.invalidate_all()
        message = self.comments(self.p2)[-1]
        notification = self.gateway_notifications(message)
        self.assertEqual(notification.notification_status, "exception")
        self.assertFalse(notification.whatsapp_error_code)
        self.assertEqual(notification.failure_reason, NOT_OPTED_IN)

    def test_21_keywords(self):
        """Test 21 (R36): keywords change the consent; only the whole text
        counts."""
        self.post_webhook(self.M(text=" baja."))
        self.assertEqual(self.k1.state, "opt_out")
        self.assertEqual(self.k1.source, "customer_message")
        self.assertEqual(self.k1.change_date, datetime(2026, 12, 1, 10))
        channel = self.conversation()
        self.assertIn("baja.", self.comments(channel)[0].body)
        self.assertFalse(self.meta.message_calls())
        self.g1.whatsapp_optout_reply = "Listo, no le escribiremos más."
        self.k1.state = "opt_in"
        self.post_webhook(self.M(id_="wamid.IN50", text="Baja"))
        self.assertEqual(self.k1.state, "opt_out")
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.assertEqual(
            self.meta.bodies()[0]["text"]["body"], "Listo, no le escribiremos más."
        )
        self.k1.state = "opt_in"
        self.post_webhook(self.M(id_="wamid.IN6", text="baja por favor"))
        self.assertEqual(self.k1.state, "opt_in")
        button = self.message(id_="wamid.IN51", text=None)
        button.update({"type": "button", "button": {"text": "STOP", "payload": "x"}})
        self.post_webhook(
            self.envelope({"contacts": [self.contact()], "messages": [button]})
        )
        self.assertEqual(self.k1.state, "opt_out")
        self.post_webhook(self.M(id_="wamid.IN7", text="Alta"))
        self.assertEqual(self.k1.state, "opt_in")
        self.assertEqual(self.k1.source, "customer_message")

    def test_21b_keyword_creates_consent(self):
        """R36: a keyword from someone without consent creates one."""
        self.post_webhook(
            self.M(from_="18095550102", text="STOP", user_id="DO.1000000000000000002")
        )
        consent = self.consent("+18095550102")
        self.assertEqual(consent.state, "opt_out")
        self.assertEqual(consent.whatsapp_user_id, "DO.1000000000000000002")

    def _preferences(self, value, wa_id="18095550101"):
        return self.envelope(
            {
                "messaging_product": "whatsapp",
                "user_preferences": [
                    {
                        "wa_id": wa_id,
                        "user_id": "DO.1000000000000000001",
                        "category": "marketing_messages",
                        "value": value,
                        "detail": "User requested to stop marketing messages",
                        "timestamp": 1796119200,
                    }
                ],
            },
            field="user_preferences",
        )

    def test_22_user_preferences(self):
        """Test 22 (R37): Meta's marketing preference stops marketing
        templates only."""
        self.assertEqual(self.post_webhook(self._preferences("stop")).status_code, 200)
        self.assertTrue(self.k1.marketing_stopped)
        self.assertEqual(self.k1.source, "whatsapp_setting")
        self.assertEqual(self.k1.state, "opt_in")
        self.assertEqual(
            self.composer(self.p1, template_id=self.t2.id).block_reason, STOPPED
        )
        self.send_template(self.p1, self.t1)
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.post_webhook(self._preferences("resume"))
        self.assertFalse(self.k1.marketing_stopped)
        self.post_webhook(self._preferences("stop", wa_id="18095550177"))
        consent = self.consent("+18095550177")
        self.assertTrue(consent.marketing_stopped)
        self.assertFalse(consent.state)

    def test_23_failed_131050(self):
        """Test 23 (R38, R51): a failed status 131050 stops marketing."""
        self.send_template(self.p1, self.t2)
        errors = [
            {
                "code": 131050,
                "title": "Unable to deliver the message. This recipient has chosen "
                "to stop receiving marketing messages on WhatsApp from your "
                "business.",
                "message": "Unable to deliver the message.",
                "error_data": {"details": "Recipient stopped marketing"},
            }
        ]
        self.post_webhook(self.S("wamid.OUT1", "failed", errors))
        notifications = self.env["mail.notification"].search(
            [("gateway_message_id", "=", "wamid.OUT1")]
        )
        self.assertEqual(len(notifications), 2)
        for notification in notifications:
            self.assertEqual(notification.notification_status, "exception")
            self.assertEqual(notification.whatsapp_error_code, 131050)
            self.assertEqual(
                notification.failure_reason, "[131050] Recipient stopped marketing"
            )
            self.assertFalse(notification.whatsapp_next_retry_date)
        self.assertTrue(self.k1.marketing_stopped)
        self.assertEqual(self.k1.source, "delivery_error")

    def test_24_multi_company(self):
        """Test 24 (R72): consents only count for their own company."""
        g2 = self.g1.copy(
            {
                "name": "Second",
                "token": "TEST-TOKEN-2",
                "webhook_key": "wa-test-key-2",
                "whatsapp_from_phone": "100000000000002",
                "company_id": self.c2.id,
                "integrated_webhook_state": "integrated",
            }
        )
        self.k1.state = "opt_out"
        self.env["mail.whatsapp.consent"].create(
            {
                "company_id": self.c2.id,
                "phone_sanitized": "+18095550101",
                "state": "opt_in",
                "source": "other",
            }
        )
        t_c2 = self._template(
            "Pedido C2",
            "utility",
            "Hola {{1}}, su pedido está listo.",
            "300000000000021",
            gateway=g2,
        )
        agent_c2 = new_test_user(
            self.env,
            login="wa_agent_c2",
            groups=self._agent_groups(),
            company_id=self.c2.id,
            company_ids=[(6, 0, self.c2.ids)],
        )
        g2.member_ids = [(4, agent_c2.id)]
        composer = self.composer(self.p1, user=agent_c2, template_id=t_c2.id)
        self.assertEqual(composer.gateway_id, g2)
        self.assertFalse(composer.block_reason)
        composer.onchange_template_id()
        composer.action_send_whatsapp()
        self.assertEqual(
            self.meta.calls[-1]["url"],
            "https://graph.facebook.com/v27.0/100000000000002/messages",
        )
        visible = self.env["mail.whatsapp.consent"].with_user(self.agent).search([])
        self.assertNotIn(self.c2, visible.company_id)
        self.assertIn(self.k1, visible)

    def test_45_import_and_smart_button(self):
        """Test 45 (R39, R40): CSV import and the contact's smart button."""
        result = (
            self.env["mail.whatsapp.consent"]
            .with_user(self.agent)
            .load(
                ["phone_sanitized", "state", "source"],
                [["+18095550104", "opt_in", "import"]],
            )
        )
        self.assertFalse(result["messages"])
        consent = self.consent("+18095550104")
        self.assertEqual(consent.state, "opt_in")
        self.assertEqual(consent.source, "import")
        partner = self.env["res.partner"].create(
            {"name": "Nuevo", "phone": "+1 809 555 0104"}
        )
        self.assertEqual(partner.with_user(self.plain).whatsapp_consent_count, 1)
        action = partner.with_user(self.plain).action_view_whatsapp_consents()
        self.assertEqual(action["res_model"], "mail.whatsapp.consent")

    @mute_logger("odoo.sql_db")
    def test_r30_constraints_and_tracking(self):
        """R30: one consent per company and number; history is tracked."""
        Consent = self.env["mail.whatsapp.consent"]
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            Consent.create(
                {"company_id": self.c1.id, "phone_sanitized": "+18095550101"}
            )
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            Consent.create({"company_id": self.c1.id})
        self.k1.with_user(self.agent).write(
            {"state": "opt_out", "source": "phone_call"}
        )
        self.env.flush_all()
        self.env.cr.precommit.run()
        self.assertEqual(self.k1.change_user_id, self.agent)
        tracked = self.k1.message_ids.tracking_value_ids.field_id.mapped("name")
        self.assertIn("state", tracked)

    def test_r72_access(self):
        """R72: internal users read, agents write, only administrators delete."""
        self.assertTrue(self.k1.with_user(self.plain).state)
        with self.assertRaises(AccessError):
            self.k1.with_user(self.plain).write({"state": "opt_out"})
        with self.assertRaises(AccessError):
            self.k1.with_user(self.agent).unlink()
