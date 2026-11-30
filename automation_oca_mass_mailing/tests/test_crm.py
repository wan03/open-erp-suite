# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from lxml import etree

from odoo.tests import tagged

from .common import DAY, HOUR, T0, AutomationMassMailingCase


@tagged("post_install", "-at_install")
class TestCrmFigures(AutomationMassMailingCase):
    def test_at19_participant_conversions(self):
        """AT-19 (R40): of L1 and L5 enrolled at T0, only L1 is converted and
        won after enrolment."""
        # The filter is [], as in the spec: only L1 and L5 exist. (Archiving L2
        # and L3 would not do: automation_oca enrols archived records too.)
        (self.lead_2 | self.lead_3).unlink()
        lead_5 = self.env["crm.lead"].create(
            {
                "name": "Hugo Prado",
                "type": "opportunity",
                "email_from": "hugo@example.com",
            }
        )
        lead_5.write({"date_conversion": datetime(2026, 3, 1, 10, 0, 0)})
        a4 = self._create_configuration("Lead nurture", domain="[]")
        self._create_step(
            a4, "Mark hot", "action", server_action_id=self.action_mark_hot.id
        )
        with self.at(T0):
            a4.start_automation()
            a4.run_automation()
        participants = self.env["automation.record"].search(
            [("configuration_id", "=", a4.id)]
        )
        self.assertEqual(
            set(participants.mapped("res_id")), {self.lead_1.id, lead_5.id}
        )
        with self.at(T0 + 2 * HOUR):
            self.lead_1.convert_opportunity(self.env["res.partner"])
        self.assertEqual(self.lead_1.date_conversion, T0 + 2 * HOUR)
        won_stage = self.env["crm.stage"].search([("is_won", "=", True)], limit=1)
        with self.at(T0 + DAY):
            self.lead_1.stage_id = won_stage
        self.assertEqual(self.lead_1.won_status, "won")
        a4.invalidate_recordset()
        self.assertRecordValues(
            a4,
            [
                {
                    "crm_enrolled_count": 2,
                    "crm_converted_count": 1,
                    "crm_won_count": 1,
                    "crm_conversion_rate": 50.0,
                    "crm_win_rate": 50.0,
                }
            ],
        )
        leads = self.env["crm.lead"].with_context(active_test=False)
        for figure, expected in (
            ("enrolled", self.lead_1 | lead_5),
            ("converted", self.lead_1),
            ("won", self.lead_1),
        ):
            action = a4.with_context(
                automation_figure=figure
            ).action_view_crm_participants()
            self.assertEqual(leads.search(action["domain"]), expected, figure)

        # R40: lost (archived) leads count in Enrolled; deleted leads count in
        # Enrolled only.
        lead_5.action_set_lost()
        a4.invalidate_recordset()
        self.assertEqual(a4.crm_enrolled_count, 2)
        lead_5.unlink()
        a4.invalidate_recordset()
        self.assertEqual(a4.crm_enrolled_count, 2)
        self.assertEqual(a4.crm_converted_count, 1)

        # Other models show no participant figures; empty ones show 0.00.
        contacts = self._create_configuration(
            "Contacts", model=self.env["ir.model"]._get("res.partner")
        )
        self.assertEqual(contacts.crm_enrolled_count, 0)
        self.assertEqual(contacts.crm_conversion_rate, 0.0)

    def test_at20_visibility_without_rights(self):
        """AT-20 (R42, R35): an automation manager with neither CRM nor Email
        Marketing rights sees the email and SMS numbers, without buttons, and
        no CRM figure."""
        a1, s1, *_steps = self._create_a1()
        user = self.user_automation
        self.assertFalse(user.has_group("sales_team.group_sale_salesman"))
        self.assertFalse(user.has_group("mass_mailing.group_mass_mailing_user"))
        a1_user = a1.with_user(user)
        values = a1_user.read(["mail_sent_count", "sms_sent_count", "campaign_id"])[0]
        self.assertEqual(values["mail_sent_count"], 0)

        arch = etree.fromstring(
            a1_user.get_views([(False, "form")])["views"]["form"]["arch"]
        )
        field_names = set(arch.xpath("//field/@name"))
        button_names = set(arch.xpath("//button/@name"))
        for fname in (
            "mail_sent_count",
            "mail_opened_count",
            "mail_opened_rate",
            "sms_sent_count",
            "sms_bounced_rate",
        ):
            self.assertIn(fname, field_names)
        self.assertNotIn("action_view_traces", button_names)
        self.assertNotIn("action_open_campaign", button_names)
        for fname in ("crm_lead_count", "crm_enrolled_count", "crm_won_count"):
            self.assertNotIn(fname, field_names)
        self.assertNotIn("action_view_crm_leads", button_names)
        self.assertNotIn("action_view_crm_participants", button_names)

        step_arch = etree.fromstring(
            s1.with_user(user).get_views([(False, "form")])["views"]["form"]["arch"]
        )
        self.assertIn("mail_sent_count", step_arch.xpath("//field/@name"))
        self.assertNotIn("mailing_id", step_arch.xpath("//field/@name"))
        self.assertNotIn("mailing_crm_lead_count", step_arch.xpath("//field/@name"))
        self.assertNotIn("action_open_step_mailing", step_arch.xpath("//button/@name"))
        # The step form opens for this user (no access error on the mailing).
        s1.with_user(user).web_read(
            {"name": {}, "mail_sent_count": {}, "sms_sent_count": {}}
        )

        # Users with the rights see the buttons and the CRM figures.
        user.group_ids += self.env.ref(
            "mass_mailing.group_mass_mailing_user"
        ) + self.env.ref("sales_team.group_sale_salesman")
        arch = etree.fromstring(
            a1.with_user(user).get_views([(False, "form")])["views"]["form"]["arch"]
        )
        self.assertIn("action_view_traces", arch.xpath("//button/@name"))
        self.assertIn("crm_lead_count", arch.xpath("//field/@name"))
        self.assertIn("crm_enrolled_count", arch.xpath("//field/@name"))
