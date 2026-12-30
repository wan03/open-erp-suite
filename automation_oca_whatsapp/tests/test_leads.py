# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 47 (R83 leads, Q15): a lead without contact.

The spec runs it only with ``mail_gateway_whatsapp_crm`` installed. The
contact is created by Community's ``crm.lead._handle_partner_assignment``,
which this module's dependencies always bring (``crm`` through phase 1), so
the test runs whatever else is installed."""

from odoo.tests import tagged

from .common import NOON, AutomationWhatsAppCase


@tagged("post_install", "-at_install")
class TestLeads(AutomationWhatsAppCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t_lead = cls._template(
            "Seguimiento automático",
            "utility",
            "Hola {{1}}, gracias por escribirnos.",
            "300000000000021",
            model="crm.lead",
            fields={"{{1}}": "contact_name"},
            template_name="lead_hello",
        )
        cls.l7 = cls.env["crm.lead"].create(
            {
                "name": "Rosa Díaz",
                "contact_name": "Rosa Díaz",
                "type": "lead",
                "phone": "+1 809 555 0121",
                "country_id": cls.env.ref("base.do").id,
                "company_id": cls.c1.id,
            }
        )
        cls.env["mail.whatsapp.consent"].create(
            {
                "company_id": cls.c1.id,
                "phone_sanitized": "+18095550121",
                "state": "opt_in",
                "source": "web_form",
            }
        )

    def _run_w3(self, create_contact):
        w3 = self.create_configuration("Lead hello", self.l7, model=self.model_lead)
        ws1 = self.create_step(
            w3,
            "Hello",
            "whatsapp",
            whatsapp_gateway_id=self.g1.id,
            whatsapp_template_id=self.t_lead.id,
            whatsapp_create_contact=create_contact,
        )
        with self.at(NOON):
            self.enrol(w3)
            self.run_step_job()
        self.assertEqual(self.record_step(ws1, self.l7).state, "done")
        return self.traces(ws1, self.l7)

    def _rosa(self):
        return self.env["res.partner"].search([("name", "=", "Rosa Díaz")])

    def test_47_option_off(self):
        """Test 47 (R83, R84): option off, no contact is created and the
        send is blocked."""
        trace = self._run_w3(create_contact=False)
        self.assertEqual(trace.trace_status, "cancel")
        self.assertEqual(trace.failure_type, "whatsapp_no_contact")
        self.assertFalse(self._rosa())
        self.assertFalse(self.l7.partner_id)
        self.assertFalse(self.whatsapp_messages(self.l7))

    def test_47_option_on(self):
        """Test 47 (R83): option on, a contact "Rosa Díaz" is created and set
        on the lead, and the message is queued."""
        trace = self._run_w3(create_contact=True)
        rosa = self._rosa()
        self.assertEqual(len(rosa), 1)
        self.assertEqual(self.l7.partner_id, rosa)
        self.assertEqual(trace.trace_status, "outgoing")
        self.assertEqual(trace.sms_number, "+18095550121")
        message = self.whatsapp_messages(self.l7)
        self.assertEqual(len(message), 1)
        self.assertEqual(
            self.text(message.body), "Hola Rosa Díaz, gracias por escribirnos."
        )
        self.assertEqual(self.meta.calls, [])
        with self.at(NOON):
            self.run_send_job()
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.assertEqual(trace.trace_status, "pending")
