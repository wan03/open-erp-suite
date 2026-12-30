# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast
import base64
import json

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.mail.tests.common import mail_new_test_user

from .common import TemplateCase


@tagged("post_install", "-at_install")
class TestBuiltinTemplates(TemplateCase):
    """Section E of specs/automation_oca_phase2.md: R70, R71, R74, R78 and
    acceptance tests 29 and 33."""

    def gallery(self, env=None):
        """The templates the gallery offers (its action's domain)."""
        env = env or self.env
        action = env["ir.actions.act_window"]._for_xml_id(
            "automation_oca_template.automation_template_gallery_action"
        )
        return env["automation.template"].search(ast.literal_eval(action["domain"]))

    def test_29_gallery_offers_builtin_templates(self):
        """Test 29 (R74, R71): the gallery offers "New lead follow-up" and
        "Bring back quiet contacts"; "Quotation follow-up" is offered when
        `sale` is installed, otherwise listed but not offered, with the
        reason."""
        gallery = self.gallery()
        self.assertIn(self.new_lead, gallery)
        self.assertIn(self.quiet_contacts, gallery)
        self.assertTrue((self.new_lead | self.quiet_contacts).mapped("is_builtin"))
        self.assertEqual(self.new_lead.name, "New lead follow-up")
        self.assertEqual(self.quiet_contacts.name, "Bring back quiet contacts")
        self.assertEqual(self.quotation.name, "Quotation follow-up")
        listed = self.env["automation.template"].search([])
        self.assertIn(self.quotation, listed)
        if self.sale_installed():
            self.assertTrue(self.quotation.available)
            self.assertIn(self.quotation, gallery)
        else:
            self.assertFalse(self.quotation.available)
            self.assertNotIn(self.quotation, gallery)
            self.assertIn("sale", self.quotation.unavailable_reason)
            self.assertIn(
                self.quotation,
                self.env["automation.template"].search([("available", "=", False)]),
            )

    def test_r71_unknown_model_and_module(self):
        """R71: a template whose model does not exist, or whose modules are not
        installed, is listed with the reason and hidden from the gallery."""
        template = self.env["automation.template"].create(
            {
                "name": "Elsewhere",
                "model": "x_unknown.model",
                "module_names": "crm, x_not_a_module",
                "content": {"steps": []},
            }
        )
        self.assertFalse(template.available)
        self.assertIn("x_not_a_module", template.unavailable_reason)
        self.assertNotIn("crm,", template.unavailable_reason)
        self.assertIn("x_unknown.model", template.unavailable_reason)
        self.assertNotIn(template, self.gallery())
        self.assertIn(template, self.env["automation.template"].search([]))
        with self.assertRaises(UserError):
            template._create_automation("Nowhere")

    def test_r70_gallery_grouped_by_category(self):
        """R70: categories are Leads, Contacts, Customers and Other; the
        gallery is a kanban grouped by category."""
        self.assertEqual(
            [
                key
                for key, _label in self.env["automation.template"]
                ._fields["category"]
                .selection
            ],
            ["leads", "contacts", "customers", "other"],
        )
        self.assertEqual(self.new_lead.category, "leads")
        self.assertEqual(self.quiet_contacts.category, "contacts")
        self.assertEqual(self.quotation.category, "customers")
        arch = self.env.ref(
            "automation_oca_template.automation_template_gallery_kanban"
        ).arch
        self.assertIn('default_group_by="category"', arch)
        self.assertEqual(self.new_lead.model, "crm.lead")
        self.assertEqual(self.quiet_contacts.model, "res.partner")
        self.assertEqual(self.quotation.model, "sale.order")
        self.assertNotIn("sale", self.new_lead._get_module_list())
        self.assertNotIn("sale", self.quiet_contacts._get_module_list())
        self.assertIn("sale", self.quotation._get_module_list())

    def test_r74_builtin_contents(self):
        """R74: the steps, messages and goals of the three built-in
        templates, as the content describes them."""
        lead = self.new_lead.content
        self.assertEqual(lead["domain"], "[('type', '=', 'lead')]")
        self.assertFalse(lead["is_periodic"])
        (n1,) = lead["steps"]
        self.assertEqual(
            (n1["name"], n1["step_type"], n1["trigger_type"]),
            ("Thanks for your interest", "mail", "start"),
        )
        self.assertEqual((n1["trigger_interval"], n1["send_time_mode"]), (0, "window"))
        self.assertEqual((n1["send_hour_from"], n1["send_hour_to"]), (9.0, 17.0))
        self.assertEqual(n1["send_tz_source"], "recipient")
        n2, n3 = n1["steps"]
        self.assertEqual(
            (n2["name"], n2["step_type"], n2["trigger_type"]),
            ("Quick reminder", "sms", "mail_not_open"),
        )
        self.assertEqual(
            (n2["trigger_interval"], n2["trigger_interval_type"]), (3, "days")
        )
        self.assertEqual(
            (n3["name"], n3["step_type"], n3["trigger_type"], n3["trigger_interval"]),
            ("Raise priority", "action", "mail_click", 0),
        )
        action = lead["server_actions"][n3["server_action_id"]]
        self.assertIn("'priority': '2'", action["code"])
        self.assertEqual(
            lead["goal"],
            {
                "kind": "document",
                "domain": "[('won_status', '=', 'won')]",
                "model_id": False,
                "related_domain": "[]",
                "link_field_id": False,
                "date_field_id": "crm.field_crm_lead__date_closed",
                "amount_field_id": "crm.field_crm_lead__expected_revenue",
                "stop": True,
                "attribution_days": 30,
                "attribution_basis": "sent",
            },
        )

        quiet = self.quiet_contacts.content
        self.assertEqual(quiet["domain"], "[('email', '!=', False)]")
        (q1,) = quiet["steps"]
        self.assertEqual((q1["name"], q1["step_type"]), ("We miss you", "mail"))
        ab_test = q1["ab_test"]
        self.assertEqual(
            (
                ab_test["mode"],
                ab_test["test_share"],
                ab_test["decision"],
                ab_test["period"],
                ab_test["period_type"],
                ab_test["metric"],
            ),
            ("winner", 20, "auto", 2, "days", "click_rate"),
        )
        variant_b = ab_test["variants"][1]
        self.assertEqual(variant_b["code"], "B")
        self.assertEqual(
            quiet["mail_templates"][variant_b["mail_template_id"]]["name"]["en_US"],
            "Something new for you",
        )
        (q2,) = q1["steps"]
        self.assertEqual(
            (q2["name"], q2["step_type"], q2["trigger_type"], q2["activity_type_id"]),
            (
                "Call the contact",
                "activity",
                "mail_reply",
                "mail.mail_activity_data_call",
            ),
        )
        self.assertNotIn("goal", quiet)

        quotation = self.quotation.content
        self.assertEqual(quotation["domain"], "[('state', '=', 'sent')]")
        (q1,) = quotation["steps"]
        self.assertEqual(
            (q1["name"], q1["trigger_type"], q1["trigger_interval"]),
            ("About your quotation", "start", 2),
        )
        self.assertEqual(q1["trigger_interval_type"], "days")
        (q2,) = q1["steps"]
        self.assertEqual(
            (q2["name"], q2["step_type"], q2["trigger_type"], q2["trigger_interval"]),
            ("Call about the quotation", "activity", "mail_not_reply", 3),
        )
        goal = quotation["goal"]
        self.assertEqual(goal["domain"], "[('state', '=', 'sale')]")
        self.assertFalse(goal["date_field_id"])
        self.assertEqual(
            goal["amount_field_id"], "sale.field_sale_order__amount_untaxed"
        )
        self.assertEqual((goal["attribution_days"], goal["stop"]), (14, True))

    def test_33_builtin_cannot_be_edited_or_deleted(self):
        """Test 33 (R74): editing the content of a built-in template, or
        deleting it, raises an error; archiving and duplicating it work."""
        content = self.new_lead.content
        with self.assertRaises(UserError):
            self.new_lead.content = {**content, "domain": "[]"}
        with self.assertRaises(UserError):
            self.new_lead.name = "My leads"
        with self.assertRaises(UserError):
            self.new_lead.unlink()
        self.assertEqual(self.new_lead.content, content)
        copy = self.new_lead.copy()
        self.assertFalse(copy.is_builtin)
        self.assertEqual(copy.content, content)
        copy.write({"name": "My leads", "content": {**content, "domain": "[]"}})
        self.assertEqual(copy.content["domain"], "[]")
        copy.unlink()
        self.new_lead.action_archive()
        self.assertFalse(self.new_lead.active)
        self.assertNotIn(self.new_lead, self.gallery())
        self.new_lead.action_unarchive()
        self.assertTrue(self.new_lead.active)
        with self.assertRaises(UserError):
            self.env["automation.template"].create(
                {"name": "Fake", "model": "crm.lead", "is_builtin": True}
            )

    def test_33_r78_rights(self):
        """Test 33 (R78): an automation user who is not a manager sees the
        templates but cannot create one, nor an automation from one; a
        manager creates, edits, archives and deletes their own templates."""
        user = mail_new_test_user(
            self.env,
            login="automation_user",
            name="Uma User",
            email="uma.user@example.com",
            groups="base.group_user,automation_oca.group_automation_user",
        )
        Template = self.env["automation.template"].with_user(user)
        self.assertIn(self.new_lead, Template.search([]))
        with self.assertRaises(AccessError):
            Template.create({"name": "Mine", "model": "crm.lead"})
        with self.assertRaises(AccessError):
            self.env["automation.template.use"].with_user(user).create(
                {"template_id": self.new_lead.id, "name": "Mine"}
            )
        with self.assertRaises(AccessError):
            self.new_lead.with_user(user)._create_automation("Mine")

        manager = self.env["automation.template"].with_user(self.user_automation)
        template = manager.create({"name": "Mine", "model": "crm.lead"})
        template.write({"description": "For new leads", "category": "leads"})
        template.action_archive()
        template.unlink()
        self.assertFalse(template.exists())

    def test_r78_manager_uses_templates(self):
        """R78, R72, R73: an automation manager who is not an administrator
        saves an automation as a template and creates automations from the
        built-in templates, messages and server action included. Server
        actions of a template the module did not ship are created with the
        manager's own rights only."""
        manager = self.user_automation
        # Community checks that a new email template of leads can be rendered
        # on a lead, so the manager also reads leads.
        manager.group_ids += self.env.ref("sales_team.group_sale_salesman_all_leads")
        self.assertFalse(manager.has_group("base.group_system"))
        Template = self.env["automation.template"].with_user(manager)
        spring = Template.browse(self.new_lead.id)._create_automation("Spring leads")
        self.assertEqual(len(spring.automation_step_ids), 3)
        reminder = spring.automation_step_ids.filtered(lambda s: s.step_type == "sms")
        self.assertEqual(
            reminder.sudo().sms_template_id.name, "Quick reminder (Spring leads)"
        )
        action_step = spring.automation_step_ids.filtered(
            lambda s: s.step_type == "action"
        )
        self.assertEqual(
            action_step.sudo().server_action_id.code,
            "records.write({'priority': '2'})",
        )
        quiet = Template.browse(self.quiet_contacts.id)._create_automation("Quiet")
        self.assertEqual(len(quiet.automation_step_ids), 2)

        conf = self._create_configuration(
            "Mine", domain="[('type', '=', 'lead')]", user=manager
        )
        self._create_step(conf, "Hello", "mail")
        saved = conf._create_template("Mine")
        self.assertEqual(saved.create_uid, manager)
        copy = saved.with_user(manager)._create_automation("Mine again")
        self.assertEqual(len(copy.automation_step_ids), 1)

        # The same content, once changed, is no longer the module's own.
        data = self.new_lead._get_file_data()
        action_id = data["content"]["steps"][0]["steps"][1]["server_action_id"]
        data["content"]["server_actions"][action_id]["code"] = "records.unlink()"
        uploaded = self.env["automation.template"]._create_from_file_data(data)
        with self.assertRaises(AccessError):
            uploaded.with_user(manager)._create_automation("Not mine")

    def test_r78_company_rule(self):
        """R78: a template with a company is seen in that company only."""
        company_2 = self.env["res.company"].create({"name": "Second Company"})
        template = self.env["automation.template"].create(
            {"name": "Theirs", "model": "crm.lead", "company_id": company_2.id}
        )
        Template = self.env["automation.template"].with_user(self.user_automation)
        self.assertNotIn(template, Template.search([]))
        self.assertIn(self.new_lead, Template.search([]))
        self.user_automation.company_ids += company_2
        Template = Template.with_context(allowed_company_ids=company_2.ids)
        self.assertIn(template, Template.search([]))

    def test_r78_trust_cannot_be_claimed_by_a_client(self):
        """R78: the context comes from the client, so a manager who sends the
        module's own context keys gets no more rights: they cannot import a
        server action, forge an external id or edit a built-in template."""
        manager = self.user_automation
        manager.group_ids += self.env.ref("sales_team.group_sale_salesman_all_leads")
        self.assertFalse(manager.has_group("base.group_system"))
        claimed = {
            "automation_template_trusted_content": True,
            "automation_template_xmlid_sudo": True,
            "automation_template_builtin_load": True,
            "install_mode": True,
        }
        data = {
            "name": "Forged",
            "model_id": "crm.model_crm_lead",
            "server_actions": {
                "__export__.forged_action": {
                    "name": {"en_US": "Forged"},
                    "state": "code",
                    "model_id": "crm.model_crm_lead",
                    "binding_type": "action",
                    "code": "records.unlink()",
                }
            },
        }
        Configuration = (
            self.env["automation.configuration"]
            .with_user(manager)
            .with_context(**claimed)
        )
        with self.assertRaises(AccessError), self.cr.savepoint():
            Configuration.create_document_from_attachment(
                base64.b64encode(json.dumps(data).encode())
            )
        self.assertFalse(
            self.env["ir.actions.server"].search([("name", "=", "Forged")])
        )
        with self.assertRaises(AccessError), self.cr.savepoint():
            Configuration._get_external_xmlid(
                self.mail_template, module="base", name="forged"
            )
        template = self.new_lead.with_user(manager).with_context(**claimed)
        with self.assertRaises(UserError):
            template.name = "Changed"
