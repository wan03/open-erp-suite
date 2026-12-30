# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from .common import T0, TemplateCase


@tagged("post_install", "-at_install")
class TestUseTemplate(TemplateCase):
    """Section E of specs/automation_oca_phase2.md: R73 and acceptance test
    30."""

    def test_30_new_lead_follow_up(self):
        """Test 30 (R73, R74): "Spring leads" from "New lead follow-up" is a
        draft automation with the template's steps, goal, campaign, step
        mailings and new copies of its messages; "Autumn leads" gets copies
        of its own."""
        content = self.new_lead.content
        wizard = self.env["automation.template.use"].create(
            {"template_id": self.new_lead.id, "name": "Spring leads"}
        )
        action = wizard.action_create()
        spring = self.env["automation.configuration"].browse(action["res_id"])
        self.assertEqual(action["res_model"], "automation.configuration")
        self.assertEqual(spring.name, "Spring leads")
        self.assertEqual(spring.state, "draft")
        self.assertEqual(spring.model, "crm.lead")
        self.assertEqual(spring.editable_domain, "[('type', '=', 'lead')]")
        self.assertFalse(spring.is_periodic)
        self.assertEqual(
            self.tree(spring),
            sorted(
                [
                    ("Thanks for your interest", "mail", False, "start", 0, "hours"),
                    (
                        "Quick reminder",
                        "sms",
                        "Thanks for your interest",
                        "mail_not_open",
                        3,
                        "days",
                    ),
                    (
                        "Raise priority",
                        "action",
                        "Thanks for your interest",
                        "mail_click",
                        0,
                        "hours",
                    ),
                ]
            ),
        )
        n1 = self.step_named(spring, "Thanks for your interest")
        n2 = self.step_named(spring, "Quick reminder")
        n3 = self.step_named(spring, "Raise priority")
        # The sending window of N1 (R60).
        self.assertEqual(n1.send_time_mode, "window")
        self.assertEqual(
            [
                n1.send_monday,
                n1.send_tuesday,
                n1.send_wednesday,
                n1.send_thursday,
                n1.send_friday,
                n1.send_saturday,
                n1.send_sunday,
            ],
            [True] * 5 + [False] * 2,
        )
        self.assertEqual((n1.send_hour_from, n1.send_hour_to), (9.0, 17.0))
        self.assertEqual(n1.send_tz_source, "recipient")
        self.assertEqual(n2.send_time_mode, "any")
        # The goal of R74.
        self.assertEqual(spring.goal_kind, "document")
        self.assertEqual(spring.goal_domain, "[('won_status', '=', 'won')]")
        self.assertEqual(
            spring.goal_date_field_id,
            self.env["ir.model.fields"]._get("crm.lead", "date_closed"),
        )
        self.assertEqual(
            spring.goal_amount_field_id,
            self.env["ir.model.fields"]._get("crm.lead", "expected_revenue"),
        )
        self.assertTrue(spring.goal_stop)
        self.assertEqual(spring.attribution_days, 30)
        self.assertEqual(spring.attribution_basis, "sent")
        # A new campaign and step mailings (phase 1 R10, R12).
        self.assertTrue(spring.campaign_id)
        self.assertEqual(spring.campaign_id.title, "Spring leads")
        self.assertTrue(n1.mailing_id)
        self.assertEqual(n1.mailing_id.mailing_type, "mail")
        self.assertEqual(n2.mailing_id.mailing_type, "sms")
        # New copies of the messages.
        self.assertEqual(
            n1.mail_template_id.name, "Thanks for your interest (Spring leads)"
        )
        self.assertEqual(n1.mail_template_id.subject, "Thanks for your interest")
        self.assertIn(
            "Thank you for getting in touch", str(n1.mail_template_id.body_html)
        )
        self.assertEqual(n1.mail_template_id.model, "crm.lead")
        self.assertEqual(n2.sms_template_id.name, "Quick reminder (Spring leads)")
        self.assertEqual(
            n2.sms_template_id.body,
            "Hello, we wrote to you a few days ago. Reply here or call us if you "
            "have any questions.",
        )
        self.assertEqual(n3.server_action_id.name, "Raise priority (Spring leads)")
        self.assertEqual(n3.server_action_id.model_id.model, "crm.lead")

        autumn = self.new_lead._create_automation("Autumn leads")
        a1 = self.step_named(autumn, "Thanks for your interest")
        a2 = self.step_named(autumn, "Quick reminder")
        a3 = self.step_named(autumn, "Raise priority")
        self.assertNotEqual(a1.mail_template_id, n1.mail_template_id)
        self.assertNotEqual(a2.sms_template_id, n2.sms_template_id)
        self.assertNotEqual(a3.server_action_id, n3.server_action_id)
        self.assertNotEqual(autumn.campaign_id, spring.campaign_id)
        self.assertEqual(
            a1.mail_template_id.name, "Thanks for your interest (Autumn leads)"
        )
        autumn_body = a1.mail_template_id.body_html
        n1.mail_template_id.body_html = "<p>Spring is here.</p>"
        self.assertEqual(a1.mail_template_id.body_html, autumn_body)
        self.assertEqual(self.new_lead.content, content)
        self.assertIn(
            "Thank you for getting in touch",
            self.new_lead._get_full_content()["mail_templates"][
                content["steps"][0]["mail_template_id"]
            ]["body_html"]["en_US"],
        )

    def test_r73_activity_types_reused_and_ab_test(self):
        """R73: activity types are reused by external id; the A/B settings
        and the version templates of "Bring back quiet contacts" are
        created, version B with a new copy of its template."""
        call = self.env.ref("mail.mail_activity_data_call")
        activity_types = self.env["mail.activity.type"].search_count([])
        automation = self.quiet_contacts._create_automation("Quiet ones")
        self.assertEqual(
            self.env["mail.activity.type"].search_count([]), activity_types
        )
        self.assertEqual(automation.state, "draft")
        self.assertEqual(automation.model, "res.partner")
        self.assertEqual(automation.goal_kind, "none")
        q1 = self.step_named(automation, "We miss you")
        q2 = self.step_named(automation, "Call the contact")
        self.assertEqual(q2.parent_id, q1)
        self.assertEqual(q2.step_type, "activity")
        self.assertEqual(q2.trigger_type, "mail_reply")
        self.assertEqual(q2.activity_type_id, call)
        self.assertEqual(q2.activity_summary, "Call the contact")
        self.assertEqual(q2.activity_user_type, "generic")
        self.assertEqual(
            q2.activity_user_field_id,
            self.env["ir.model.fields"]._get("res.partner", "user_id"),
        )
        self.assertTrue(q1.ab_enabled)
        self.assertEqual(
            (q1.ab_mode, q1.ab_test_share, q1.ab_decision),
            ("winner", 20, "auto"),
        )
        self.assertEqual((q1.ab_period, q1.ab_period_type), (2, "days"))
        self.assertEqual(q1.ab_metric, "click_rate")
        self.assertEqual(q1.ab_variant_ids.mapped("code"), ["A", "B"])
        variant_b = q1.ab_variant_ids.filtered(lambda v: v.code == "B")
        self.assertEqual(
            variant_b.mail_template_id.name, "Something new for you (Quiet ones)"
        )
        self.assertEqual(variant_b.mail_template_id.model, "res.partner")
        self.assertEqual(q1.mail_template_id.name, "We miss you (Quiet ones)")
        self.assertFalse(q1.ab_started_on)
        again = self.quiet_contacts._create_automation("Quiet again")
        self.assertNotEqual(
            self.step_named(again, "We miss you")
            .ab_variant_ids.filtered(lambda v: v.code == "B")
            .mail_template_id,
            variant_b.mail_template_id,
        )

    def test_r73_quotation_follow_up(self):
        """R73, R74: "Quotation follow-up" creates its automation when `sale`
        is installed (the test only runs then)."""
        if not self.sale_installed():
            self.assertFalse(self.quotation.available)
            return
        automation = self.quotation._create_automation("Quotes")
        self.assertEqual(automation.model, "sale.order")
        q1 = self.step_named(automation, "About your quotation")
        q2 = self.step_named(automation, "Call about the quotation")
        self.assertEqual((q1.trigger_interval, q1.trigger_interval_type), (2, "days"))
        self.assertEqual((q2.trigger_type, q2.trigger_interval), ("mail_not_reply", 3))
        self.assertEqual(automation.goal_kind, "document")
        self.assertFalse(automation.goal_date_field_id)
        self.assertEqual(automation.goal_amount_field_id.name, "amount_untaxed")
        self.assertEqual(automation.attribution_days, 14)

    def test_r73_company_of_template(self):
        """R73, R78 (our design): an automation made from a template with a
        company belongs to that company."""
        template = self.new_lead.copy({"company_id": self.env.company.id})
        automation = template._create_automation("Company leads")
        self.assertEqual(automation.company_id, self.env.company)
        self.assertFalse(self.new_lead._create_automation("Any company").company_id)

    def test_r73_new_automation_runs(self):
        """R73, R74: the automation made from "New lead follow-up" starts and
        sends its email, with the lead's contact name, inside its window."""
        self.lead_1.contact_name = "Ana Ruiz"
        self.env["crm.lead"].search([("id", "not in", self.leads.ids)]).write(
            {"active": False}
        )
        automation = self.new_lead._create_automation("Spring leads")
        with self.mock_mail_gateway(), self.at(T0):
            automation.start_automation()
            automation.run_automation()
            self.run_step_job()
            self.process_mail_queue()
            email = self.sent_email("ana@example.com")
        self.assertEqual(email["subject"], "Thanks for your interest")
        self.assertIn("Hello Ana Ruiz,", email["body"])
        self.assertIn("Thank you for getting in touch", email["body"])

    def test_r73_spanish(self):
        """R73, R74 and section 1: an automation made from a built-in template
        by a user who works in Spanish gets Spanish step names, and its
        messages carry their Spanish texts."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            ["automation_oca_template"], ["es_DO"], overwrite=True
        )
        template = self.new_lead.with_context(lang="es_DO")
        self.assertEqual(template.name, "Seguimiento de nuevos leads")
        automation = template._create_automation("Leads de primavera")
        n1 = automation.automation_step_ids.filtered(lambda s: not s.parent_id)
        self.assertEqual(n1.name, "Gracias por su interés")
        mail_es = n1.mail_template_id.with_context(lang="es_DO")
        self.assertEqual(mail_es.subject, "Gracias por su interés")
        self.assertEqual(
            mail_es.name, "Gracias por su interés (Leads de primavera)"
        )
        self.assertIn("Gracias por ponerse en contacto", str(mail_es.body_html))
        mail_en = n1.mail_template_id.with_context(lang="en_US")
        self.assertEqual(mail_en.subject, "Thanks for your interest")
        self.assertIn("Thank you for getting in touch", str(mail_en.body_html))
