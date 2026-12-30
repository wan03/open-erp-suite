# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 46 (R97, R4): JSON export and import of WhatsApp steps."""

import json

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AutomationWhatsAppCase


@tagged("post_install", "-at_install")
class TestExport(AutomationWhatsAppCase):
    def _export_import(self, configuration, before_import=None):
        data = json.loads(json.dumps(configuration._export_configuration()))
        if before_import:
            before_import(data)
        return configuration.browse()._create_document_from_data(data)

    def _whatsapp_step(self, configuration):
        return configuration.automation_step_ids.filtered(
            lambda s: s.step_type == "whatsapp"
        )

    def test_46_export_and_import(self):
        """Test 46 (R97): the imported WhatsApp step finds G1 and T1."""
        w1, ws1, _ws2, _ws3, _ws4 = self.create_w1()
        ws1.whatsapp_create_contact = True
        data = json.loads(json.dumps(w1._export_configuration()))
        step_data = data["steps"][0]
        self.assertEqual(
            step_data["whatsapp_gateway"],
            {"account_id": "200000000000001", "phone_number_id": "100000000000001"},
        )
        self.assertEqual(
            step_data["whatsapp_template"],
            {"template_name": "order_ready", "language": "es"},
        )
        imported = self._export_import(w1)
        step = self._whatsapp_step(imported)
        self.assertEqual(step.whatsapp_gateway_id, self.g1)
        self.assertEqual(step.whatsapp_template_id, self.t1)
        self.assertTrue(step.whatsapp_create_contact)
        self.assertEqual(step.mailing_id.mailing_type, "whatsapp")
        children = step.child_ids
        self.assertEqual(
            sorted(children.mapped("trigger_type")),
            ["whatsapp_failed", "whatsapp_not_replied", "whatsapp_read"],
        )
        imported.start_automation()
        self.assertEqual(imported.state, "ondemand")

    def test_46_template_not_found(self):
        """Test 46 (R97): with T1 now in English, the step is imported
        without template and the automation cannot start (R81)."""
        w1, _ws1, _ws2, _ws3, _ws4 = self.create_w1()
        data = json.loads(json.dumps(w1._export_configuration()))
        self.t1.language = "en"
        imported = self.env["automation.configuration"]._create_document_from_data(data)
        step = self._whatsapp_step(imported)
        self.assertEqual(step.whatsapp_gateway_id, self.g1)
        self.assertFalse(step.whatsapp_template_id)
        templates = self.env["mail.whatsapp.template"].search_count([])
        with self.assertRaises(UserError) as error:
            imported.start_automation()
        self.assertIn(step.name, str(error.exception))
        # templates are never created by import
        self.assertEqual(self.env["mail.whatsapp.template"].search_count([]), templates)

    def test_r97_gateway_by_company(self):
        """R97: without a gateway of the same phone number ID, the only
        WhatsApp gateway of the company is used."""
        w1, _ws1, _ws2, _ws3, _ws4 = self.create_w1()

        def other_number(data):
            data["steps"][0]["whatsapp_gateway"]["phone_number_id"] = "999"

        imported = self._export_import(w1, before_import=other_number)
        step = self._whatsapp_step(imported)
        self.assertEqual(step.whatsapp_gateway_id, self.g1)
        self.assertEqual(step.whatsapp_template_id, self.t1)

    def test_r97_no_gateway_found(self):
        """R97: with two gateways and none of the same number, the step is
        imported without gateway or template."""
        w1, _ws1, _ws2, _ws3, _ws4 = self.create_w1()
        self.env["mail.gateway"].create(
            {
                "name": "Soporte",
                "gateway_type": "whatsapp",
                "token": "TEST-TOKEN-2",
                "webhook_key": "wa-test-key-2",
                "whatsapp_security_key": "verify-me-2",
                "whatsapp_from_phone": "100000000000002",
                "whatsapp_account_id": "200000000000001",
                "company_id": self.c1.id,
            }
        )

        def other_number(data):
            data["steps"][0]["whatsapp_gateway"]["phone_number_id"] = "999"

        imported = self._export_import(w1, before_import=other_number)
        step = self._whatsapp_step(imported)
        self.assertFalse(step.whatsapp_gateway_id)
        self.assertFalse(step.whatsapp_template_id)

    def test_r97_gateway_of_another_company(self):
        """R97: a gateway of a company the user is not working in is never
        used, even with the same phone number ID."""
        w1, _ws1, _ws2, _ws3, _ws4 = self.create_w1()
        other_company = self.env["res.company"].create({"name": "Otra Empresa"})
        self.g1.copy(
            {
                "name": "Otra",
                "token": "TEST-TOKEN-9",
                "webhook_key": "wa-test-key-9",
                "whatsapp_from_phone": "100000000000009",
                "company_id": other_company.id,
            }
        )

        def other_number(data):
            data["steps"][0]["whatsapp_gateway"]["phone_number_id"] = "100000000000009"

        # Creating a company adds it to the user's companies; work in C1 only.
        w1 = w1.with_context(allowed_company_ids=self.c1.ids)
        imported = self._export_import(w1, before_import=other_number)
        self.assertEqual(self._whatsapp_step(imported).whatsapp_gateway_id, self.g1)
