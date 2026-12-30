# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import json

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TemplateCase


@tagged("post_install", "-at_install")
class TestSaveTemplate(TemplateCase):
    """Section E of specs/automation_oca_phase2.md: R72, R73, R75, R4 and
    acceptance tests 31 and 32."""

    def _save_a1(self):
        a1, s1, s2, *_others = self._create_a1_ab()
        wizard = self.env["automation.template.save"].create(
            {
                "configuration_id": a1.id,
                "name": "My follow-up",
                "description": "Phase 1 journey with an A/B test",
                "category": "leads",
            }
        )
        action = wizard.action_save()
        template = self.env["automation.template"].browse(action["res_id"])
        return a1, s1, s2, template

    def test_31_save_and_create_from_template(self):
        """Test 31 (R72, R73, R4): A1 with an A/B test on S1 and a window on
        S2 saved as "My follow-up" needs the phase 1, A/B and sending window
        modules; "Copy of follow-up" made from it has the same tree, new
        copies of ST1 and of version B's template, and S2's window."""
        a1, s1, s2, template = self._save_a1()
        self.assertEqual(template.name, "My follow-up")
        self.assertEqual(template.category, "leads")
        self.assertEqual(template.description, "Phase 1 journey with an A/B test")
        self.assertEqual(template.model, "crm.lead")
        self.assertFalse(template.is_builtin)
        modules = template._get_module_list()
        for module in (
            "automation_oca_mass_mailing",
            "automation_oca_ab_test",
            "automation_oca_send_time",
        ):
            self.assertIn(module, modules)
        self.assertIn("crm", modules)
        self.assertNotIn("automation_oca_goal", modules)
        self.assertTrue(template.available)
        self.assertEqual(template.step_count, 5)

        copy = template._create_automation("Copy of follow-up")
        self.assertEqual(copy.state, "draft")
        self.assertEqual(len(copy.automation_step_ids), 5)
        self.assertEqual(self.tree(copy), self.tree(a1))
        self.assertEqual(copy.editable_domain, a1.domain)
        c1 = self.step_named(copy, "Welcome")
        c2 = self.step_named(copy, "Text nudge")
        # S2: an SMS step with a new copy of ST1, and its window.
        self.assertEqual(c2.step_type, "sms")
        self.assertNotEqual(c2.sms_template_id, self.sms_template)
        self.assertEqual(c2.sms_template_id.name, "ST1 (Copy of follow-up)")
        self.assertEqual(c2.sms_template_id.body, self.sms_template.body)
        self.assertEqual(c2.send_time_mode, "window")
        self.assertEqual((c2.send_hour_from, c2.send_hour_to), (8.0, 18.0))
        self.assertTrue(c2.send_saturday)
        self.assertEqual(c2.send_tz_source, "fixed")
        self.assertEqual(c2.send_tz, "America/Santo_Domingo")
        # S1: its A/B test, with a new copy of version B's template.
        self.assertTrue(c1.ab_enabled)
        self.assertEqual(c1.ab_variant_ids.mapped("code"), ["A", "B"])
        variant_b = c1.ab_variant_ids.filtered(lambda v: v.code == "B")
        self.assertNotEqual(variant_b.mail_template_id, self.mt5)
        self.assertEqual(variant_b.mail_template_id.name, "MT5 (Copy of follow-up)")
        self.assertEqual(variant_b.mail_template_id.subject, self.mt5.subject)
        self.assertNotEqual(c1.mail_template_id, self.mail_template)
        self.assertEqual(c1.mail_template_id.name, "MT1 (Copy of follow-up)")
        # Server actions are copied too.
        c3 = self.step_named(copy, "Mark hot")
        self.assertNotEqual(c3.server_action_id, self.action_mark_hot)
        self.assertEqual(c3.server_action_id.code, self.action_mark_hot.code)
        self.assertNotEqual(copy.campaign_id, a1.campaign_id)

    def test_r72_automation_unchanged(self):
        """R72: saving as a template leaves the automation as it was."""
        a1, s1, s2, *_others = self._create_a1_ab()
        self.env.flush_all()
        before = a1.read(["name", "state", "editable_domain", "write_date"])
        steps_before = a1.automation_step_ids.sorted("id").read(
            ["name", "mail_template_id", "sms_template_id", "write_date"]
        )
        a1._create_template("Snapshot")
        self.env.flush_all()
        a1.invalidate_recordset()
        a1.automation_step_ids.invalidate_recordset()
        self.assertEqual(
            a1.read(["name", "state", "editable_domain", "write_date"]), before
        )
        self.assertEqual(
            a1.automation_step_ids.sorted("id").read(
                ["name", "mail_template_id", "sms_template_id", "write_date"]
            ),
            steps_before,
        )
        action = a1.action_save_as_template()
        self.assertEqual(action["res_model"], "automation.template.save")
        self.assertEqual(action["context"]["default_name"], "Spring follow-up")

    def test_r72_goal_module(self):
        """R72: an automation with a goal needs automation_oca_goal; one
        without A/B test or window does not need their modules."""
        conf = self._create_configuration("Plain", domain="[('type', '=', 'lead')]")
        self._create_step(conf, "Hello", "mail")
        modules = conf._create_template("Plain")._get_module_list()
        self.assertNotIn("automation_oca_ab_test", modules)
        self.assertNotIn("automation_oca_send_time", modules)
        self.assertNotIn("automation_oca_goal", modules)
        self.assertNotIn("automation_oca_mass_mailing", modules)
        self.assertIn("automation_oca", modules)
        conf.write(
            {
                "goal_kind": "document",
                "goal_domain": "[('won_status', '=', 'won')]",
            }
        )
        self.assertIn(
            "automation_oca_goal",
            conf._create_template("With goal")._get_module_list(),
        )

    def test_32_download_and_upload(self):
        """Test 32 (R75): a downloaded template uploads as a new template
        with the same content; a file of another format or version is
        refused."""
        _a1, _s1, _s2, template = self._save_a1()
        action = template.action_download()
        wizard = self.env["automation.template.file"].browse(action["res_id"])
        self.assertTrue(wizard.file_name.endswith(".json"))
        data = json.loads(base64.b64decode(wizard.file_content))
        self.assertEqual(data["format"], "automation_template")
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["name"], "My follow-up")
        self.assertEqual(data["category"], "leads")
        self.assertEqual(data["model"], "crm.lead")
        self.assertEqual(data["modules"], template._get_module_list())
        self.assertEqual(data["content"], template.content)

        upload = self.env["automation.template.file"].create(
            {"file_content": wizard.file_content, "file_name": wizard.file_name}
        )
        uploaded = self.env["automation.template"].browse(
            upload.action_upload()["res_id"]
        )
        self.assertNotEqual(uploaded, template)
        self.assertEqual(uploaded.content, template.content)
        self.assertEqual(uploaded.name, template.name)
        self.assertEqual(uploaded.description, template.description)
        self.assertEqual(uploaded.category, "leads")
        self.assertEqual(uploaded.model, "crm.lead")
        self.assertEqual(uploaded._get_module_list(), template._get_module_list())
        automation = uploaded._create_automation("Uploaded")
        self.assertEqual(len(automation.automation_step_ids), 5)

        Template = self.env["automation.template"]
        for wrong in ({**data, "format": "other"}, {**data, "version": 2}):
            with self.assertRaises(UserError):
                Template._create_from_file_data(wrong)
        with self.assertRaises(UserError):
            Template._create_from_file(base64.b64encode(b"not json"))
        self.assertEqual(Template.search_count([("name", "=", "My follow-up")]), 2)

    def test_32_download_builtin(self):
        """R75: a downloaded built-in template carries its messages, and
        uploads as a template that is not built-in."""
        data = self.quiet_contacts._get_file_data()
        self.assertEqual(data["category"], "contacts")
        uploaded = self.env["automation.template"]._create_from_file_data(data)
        self.assertFalse(uploaded.is_builtin)
        automation = uploaded._create_automation("From a file")
        self.assertEqual(
            self.step_named(automation, "We miss you").mail_template_id.name,
            "We miss you (From a file)",
        )
