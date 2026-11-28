# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from ..hooks import post_init_hook
from .common import T0, AutomationMassMailingCase


@tagged("post_install", "-at_install")
class TestStepMailing(AutomationMassMailingCase):
    def test_at01_campaign_and_step_mailings(self):
        """AT-1 (R10, R12): a manager without Email Marketing rights creates
        A1; the automation gets its campaign and each email or SMS step its
        step mailing. A copy gets a new campaign."""
        self.assertFalse(
            self.user_automation.has_group("mass_mailing.group_mass_mailing_user")
        )
        a1, s1, s2, s3, s4, s5 = self._create_a1(user=self.user_automation)
        campaign = a1.sudo().campaign_id
        self.assertEqual(campaign.title, "Spring follow-up")

        mailing_s1 = s1.sudo().mailing_id
        self.assertEqual(mailing_s1.mailing_type, "mail")
        self.assertEqual(mailing_s1.mailing_model_id, self.model_lead)
        self.assertEqual(mailing_s1.campaign_id, campaign)
        self.assertEqual(mailing_s1.subject, "Welcome")
        self.assertEqual(mailing_s1.state, "done")
        self.assertEqual(mailing_s1.medium_id, self.env.ref("utm.utm_medium_email"))
        self.assertTrue(mailing_s1.source_id)
        self.assertEqual(mailing_s1.automation_step_id, s1)
        self.assertFalse(
            self.env["crm.lead"].search_count(mailing_s1._get_recipients_domain()),
            "the step mailing's filter matches no lead",
        )

        mailing_s2 = s2.sudo().mailing_id
        self.assertEqual(mailing_s2.mailing_type, "sms")
        self.assertEqual(
            mailing_s2.medium_id,
            self.env["utm.medium"]._fetch_or_create_utm_medium(
                "sms", module="mass_mailing_sms"
            ),
        )
        self.assertEqual(s4.sudo().mailing_id.mailing_type, "mail")
        self.assertFalse(s3.mailing_id)
        self.assertFalse(s5.mailing_id)

        copy = a1.copy()
        self.assertTrue(copy.campaign_id)
        self.assertNotEqual(copy.campaign_id, a1.campaign_id)
        self.assertEqual(copy.campaign_id.title, copy.name)

    def test_at03_step_mailings_are_never_sent(self):
        """AT-3 (R14, R15): Community's send actions refuse step mailings, the
        queue job ignores them and the default mailing views hide them."""
        a1, s1, s2, _s3, s4, _s5 = self._create_a1()
        with self.assertRaises(UserError):
            s1.mailing_id.action_put_in_queue()
        with self.assertRaises(UserError):
            s2.mailing_id.action_send_sms()
        for action in (
            "action_launch",
            "action_schedule",
            "action_test",
            "action_retry_failed",
            "action_duplicate",
            "action_send_mail",
        ):
            with self.subTest(action=action), self.assertRaises(UserError):
                getattr(s1.mailing_id, action)()

        # Community's SMS delivery reports move a mailing to "sending".
        s2.mailing_id.write({"state": "sending", "kpi_mail_required": True})
        self.assertEqual(s2.mailing_id.state, "done")
        self.assertFalse(s2.mailing_id.kpi_mail_required)

        with self.mock_mail_gateway(), self.mockSMSGateway():
            # Community's queue job (_process_mass_mailing_queue), run as its cron.
            self.env.ref(
                "mass_mailing.ir_cron_mass_mailing_queue"
            ).sudo().method_direct_trigger()
        self.assertFalse(self._new_mails)
        self.assertFalse(self._new_sms)
        for mailing in (s1.mailing_id, s2.mailing_id):
            self.assertEqual(mailing.state, "done")
            self.assertFalse(mailing.kpi_mail_required)

        mail_step_mailings = s1.mailing_id | s4.mailing_id
        all_step_mailings = mail_step_mailings | s2.mailing_id
        eval_context = self.env["ir.actions.actions"]._get_eval_context()
        for xmlid, expected in (
            ("mass_mailing.mailing_mailing_action_mail", mail_step_mailings),
            ("mass_mailing_sms.mailing_mailing_action_sms", s2.mailing_id),
        ):
            action = self.env["ir.actions.act_window"]._for_xml_id(xmlid)
            action_context = safe_eval(action["context"], eval_context)
            action_domain = safe_eval(action["domain"], eval_context)
            mailings = self.env["mailing.mailing"].with_context(**action_context)
            with self.subTest(action=xmlid):
                self.assertFalse(mailings.search(action_domain) & all_step_mailings)
                # The module's search filter shows them.
                search_filter = [("automation_configuration_id", "!=", False)]
                self.assertEqual(
                    mailings.search(action_domain + search_filter)
                    & all_step_mailings,
                    expected,
                )
        # Outside those views, step mailings are found as usual.
        self.assertEqual(
            self.env["mailing.mailing"].search([("id", "in", all_step_mailings.ids)]),
            all_step_mailings,
        )
