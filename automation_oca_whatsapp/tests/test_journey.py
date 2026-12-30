# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 35 to 39, 44 and 45 (section F): automation W1 over P1
(opted in) and P2 (no consent), from the start to the reply."""

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged
from odoo.tools.safe_eval import safe_eval

from .common import DAY, NOON, SEND_JOB, AutomationWhatsAppCase, timestamp

AT_1210 = NOON.replace(minute=10)
AT_1300 = NOON.replace(hour=13)
REPLY_TS = timestamp(AT_1300)


@tagged("post_install", "-at_install")
class TestJourney(AutomationWhatsAppCase):
    # ------------------------------------------------------------
    # The chain of tests 36 to 39 on the same data
    # ------------------------------------------------------------

    def _do_36(self):
        self.w1, self.ws1, self.ws2, self.ws3, self.ws4 = self.create_w1()
        with self.at(NOON):
            self.enrol(self.w1)
            self.run_step_job()

    def _do_37(self):
        self._do_36()
        with self.at(NOON):
            self.run_send_job()

    def _do_38(self):
        self._do_37()
        with self.at(AT_1210):
            self.webhook(self.S("wamid.OUT1", "delivered"))
            self.webhook(self.S("wamid.OUT1", "read"))

    def _do_39(self):
        self._do_38()
        with self.at(AT_1210):
            self.run_step_job()
        with self.at(AT_1300):
            self.webhook(self.M(text="Gracias", id_="wamid.IN9", ts=REPLY_TS))

    # ------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------

    def test_35_start_checks_and_step_mailing(self):
        """Test 35 (R80, R81, R82): a WhatsApp step without an approved
        template keeps the automation in draft; its step mailing has type
        ``whatsapp`` and medium "WhatsApp" and stays out of the Email and SMS
        Marketing lists."""
        w1, ws1, _ws2, _ws3, _ws4 = self.create_w1()
        ws1.whatsapp_template_id = False
        with self.assertRaises(UserError) as error:
            w1.start_automation()
        self.assertIn("Order ready", str(error.exception))
        self.assertEqual(w1.state, "draft")
        ws1.whatsapp_template_id = self.t1
        self.t1.state = "paused"
        with self.assertRaises(UserError) as error:
            w1.start_automation()
        self.assertIn("Order ready", str(error.exception))
        self.assertEqual(w1.state, "draft")
        self.t1.state = "approved"
        w1.start_automation()
        self.assertEqual(w1.state, "ondemand")

        mailing = ws1.mailing_id
        self.assertTrue(mailing)
        self.assertEqual(mailing.mailing_type, "whatsapp")
        self.assertEqual(mailing.medium_id.name, "WhatsApp")
        self.assertEqual(
            mailing.medium_id,
            self.env["utm.mixin"]._find_or_create_record("utm.medium", "WhatsApp"),
        )
        crm_medium = self.env.ref(
            "mail_gateway_whatsapp_crm.utm_medium_whatsapp", raise_if_not_found=False
        )
        if crm_medium:
            self.assertEqual(mailing.medium_id, crm_medium)
        for xmlid in (
            "mass_mailing.mailing_mailing_action_mail",
            "mass_mailing_sms.mailing_mailing_action_sms",
        ):
            action = self.env["ir.actions.act_window"]._for_xml_id(xmlid)
            context = safe_eval(action.get("context") or "{}", {"uid": self.env.uid})
            domain = safe_eval(action.get("domain") or "[]", {"uid": self.env.uid})
            listed = (
                self.env["mailing.mailing"]
                .with_context(**context)
                .search(domain + [("id", "=", mailing.id)])
            )
            self.assertFalse(listed, xmlid)

    def test_35_reduced_mailing_form(self):
        """R82 (Q16): a WhatsApp step mailing opens in a reduced form."""
        _w1, ws1, _ws2, _ws3, _ws4 = self.create_w1()
        view = self.env.ref(
            "automation_oca_whatsapp.mailing_mailing_view_form_whatsapp"
        )
        self.assertEqual(ws1.mailing_id.get_formview_id(), view.id)
        self.assertEqual(ws1.action_open_step_mailing()["views"][0][0], view.id)
        arch = ws1.mailing_id.get_views([(view.id, "form")])["views"]["form"]["arch"]
        for name in ("name", "campaign_id", "medium_id", "source_id"):
            self.assertIn(f'name="{name}"', arch)
        self.assertIn('name="whatsapp_sent_count"', arch)
        self.assertNotIn('name="body_arch"', arch)

    def test_36_step_queues_without_calling_meta(self):
        """Test 36 (R83, R84, R86, R87): the step posts and queues P1's
        message without any call to Meta; P2's send is blocked for consent."""
        self._do_36()
        p1, p2 = self.p1, self.p2
        ws1, ws2, ws3, ws4 = self.ws1, self.ws2, self.ws3, self.ws4
        self.assertEqual(self.meta.calls, [])

        message = self.whatsapp_messages(p1)
        self.assertEqual(len(message), 1)
        self.assertEqual(
            self.text(message.body), "Hola Ana Pérez, su pedido está listo."
        )
        self.assertEqual(message.gateway_type, "whatsapp")
        document, conversation = self.notification_pair(message)
        self.assertEqual(len(document), 1)
        self.assertEqual(len(conversation), 1)
        for notification in document | conversation:
            self.assertEqual(notification.notification_status, "ready")
            self.assertTrue(notification.whatsapp_queued_date)
            self.assertEqual(notification.whatsapp_template_id, self.t1)
        self.assertEqual(conversation.mail_message_id.model, "discuss.channel")
        # R41: the conversation remembers the document
        channel = conversation.gateway_channel_id
        self.assertEqual(channel.whatsapp_document_model, "res.partner")
        self.assertEqual(channel.whatsapp_document_id, p1.id)

        trace = self.traces(ws1, p1)
        self.assertEqual(len(trace), 1)
        self.assertEqual(trace.trace_type, "whatsapp")
        self.assertEqual(trace.trace_status, "outgoing")
        self.assertEqual(trace.sms_number, "+18095550101")
        self.assertEqual(trace.mass_mailing_id, ws1.mailing_id)
        self.assertEqual(trace.automation_record_step_id, self.record_step(ws1, p1))
        self.assertEqual(trace.whatsapp_notification_id, conversation)
        self.assertEqual(trace.campaign_id, self.w1.campaign_id)

        self.assertFalse(self.whatsapp_messages(p2))
        trace_p2 = self.traces(ws1, p2)
        self.assertEqual(len(trace_p2), 1)
        self.assertEqual(trace_p2.trace_status, "cancel")
        self.assertEqual(trace_p2.failure_type, "whatsapp_no_consent")
        self.assertEqual(
            trace_p2.failure_reason,
            "This person has not opted in to WhatsApp messages from Demo Company.",
        )
        self.assertFalse(trace_p2.whatsapp_notification_id)
        self.assertEqual(self.record_step(ws4, p2).state, "scheduled")
        self.assertEqual(self.record_step(ws4, p2).scheduled_date, NOON)
        self.assertEqual(self.record_step(ws2, p2).state, "rejected")
        self.assertEqual(self.record_step(ws3, p2).state, "scheduled")
        self.assertEqual(self.record_step(ws3, p2).scheduled_date, NOON + DAY)

        self.assertEqual(self.record_step(ws1, p1).state, "done")
        self.assertEqual(self.record_step(ws1, p2).state, "done")
        # P1's children wait for their event, or for their date
        self.assertFalse(self.record_step(ws2, p1).scheduled_date)
        self.assertFalse(self.record_step(ws4, p1).scheduled_date)
        self.assertEqual(self.record_step(ws3, p1).scheduled_date, NOON + DAY)
        self.assertTrue(self.send_job_triggers(call_at=NOON))

    def test_37_send_job_hands_messages_to_meta(self):
        """Test 37 (R88): the send job makes exactly one call, then none."""
        self._do_37()
        calls = self.meta.message_calls()
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0]["url"].endswith("/v27.0/100000000000001/messages"))
        body = calls[0]["json"]
        self.assertEqual(body["type"], "template")
        self.assertEqual(body["template"]["name"], "order_ready")
        self.assertEqual(body["template"]["language"]["code"], "es")
        self.assertEqual(body["to"], "+18095550101")

        message = self.whatsapp_messages(self.p1)
        document, conversation = self.notification_pair(message)
        for notification in document | conversation:
            self.assertEqual(notification.notification_status, "sent")
            self.assertEqual(notification.gateway_message_id, "wamid.OUT1")
            self.assertFalse(notification.whatsapp_queued_date)
        trace = self.traces(self.ws1, self.p1)
        self.assertEqual(trace.trace_status, "pending")
        self.assertEqual(trace.sent_datetime, NOON)
        self.assertEqual(trace.message_id, "wamid.OUT1")

        with self.at(NOON):
            self.run_send_job()
        self.assertEqual(len(self.meta.message_calls()), 1)

    def test_38_statuses_and_read_trigger(self):
        """Test 38 (R90, R92, R93): delivered then read move the trace forward
        and activate the "read" child; a late "delivered" moves nothing back."""
        self._do_37()
        trace = self.traces(self.ws1, self.p1)
        with self.at(AT_1210):
            self.webhook(self.S("wamid.OUT1", "delivered"))
            self.assertEqual(trace.trace_status, "sent")
            self.webhook(self.S("wamid.OUT1", "read"))
            self.assertEqual(trace.trace_status, "open")
            self.assertEqual(trace.open_datetime, AT_1210)
            ws2_p1 = self.record_step(self.ws2, self.p1)
            self.assertEqual(ws2_p1.state, "scheduled")
            self.assertEqual(ws2_p1.scheduled_date, AT_1210)
            self.assertEqual(self.record_step(self.ws4, self.p1).state, "rejected")
            self.run_step_job()
            self.assertEqual(self.text(self.p1.comment), "read")
            self.webhook(self.S("wamid.OUT1", "delivered"))
            self.assertEqual(trace.trace_status, "open")
        indicators = {
            action["name"]: action["done"]
            for action in self.record_step(self.ws1, self.p1).step_actions
        }
        self.assertEqual(
            indicators,
            {
                "Sent": True,
                "Delivered": True,
                "Read": True,
                "Replied": False,
                "Failed": False,
            },
        )

    def test_39_reply_and_negative_triggers(self):
        """Test 39 (R91, R92): a reply quoting nothing marks the latest
        automation message of the conversation; "no reply" children are
        rejected for P1 (replied) and P2 (blocked send)."""
        self._do_39()
        trace = self.traces(self.ws1, self.p1)
        self.assertEqual(trace.trace_status, "reply")
        self.assertEqual(trace.reply_datetime, AT_1300)
        self.assertEqual(trace.open_datetime, AT_1210)
        with self.at(NOON + DAY):
            self.run_step_job()
        self.assertEqual(self.record_step(self.ws3, self.p1).state, "rejected")
        self.assertEqual(self.record_step(self.ws3, self.p2).state, "rejected")
        self.assertNotEqual(self.text(self.p1.comment), "no reply")

    def test_45_figures(self):
        """Test 45 (R95): figures of W1 and WS1 after tests 36 to 39; numbers
        without buttons for a user who is not an Email Marketing user."""
        self._do_39()
        expected = {
            "whatsapp_sent_count": 1,
            "whatsapp_delivered_count": 1,
            "whatsapp_delivered_rate": 100.0,
            "whatsapp_read_count": 1,
            "whatsapp_read_rate": 100.0,
            "whatsapp_replied_count": 1,
            "whatsapp_replied_rate": 100.0,
            "whatsapp_failed_count": 0,
            "whatsapp_failed_rate": 0.0,
            "whatsapp_blocked_count": 1,
        }
        self.env.invalidate_all()
        for record in (self.w1, self.ws1, self.ws1.mailing_id):
            for name, value in expected.items():
                self.assertEqual(record[name], value, f"{record._name} {name}")
        # The figures open the traces they count.
        action = self.w1.with_context(
            automation_figure="whatsapp_blocked"
        ).action_view_traces()
        traces = self.env["mailing.trace"].search(action["domain"])
        self.assertEqual(traces, self.traces(self.ws1, self.p2))

        self.assertFalse(self.manager.has_group("mass_mailing.group_mass_mailing_user"))
        w1_manager = self.w1.with_user(self.manager)
        w1_manager.invalidate_recordset()
        self.assertEqual(w1_manager.whatsapp_read_count, 1)
        arch = w1_manager.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn('name="whatsapp_read_count"', arch)
        self.assertNotIn("'automation_figure': 'whatsapp_read'", arch)
        marketer = new_test_user(
            self.env,
            login="wa_automation_marketer",
            groups="base.group_user,automation_oca.group_automation_manager,"
            "mass_mailing.group_mass_mailing_user",
        )
        marketer_arch = self.w1.with_user(marketer).get_views([(False, "form")])
        self.assertIn(
            "'automation_figure': 'whatsapp_read'",
            marketer_arch["views"]["form"]["arch"],
        )

    def test_44_test_participant_sends_nothing(self):
        """Test 44 (R85): a test participant sends, posts and traces nothing;
        its WhatsApp step is done."""
        w1, ws1, _ws2, _ws3, _ws4 = self.create_w1()
        with self.at(NOON):
            w1.start_automation()
            wizard = self.env["automation.configuration.test"].create(
                {"configuration_id": w1.id, "resource_ref": f"res.partner,{self.p1.id}"}
            )
            wizard.test_record()
            self.run_step_job()
            self.run_send_job()
        record_step = self.env["automation.record.step"].search(
            [("configuration_step_id", "=", ws1.id), ("is_test", "=", True)]
        )
        self.assertEqual(len(record_step), 1)
        self.assertEqual(record_step.state, "done")
        self.assertFalse(self.whatsapp_messages(self.p1))
        self.assertFalse(self.traces(ws1))
        self.assertEqual(self.meta.calls, [])
        self.assertFalse(self.send_job_triggers())

    def test_r88_send_job_record(self):
        """R88: the send job is a scheduled action that runs every minute."""
        cron = self.env.ref(SEND_JOB)
        self.assertEqual(cron.interval_number, 1)
        self.assertEqual(cron.interval_type, "minutes")
        self.assertTrue(cron.active)
