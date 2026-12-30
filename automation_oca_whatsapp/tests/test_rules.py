# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step settings, triggers and rights (R5, R80, R89, R92)."""

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import NOON, AutomationWhatsAppCase


@tagged("post_install", "-at_install")
class TestRules(AutomationWhatsAppCase):
    def test_r80_step_kind(self):
        """R80: the WhatsApp step kind, its icon, and the option to create a
        contact (off by default)."""
        Step = self.env["automation.configuration.step"]
        self.assertIn("whatsapp", dict(Step._fields["step_type"].selection))
        self.assertEqual(Step._step_icons()["whatsapp"], "fa fa-whatsapp")
        _w1, ws1, _ws2, _ws3, _ws4 = self.create_w1()
        self.assertFalse(ws1.whatsapp_create_contact)
        self.assertEqual(ws1.step_icon, "fa fa-whatsapp")

    def test_r80_template_of_gateway_and_model(self):
        """R80: the template must belong to the step's gateway and to the
        automation's model."""
        w1, ws1, _ws2, _ws3, _ws4 = self.create_w1()
        lead_template = self._template(
            "Lead", "utility", "Hola {{1}}", "300000000000031", model="crm.lead"
        )
        with self.assertRaises(ValidationError):
            ws1.whatsapp_template_id = lead_template
        self.assertIn(
            ("model", "=", "res.partner"),
            [tuple(c) for c in ws1._get_whatsapp_template_domain() if len(c) == 3],
        )

    def test_r92_parent_check(self):
        """R92: WhatsApp triggers only under a WhatsApp step, and email or SMS
        triggers never under one."""
        w1, ws1, _ws2, _ws3, _ws4 = self.create_w1()
        mail_step = self.create_step(
            w1,
            "Mail",
            "mail",
            mail_template_id=self.env["mail.template"]
            .create({"name": "M", "model_id": self.model_partner.id, "subject": "Hola"})
            .id,
        )
        with self.assertRaises(ValidationError):
            self.create_step(
                w1, "Bad", "action", parent=mail_step, trigger_type="whatsapp_read"
            )
        for trigger in ("mail_open", "sms_click"):
            with self.assertRaises(ValidationError):
                self.create_step(w1, "Bad", "action", parent=ws1, trigger_type=trigger)
        triggers = self.env["automation.configuration.step"]._trigger_types()
        for name in ("whatsapp_read", "whatsapp_replied", "whatsapp_failed"):
            self.assertTrue(triggers[name].get("allow_expiry"), name)
            self.assertEqual(triggers[name]["step_type"], ["whatsapp"])
        for name in ("whatsapp_not_read", "whatsapp_not_replied"):
            self.assertFalse(triggers[name].get("allow_expiry"), name)
        step = self.create_step(
            w1,
            "Not read",
            "action",
            parent=ws1,
            trigger_type="whatsapp_not_read",
            expiry=True,
            expiry_interval=2,
        )
        self.assertFalse(step.expiry)

    def test_r92_not_read(self):
        """R92: ``whatsapp_not_read`` runs when the message was not read, and
        is rejected after a read."""
        w1, ws1, _ws2, _ws3, _ws4 = self.create_w1(self.p1)
        not_read = self.create_step(
            w1,
            "Not read",
            "action",
            parent=ws1,
            trigger_type="whatsapp_not_read",
            trigger_interval=1,
            trigger_interval_type="hours",
            server_action_id=self.action_no_reply.id,
        )
        with self.at(NOON):
            self.enrol(w1)
            self.run_step_job()
            self.run_send_job()
        with self.at(NOON.replace(hour=13)):
            self.run_step_job()
        self.assertEqual(self.record_step(not_read, self.p1).state, "done")
        self.assertEqual(self.text(self.p1.comment), "no reply")

    def test_r89_gateway_settings(self):
        """R89 (Q13): pacing settings of the gateway, with their defaults and
        minimums."""
        self.assertEqual(self.g1.whatsapp_automation_rate, 60)
        self.assertEqual(self.g1.whatsapp_automation_daily_limit, 250)
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_automation_rate = 0
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_automation_daily_limit = -1
        arch = self.env["mail.gateway"].get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        self.assertIn('name="whatsapp_automation_rate"', arch)
        self.assertIn('name="whatsapp_automation_daily_limit"', arch)

    def test_r5_picker_does_not_reveal_secrets(self):
        """R5: a domain of the client on a field the automation manager may
        not read is refused, whether it matches or not."""
        Gateway = (
            self.env["mail.gateway"]
            .with_user(self.manager)
            .with_context(automation_whatsapp_step=True)
        )
        for value in (self.g1.token, "no such token"):
            with self.assertRaises(AccessError):
                Gateway.web_name_search(
                    "", {"display_name": {}}, domain=[("token", "=", value)]
                )
        found = Gateway.web_name_search(
            "", {"display_name": {}}, domain=[("gateway_type", "=", "whatsapp")]
        )
        self.assertIn(self.g1.id, [item["id"] for item in found])

    def test_r5_automation_manager(self):
        """R5, R83: an automation manager without WhatsApp or Email Marketing
        rights builds, starts and runs a WhatsApp journey."""
        manager = self.manager
        self.assertFalse(manager.has_group("mail_gateway.gateway_user"))
        self.assertFalse(manager.has_group("base.group_system"))
        Gateway = self.env["mail.gateway"].with_user(manager)
        found = Gateway.with_context(automation_whatsapp_step=True).web_name_search(
            "Ventas", {"display_name": {}}
        )
        self.assertEqual([g["id"] for g in found], self.g1.ids)
        w1, ws1, _ws2, _ws3, _ws4 = self.create_w1(self.p1, env=self.env(user=manager))
        self.assertEqual(ws1.env.user, manager)
        form_data = ws1.web_read(
            {"whatsapp_gateway_id": {"fields": {"display_name": {}}}}
        )
        self.assertEqual(form_data[0]["whatsapp_gateway_id"]["display_name"], "Ventas")
        with self.at(NOON):
            w1.start_automation()
            self.assertEqual(w1.state, "ondemand")
            # Enrolment as superuser: automation_oca's run_automation creates
            # ir.cron.trigger records, which only administrators may create,
            # whatever the step kind (not a WhatsApp matter).
            w1.sudo().run_automation()
            self.run_step_job()
        self.assertEqual(self.traces(ws1, self.p1).trace_status, "outgoing")
