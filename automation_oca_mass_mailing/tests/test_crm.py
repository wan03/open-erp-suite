# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import time
from datetime import datetime

from lxml import etree

from odoo.tests import tagged

from odoo.addons.mail.tests.common import mail_new_test_user

from .common import DAY, HOUR, T0, AutomationMassMailingCase

# The fields of R39 and R40.
CRM_FIELDS = [
    "crm_lead_count",
    "crm_lead_won_count",
    "crm_enrolled_count",
    "crm_converted_count",
    "crm_won_count",
    "crm_conversion_rate",
    "crm_win_rate",
]


@tagged("post_install", "-at_install")
class TestCrmFigures(AutomationMassMailingCase):
    def _create_server_action_automation(self, name, domain):
        configuration = self._create_configuration(name, domain=domain)
        self._create_step(
            configuration,
            "Mark hot",
            "action",
            server_action_id=self.action_mark_hot.id,
        )
        return configuration

    def _participant_res_ids(self, configuration):
        return set(
            self.env["automation.record"]
            .search([("configuration_id", "=", configuration.id)])
            .mapped("res_id")
        )

    def test_at19_participant_conversions(self):
        """AT-19 (R40, R45): leads archived and saved before enrolment are not
        enrolled; of L1 and L5 enrolled at T0, only L1 is converted and won
        after enrolment."""
        lead_5 = self.env["crm.lead"].create(
            {
                "name": "Hugo Prado",
                "type": "opportunity",
                "email_from": "hugo@example.com",
                "country_id": self.country_us.id,
            }
        )
        lead_5.write({"date_conversion": datetime(2026, 3, 1, 10, 0, 0)})
        # R45: archive L2 and L3, and save, before any enrolment.
        (self.lead_2 | self.lead_3).action_archive()
        self.env.flush_all()
        a4 = self._create_server_action_automation("Lead nurture", "[]")
        by_name = self._create_server_action_automation(
            "Ben only", "[('name', '=', 'Ben Ortiz')]"
        )
        active_only = self._create_server_action_automation(
            "Active only", "[('active', '=', True)]"
        )
        with self.at(T0):
            for configuration in a4 | by_name | active_only:
                configuration.start_automation()
                configuration.run_automation()
        self.assertEqual(self._participant_res_ids(a4), {self.lead_1.id, lead_5.id})
        self.assertEqual(self._participant_res_ids(by_name), set())
        self.assertEqual(
            self._participant_res_ids(active_only), {self.lead_1.id, lead_5.id}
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

    def _create_sales_manager(self, login, companies=None):
        values = {
            "login": login,
            "name": f"Sam {login}",
            "email": f"{login}@example.com",
            "groups": "base.group_user,sales_team.group_sale_manager,"
            "automation_oca.group_automation_user",
        }
        if companies:
            values.update(company_id=companies[0].id, company_ids=companies.ids)
        return mail_new_test_user(self.env, **values)

    def _won_stage(self):
        return self.env["crm.stage"].search([("is_won", "=", True)], limit=1)

    def _build_big_list(self, prefix, size):
        """A11 and its twin: one root server action step, ``size`` leads with
        no company, enrolled at T0; the first half converted at T0 + 1 h, the
        first tenth won at T0 + 1 day."""
        configuration = self._create_server_action_automation(
            f"{prefix} list", f"[('name', '=like', '{prefix} %')]"
        )
        leads = self.env["crm.lead"].create(
            [
                {
                    "name": f"{prefix} {index:04d}",
                    "email_from": f"{prefix.lower()}{index:04d}@example.com",
                    "type": "lead",
                    "company_id": False,
                }
                for index in range(1, size + 1)
            ]
        )
        with self.at(T0):
            configuration.start_automation()
            configuration.run_automation()
        with self.at(T0 + HOUR):
            leads[: size // 2].write(
                {"date_conversion": T0 + HOUR, "type": "opportunity"}
            )
        with self.at(T0 + DAY):
            leads[: size // 10].write({"stage_id": self._won_stage().id})
        return configuration

    def _read_crm_figures(self, configuration):
        """Read the R39 and R40 fields from a cold cache.

        :return: (values, SQL query count, seconds)
        """
        self.env.invalidate_all()
        queries_before = self.env.cr.sql_log_count
        started = time.perf_counter()
        values = configuration.read(CRM_FIELDS)[0]
        elapsed = time.perf_counter() - started
        return values, self.env.cr.sql_log_count - queries_before, elapsed

    def test_at26_performance(self):
        """AT-26 (R46): the CRM figures of an automation with 2,000
        participants are read in under a second, with as many SQL queries as
        for 20 participants."""
        a11 = self._build_big_list("Perf", 2000)
        twin = self._build_big_list("Small", 20)
        manager = self._create_sales_manager("perf_manager")
        a11_manager = a11.with_user(manager)
        twin_manager = twin.with_user(manager)
        self.assertEqual(a11.crm_enrolled_count, 2000)
        # Warm Odoo's caches (access rights, rules), then measure.
        self._read_crm_figures(twin_manager)
        values, queries_20, _elapsed = self._read_crm_figures(twin_manager)
        self.assertEqual(
            (values["crm_enrolled_count"], values["crm_converted_count"]), (20, 10)
        )
        values, queries_2000, elapsed = self._read_crm_figures(a11_manager)
        self.assertEqual(
            {fname: values[fname] for fname in CRM_FIELDS[2:]},
            {
                "crm_enrolled_count": 2000,
                "crm_converted_count": 1000,
                "crm_won_count": 200,
                "crm_conversion_rate": 50.0,
                "crm_win_rate": 10.0,
            },
        )
        self.assertEqual(queries_2000, queries_20)
        self.assertLess(elapsed, 1.0, f"read() took {elapsed:.2f} s")

    def test_at27_company_rules(self):
        """AT-27 (R42): the CRM figures count only leads with no company or of
        an active company; the leads list applies the user's own rights."""
        company_1 = self.env.company
        company_2 = self.env["res.company"].create({"name": "Second Example Co"})
        user = self._create_sales_manager("two_companies", company_1 | company_2)
        a12 = self._create_server_action_automation(
            "Two companies", "[('name', '=like', 'XC %')]"
        )
        self.assertFalse(a12.company_id)
        with self.at(T0 - HOUR):
            xc_one, xc_two = self.env["crm.lead"].create(
                [
                    {
                        "name": f"XC {name}",
                        "type": "lead",
                        "email_from": f"xc.{name.lower()}@example.com",
                        "company_id": company.id,
                        "campaign_id": a12.campaign_id.id,
                    }
                    for name, company in (("One", company_1), ("Two", company_2))
                ]
            )
        with self.at(T0):
            a12.with_context(
                allowed_company_ids=(company_1 | company_2).ids
            ).start_automation()
            a12.with_context(
                allowed_company_ids=(company_1 | company_2).ids
            ).run_automation()
        self.assertEqual(self._participant_res_ids(a12), {xc_one.id, xc_two.id})
        with self.at(T0 + HOUR):
            xc_two.stage_id = self._won_stage()
        self.assertEqual(xc_two.won_status, "won")

        a12_c1 = a12.with_user(user).with_context(allowed_company_ids=company_1.ids)
        a12_both = a12.with_user(user).with_context(
            allowed_company_ids=(company_1 | company_2).ids
        )
        self.assertRecordValues(
            a12_c1,
            [
                {
                    "crm_lead_count": 1,
                    "crm_lead_won_count": 0,
                    "crm_enrolled_count": 1,
                    "crm_converted_count": 0,
                    "crm_won_count": 0,
                }
            ],
        )
        # Same transaction, other active companies: other figures.
        self.assertRecordValues(
            a12_both,
            [
                {
                    "crm_lead_count": 2,
                    "crm_lead_won_count": 1,
                    "crm_enrolled_count": 2,
                    "crm_converted_count": 0,
                    "crm_won_count": 1,
                }
            ],
        )
        action = a12_c1.action_view_crm_leads()
        leads_c1 = (
            self.env["crm.lead"]
            .with_user(user)
            .with_context(allowed_company_ids=company_1.ids, **action["context"])
        )
        self.assertEqual(leads_c1.search(action["domain"]), xc_one)
        action = a12_c1.with_context(
            automation_figure="enrolled"
        ).action_view_crm_participants()
        self.assertEqual(leads_c1.search(action["domain"]), xc_one)
