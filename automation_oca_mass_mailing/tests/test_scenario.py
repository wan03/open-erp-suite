# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 4 to 10, 15 to 18 and 21: automation A1 over fixture F1.

Each test replays the steps it continues from (``_at04`` ...), inside one
email and one SMS gateway mock, so no real email or SMS goes out."""

import re

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import DAY, HOUR, REPLY_TEMPLATE, T0, AutomationMassMailingCase

TRACKING_PIXEL = re.compile(r"<img[^>]*>")
FIGURE_FIELDS = [
    f"{channel}_{figure}_{kind}"
    for channel, figures in (
        ("mail", ("sent", "opened", "clicked", "replied", "bounced")),
        ("sms", ("sent", "clicked", "bounced")),
    )
    for figure in figures
    for kind in (("count",) if figure == "sent" else ("count", "rate"))
]
# AT-15, as the spec gives them: S1's emails and S2's SMS.
S1_EMAIL_FIGURES = {
    "mail_sent_count": 3,
    "mail_opened_count": 2,
    "mail_opened_rate": 100.0,
    "mail_clicked_count": 1,
    "mail_clicked_rate": 50.0,
    "mail_replied_count": 1,
    "mail_replied_rate": 50.0,
    "mail_bounced_count": 1,
    "mail_bounced_rate": 33.33,
}
S2_SMS_FIGURES = {
    "sms_sent_count": 3,
    "sms_clicked_count": 1,
    "sms_clicked_rate": 50.0,
    "sms_bounced_count": 1,
    "sms_bounced_rate": 33.33,
}
NO_EMAIL = dict.fromkeys(S1_EMAIL_FIGURES, 0)
NO_SMS = dict.fromkeys(S2_SMS_FIGURES, 0)
# On A1, S4's email to L2 counts too: it was sent when the mail queue ran
# after test 9's step job, so it has a sent time. Sent 4, of which 1 bounced.
A1_EMAIL_FIGURES = {
    "mail_sent_count": 4,
    "mail_opened_count": 2,
    "mail_opened_rate": 66.67,
    "mail_clicked_count": 1,
    "mail_clicked_rate": 33.33,
    "mail_replied_count": 1,
    "mail_replied_rate": 33.33,
    "mail_bounced_count": 1,
    "mail_bounced_rate": 25.0,
}
SHORT_LINK_AU = re.compile(r"/r/(?P<code>\w+)/au/(?P<step>\d+)/(?P<token>\w+)$")


@tagged("post_install", "-at_install")
class TestScenario(AutomationMassMailingCase):
    def setUp(self):
        super().setUp()
        self.a1, self.s1, self.s2, self.s3, self.s4, self.s5 = self._create_a1()
        self.campaign = self.a1.campaign_id
        self._setup_f2()

    def _setup_f2(self):
        """Fixture F2: sales team T1 whose alias creates leads, contacts P1
        and P2, templates MT2 (Reply-To: T1's alias) and MT3 (no Reply-To),
        and automations A6 and A7 on contacts."""
        self.team_1 = self.env["crm.team"].create(
            {"name": "Direct sales", "use_leads": True, "alias_name": "direct-sales"}
        )
        self.team_1_alias = self.team_1.alias_id.alias_full_name
        self.assertEqual(self.team_1_alias, f"direct-sales@{self.alias_domain}")
        self.partner_1, self.partner_2 = self.env["res.partner"].create(
            [
                {
                    "name": "Eva Soto",
                    "email": "eva@example.com",
                    "country_id": self.country_us.id,
                },
                {
                    "name": "Fede Cruz",
                    "email": "fede@example.com",
                    "country_id": self.country_us.id,
                },
            ]
        )
        model_partner = self.env["ir.model"]._get("res.partner")
        self.mail_template_2, self.mail_template_3 = self.env["mail.template"].create(
            [
                {
                    "name": "MT2",
                    "model_id": model_partner.id,
                    "subject": "Hello from our team",
                    "body_html": self.mail_template.body_html,
                    "reply_to": self.team_1_alias,
                },
                {
                    "name": "MT3",
                    "model_id": model_partner.id,
                    "subject": "Hello from our team",
                    "body_html": self.mail_template.body_html,
                },
            ]
        )
        self.a6 = self._create_configuration(
            "Contact outreach",
            domain="[('email', '=', 'eva@example.com')]",
            model=model_partner,
        )
        self.c1 = self._create_step(
            self.a6, "Hello", "mail", mail_template_id=self.mail_template_2.id
        )
        self.a7 = self._create_configuration(
            "Contact note",
            domain="[('email', '=', 'fede@example.com')]",
            model=model_partner,
        )
        self.c2 = self._create_step(
            self.a7, "Note", "mail", mail_template_id=self.mail_template_3.id
        )

    # ------------------------------------------------------------
    # The steps of the scenario
    # ------------------------------------------------------------

    def _at04(self):
        """AT-4 (R28, R30, R34, R47, R48): the welcome emails, their traces
        and links. The step job queues the emails; the mail queue sends
        them."""
        with self.at(T0):
            self.a1.start_automation()
            self.a1.run_automation()
            self.run_step_job()
        # R30, R47, R48: between the step job and the mail queue.
        queued = self.env["mail.mail"].search(
            [("model", "=", "crm.lead"), ("res_id", "in", self.leads.ids)]
        )
        self.assertEqual(len(queued), 3, "three queued emails, one per lead")
        self.assertEqual(set(queued.mapped("res_id")), set(self.leads.ids))
        self.assertEqual(set(queued.mapped("state")), {"outgoing"})
        self.assertFalse(self._mails, "no email handed to the mail server yet")
        for lead in self.leads:
            trace = self.traces(self.s1, lead)
            self.assertEqual(trace.trace_status, "outgoing")
            self.assertFalse(trace.sent_datetime)
            record_step = self.record_step(self.s1, lead)
            self.assertEqual(record_step.state, "done")
            self.assertEqual(len(self.record_step(self.s2, lead)), 1)
            self.assertEqual(self.record_step(self.s2, lead).parent_id, record_step)
        self.assertTrue(self.mail_queue_triggers(call_at=T0))
        participants = self.env["automation.record"].search(
            [("configuration_id", "=", self.a1.id)]
        )
        self.assertEqual(set(participants.mapped("res_id")), set(self.leads.ids))
        mailing = self.s1.mailing_id
        mails = self._new_mails.filtered(lambda m: m.model == "crm.lead")
        self.assertEqual(len(mails), 3, "three emails, one per lead")
        self.assertEqual(set(mails.mapped("res_id")), set(self.leads.ids))
        traces = self.traces(self.s1)
        self.assertEqual(len(traces), 3)
        self.assertEqual(set(traces.mapped("trace_type")), {"mail"})
        for lead in self.leads:
            mail = mails.filtered(lambda m, lead=lead: m.res_id == lead.id)
            trace = self.traces(self.s1, lead)
            self.assertEqual(len(trace), 1)
            self.assertEqual(trace.message_id, mail.message_id)
            self.assertEqual(
                trace.automation_record_step_id, self.record_step(self.s1, lead)
            )
            self.assertEqual(trace.email, lead.email_from)
            self.assertEqual(trace.model, "crm.lead")
            self.assertEqual(trace.campaign_id, self.campaign)
            self.assertFalse(mail.mailing_id, "the email keeps mailing_id empty")

        tracker = self.env["link.tracker"].search(
            [("url", "=", "https://example.com/offer")]
        )
        self.assertEqual(len(tracker), 1)
        self.assertEqual(tracker.campaign_id, self.campaign)
        self.assertEqual(tracker.medium_id, self.env.ref("utm.utm_medium_email"))
        self.assertEqual(tracker.source_id, mailing.source_id)
        for parameter in ("utm_campaign", "utm_medium", "utm_source"):
            self.assertIn(f"{parameter}=", tracker.redirected_url)

        # After the mail queue: the three emails left, their traces are sent.
        with self.at(T0):
            self.process_mail_queue()
        for lead in self.leads:
            body = self.sent_email(lead.email_from)["body"]
            record_step = self.record_step(self.s1, lead)
            pixels = TRACKING_PIXEL.findall(body)
            self.assertEqual(len(pixels), 1, "exactly one tracking pixel")
            self.assertIn("/automation_oca/track/", pixels[0])
            short_links = [url for url in self.links(body) if "/r/" in url]
            self.assertEqual(len(short_links), 1)
            self.assertNotIn("/m/", short_links[0])
            match = SHORT_LINK_AU.search(short_links[0])
            self.assertTrue(match, short_links[0])
            self.assertEqual(int(match["step"]), record_step.id)
            self.assertEqual(match["code"], tracker.code)
            trace = self.traces(self.s1, lead)
            self.assertEqual(trace.trace_status, "sent")
            self.assertEqual(trace.sent_datetime, T0)

    def _at05(self):
        """AT-5 (R31, R32): L1 opens its email, then clicks the offer."""
        trace = self.traces(self.s1, self.lead_1)
        record_step = self.record_step(self.s1, self.lead_1)
        pixel_url = record_step._get_mail_tracking_url()
        with self.at(T0 + HOUR):
            response = self._http_request(self.url_open, self.url_path(pixel_url))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(trace.trace_status, "open")
        self.assertEqual(trace.open_datetime, T0 + HOUR)

        short_link = next(
            url
            for url in self.links(self.sent_email("ana@example.com")["body"])
            if "/r/" in url
        )
        with self.at(T0 + 2 * HOUR):
            response = self._http_request(
                self.url_open, self.url_path(short_link), allow_redirects=False
            )
        self.assertEqual(response.status_code, 301)
        self.assertEqual(trace.links_click_datetime, T0 + 2 * HOUR)
        click = self.env["link.tracker.click"].search(
            [("automation_record_step_id", "=", record_step.id)]
        )
        self.assertEqual(len(click), 1)
        self.assertEqual(click.mailing_trace_id, trace)
        self.assertEqual(click.mass_mailing_id, self.s1.mailing_id)
        self.assertEqual(click.campaign_id, self.campaign)

    def _process_reply(self, email_from, to, references, msg_id, moment):
        """Process a reply through Community's incoming mail gateway."""
        raw = REPLY_TEMPLATE.format(
            email_from=email_from,
            to=to,
            subject="Re: Welcome",
            msg_id=msg_id,
            references=references,
        )
        with self.at(moment):
            self.env["mail.thread"].sudo().message_process(False, raw)
        return self.env["mail.message"].search([("message_id", "=", msg_id)])

    def _lead_count(self):
        return self.env["crm.lead"].with_context(active_test=False).search_count([])

    def _at06(self):
        """AT-6 (R33): replies through the gateway; where they land depends
        on the email's Reply-To. L3's email bounces.

        :return: N1, the lead created from P1's reply to T1's alias
        """
        # Reply on a campaign over leads (MT1 has no Reply-To): the reply is
        # posted on L2 and creates no lead.
        trace_l2 = self.traces(self.s1, self.lead_2)
        reply_to_l2 = self.sent_email("ben@example.com")["reply_to"]
        self.assertTrue(reply_to_l2)
        leads_before = self._lead_count()
        message = self._process_reply(
            "ben@example.com",
            reply_to_l2,
            trace_l2.message_id,
            "<reply-ben-1@example.com>",
            T0 + 3 * HOUR,
        )
        self.assertEqual(trace_l2.trace_status, "reply")
        self.assertEqual(trace_l2.reply_datetime, T0 + 3 * HOUR)
        self.assertEqual(self.record_step(self.s1, self.lead_2).mail_status, "reply")
        self.assertEqual(len(message), 1)
        self.assertEqual((message.model, message.res_id), ("crm.lead", self.lead_2.id))
        self.assertEqual(self._lead_count(), leads_before, "no lead is created")

        # Reply to a sales team alias, campaign over contacts (A6, MT2).
        with self.at(T0):
            self.a6.start_automation()
            self.a6.run_automation()
            self.run_steps()
        email_p1 = self.sent_email("eva@example.com")
        self.assertIn(self.team_1_alias, email_p1["reply_to"])
        trace_p1 = self.traces(self.c1, self.partner_1)
        self.assertEqual(trace_p1.trace_status, "sent")
        self._process_reply(
            "eva@example.com",
            self.team_1_alias,
            trace_p1.message_id,
            "<reply-eva-1@example.com>",
            T0 + 3 * HOUR,
        )
        self.assertEqual(trace_p1.trace_status, "reply")
        n1 = self.env["crm.lead"].search([("email_from", "ilike", "eva@example.com")])
        self.assertEqual(len(n1), 1, "the reply to T1's alias creates lead N1")
        self.assertEqual(n1.team_id, self.team_1)
        self.assertEqual(n1.campaign_id, self.a6.campaign_id)
        self.assertEqual(n1.source_id, self.c1.mailing_id.source_id)
        self.assertEqual(n1.medium_id, self.env.ref("utm.utm_medium_email"))

        # Reply with the default reply address, campaign over contacts (A7,
        # MT3): the reply is posted on P2 and creates no lead.
        with self.at(T0):
            self.a7.start_automation()
            self.a7.run_automation()
            self.run_steps()
        reply_to_p2 = self.sent_email("fede@example.com")["reply_to"]
        self.assertTrue(reply_to_p2)
        self.assertNotIn(self.team_1_alias, reply_to_p2)
        trace_p2 = self.traces(self.c2, self.partner_2)
        leads_before = self._lead_count()
        message = self._process_reply(
            "fede@example.com",
            reply_to_p2,
            trace_p2.message_id,
            "<reply-fede-1@example.com>",
            T0 + 3 * HOUR,
        )
        self.assertEqual(trace_p2.trace_status, "reply")
        self.assertEqual(len(message), 1)
        self.assertEqual(
            (message.model, message.res_id), ("res.partner", self.partner_2.id)
        )
        self.assertEqual(self._lead_count(), leads_before, "no lead is created")

        # A bounce for L3's Message-ID, through _routing_handle_bounce.
        trace_l3 = self.traces(self.s1, self.lead_3)
        with self.at(T0 + 4 * HOUR):
            self.gateway_mail_trace_bounce(self.s1.mailing_id, self.lead_3)
        self.assertEqual(trace_l3.trace_status, "bounce")
        self.assertEqual(trace_l3.failure_type, "mail_bounce")
        self.assertEqual(self.record_step(self.s1, self.lead_3).mail_status, "bounce")
        return n1

    def _at07(self):
        """AT-7 (R19): the SMS of S2, one day later."""
        self._clear_sms_sent()
        with self.at(T0 + DAY):
            self.run_steps()
        mailing = self.s2.mailing_id
        self.assertEqual(len(self._new_sms), 3, "three SMS queued")
        traces = self.traces(self.s2)
        self.assertEqual(len(traces), 3)
        self.assertEqual(set(traces.mapped("trace_type")), {"sms"})
        stop_text = self.env["sms.composer"]._get_unsubscribe_info("")
        for lead in self.leads:
            trace = self.traces(self.s2, lead)
            record_step = self.record_step(self.s2, lead)
            self.assertEqual(len(trace), 1)
            self.assertEqual(trace.automation_record_step_id, record_step)
            self.assertEqual(record_step.state, "done")
            self.assertEqual(trace.trace_status, "outgoing")
            sms = self._new_sms.filtered(lambda s, t=trace: s.id == t.sms_id_int)
            self.assertEqual(len(sms), 1)
            self.assertEqual(sms.mailing_id, mailing)
            self.assertRegex(sms.body, rf"https?://\S+/r/\w+/s/{sms.id}(\s|$)")
            self.assertIn(stop_text, sms.body)
            self.assertIn(f"/sms/{mailing.id}/{trace.sms_code}", sms.body)
            # The children of S2: S3 and S4 wait, S5 is due two days later.
            self.assertFalse(self.record_step(self.s3, lead).scheduled_date)
            self.assertFalse(self.record_step(self.s4, lead).scheduled_date)
            self.assertEqual(
                self.record_step(self.s5, lead).scheduled_date, T0 + 3 * DAY
            )

        with self.at(T0 + DAY):
            self.send_sms_queue()
        for trace in self.traces(self.s2):
            self.assertEqual(trace.sent_datetime, T0 + DAY)
        self.assertEqual(len(self._sms), 3)
        self.assertEqual(mailing.state, "done")
        self.assertFalse(mailing.kpi_mail_required)

    def _at08(self):
        """AT-8 (R24): L1 clicks its SMS link."""
        moment = T0 + DAY + HOUR
        with self.at(moment):
            self._http_request(self.gateway_sms_click, self.s2.mailing_id, self.lead_1)
        s3_l1 = self.record_step(self.s3, self.lead_1)
        s4_l1 = self.record_step(self.s4, self.lead_1)
        self.assertEqual(s3_l1.state, "scheduled")
        self.assertEqual(s3_l1.scheduled_date, moment)
        self.assertEqual(s4_l1.state, "rejected")
        with self.at(moment):
            self.run_steps()
        self.assertEqual(s3_l1.state, "done")
        self.assertEqual(self.lead_1.priority, "3")
        # A second click changes no participant step.
        with self.at(moment + HOUR):
            self._http_request(self.gateway_sms_click, self.s2.mailing_id, self.lead_1)
            self.run_steps()
        self.assertEqual(s3_l1.state, "done")
        self.assertEqual(s3_l1.scheduled_date, moment)
        self.assertEqual(s4_l1.state, "rejected")
        self.assertEqual(
            len(
                self.env["automation.record.step"].search(
                    [
                        ("configuration_step_id", "=", self.s3.id),
                        ("record_id.res_id", "=", self.lead_1.id),
                    ]
                )
            ),
            1,
        )

    def _at09(self):
        """AT-9 (R25): L2's SMS bounces."""
        moment = T0 + DAY + 2 * HOUR
        with self.at(moment):
            self._http_request(
                self.gateway_sms_bounce,
                self.s2.mailing_id,
                self.lead_2,
                error_code="invalid_destination",
            )
        trace = self.traces(self.s2, self.lead_2)
        self.assertEqual(trace.trace_status, "bounce")
        s4_l2 = self.record_step(self.s4, self.lead_2)
        self.assertEqual(s4_l2.state, "scheduled")
        self.assertEqual(s4_l2.scheduled_date, moment)
        self.assertEqual(self.record_step(self.s3, self.lead_2).state, "rejected")
        mails_before = self._new_mails
        sent_before = len(self._mails)
        with self.at(moment):
            self.run_step_job()
        new_mails = self._new_mails - mails_before
        self.assertEqual(len(new_mails), 1)
        self.assertEqual(new_mails.subject, "Welcome")
        self.assertEqual(new_mails.res_id, self.lead_2.id)
        self.assertEqual(new_mails.recipient_ids.mapped("email"), ["ben@example.com"])
        self.assertEqual(new_mails.state, "outgoing", "R47: the email is queued")
        self.assertEqual(len(self._mails), sent_before, "nothing handed yet")
        s4_trace = self.traces(self.s4, self.lead_2)
        self.assertEqual(s4_trace.trace_status, "outgoing")
        self.assertEqual(s4_l2.state, "done")
        with self.at(moment):
            self.process_mail_queue()
        self.assertEqual(len(self._mails), sent_before + 1)
        self.assertIn("ben@example.com", str(self._mails[-1]["email_to"]))
        self.assertEqual(s4_trace.trace_status, "sent")

    def _at10(self):
        """AT-10 (R23): "no click within 2 days" runs only for L3."""
        with self.at(T0 + 3 * DAY):
            self.run_steps()
        self.assertEqual(self.record_step(self.s5, self.lead_1).state, "rejected")
        self.assertEqual(self.record_step(self.s5, self.lead_2).state, "rejected")
        self.assertEqual(self.record_step(self.s5, self.lead_3).state, "done")
        self.assertEqual(self.lead_3.priority, "1")
        self.assertNotEqual(self.lead_2.priority, "1")

    def _figures(self, record):
        record.invalidate_recordset()
        return {fname: record[fname] for fname in FIGURE_FIELDS}

    def _run_until_at10(self):
        self._at04()
        self._at05()
        self._at06()
        self._at07()
        self._at08()
        self._at09()
        self._at10()

    # ------------------------------------------------------------
    # Tests
    # ------------------------------------------------------------

    def test_at04_emails_traces_and_links(self):
        """AT-4 (R28, R30, R34)."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()

    def test_at05_open_and_click(self):
        """AT-5 (R31, R32)."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
            self._at05()

    def test_at06_reply_and_bounce(self):
        """AT-6 (R33)."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
            self._at06()

    def test_at07_sms(self):
        """AT-7 (R19)."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
            self._at07()

    def test_at08_sms_click(self):
        """AT-8 (R24)."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
            self._at07()
            self._at08()

    def test_at09_sms_bounce(self):
        """AT-9 (R25)."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
            self._at07()
            self._at09()

    def test_at10_sms_not_clicked(self):
        """AT-10 (R23)."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
            self._at07()
            self._at08()
            self._at09()
            self._at10()

    def test_at15_figures_and_reports(self):
        """AT-15 (R35, R36, R37, R38): figures on A1, S1 and S2, Community's
        reports, the trace lists and the campaign button."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._run_until_at10()
        s4_trace = self.traces(self.s4, self.lead_2)
        self.assertEqual(len(s4_trace), 1)
        self.assertEqual(s4_trace.sent_datetime, T0 + DAY + 2 * HOUR)

        self.assertEqual(self._figures(self.a1), A1_EMAIL_FIGURES | S2_SMS_FIGURES)
        # A6 and A7 of test 6 have their own campaigns: one replied email each.
        for contacts in (self.a6, self.a7):
            self.assertNotEqual(contacts.campaign_id, self.campaign)
            figures = self._figures(contacts)
            self.assertEqual(
                (figures["mail_sent_count"], figures["mail_replied_count"]), (1, 1)
            )
        self.assertEqual(self._figures(self.s1), S1_EMAIL_FIGURES | NO_SMS)
        self.assertEqual(self._figures(self.s2), NO_EMAIL | S2_SMS_FIGURES)

        # R37: Email Marketing's trace analysis, under the automation campaign.
        self.env.flush_all()
        rows = self.env["mailing.trace.report"]._read_group(
            [("campaign", "=", self.campaign.name), ("mailing_type", "=", "mail")],
            ["campaign"],
            ["sent:sum", "scheduled:sum"],
        )
        self.assertEqual(rows, [(self.campaign.name, 4, 4)])
        rows = self.env["mailing.trace.report"]._read_group(
            [("campaign", "=", self.campaign.name)], ["name"], ["sent:sum"]
        )
        self.assertIn((self.s1.mailing_id.name, 3), rows)
        # R37: the UTM campaign's statistics and the step mailing's own form.
        self.assertEqual(
            self.campaign.mailing_mail_ids, self.s1.mailing_id | self.s4.mailing_id
        )
        self.assertRecordValues(
            self.s1.mailing_id,
            [{"sent": 3, "delivered": 2, "opened": 2, "clicked": 1, "replied": 1}],
        )

        # R35: as an Email Marketing user, Opened lists L1's and L2's traces.
        self.user_marketing.group_ids += self.env.ref(
            "automation_oca.group_automation_user"
        )
        a1_marketing = self.a1.with_user(self.user_marketing)
        action = a1_marketing.with_context(
            automation_figure="mail_opened"
        ).action_view_traces()
        self.assertEqual(action["res_model"], "mailing.trace")
        opened = (
            self.env["mailing.trace"]
            .with_user(self.user_marketing)
            .search(action["domain"])
        )
        self.assertEqual(
            opened,
            self.traces(self.s1, self.lead_1) | self.traces(self.s1, self.lead_2),
        )
        action = a1_marketing.with_context(
            automation_figure="sms_bounced"
        ).action_view_traces()
        self.assertEqual(
            self.env["mailing.trace"].search(action["domain"]),
            self.traces(self.s2, self.lead_2),
        )
        # R36: the step's own buttons.
        action = (
            self.s2.with_user(self.user_marketing)
            .with_context(automation_figure="sms_clicked")
            .action_view_traces()
        )
        self.assertEqual(
            self.env["mailing.trace"].search(action["domain"]),
            self.traces(self.s2, self.lead_1),
        )
        # R38: the campaign button.
        action = self.a1.action_open_campaign()
        self.assertEqual(
            (action["res_model"], action["res_id"]), ("utm.campaign", self.campaign.id)
        )

    def test_at16_campaign_locked_after_sending(self):
        """AT-16 (R11)."""
        other_campaign = self.env["utm.campaign"].create({"title": "Other"})
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
        with self.assertRaises(UserError):
            self.a1.campaign_id = other_campaign
        self.assertEqual(self.a1.campaign_id, self.campaign)

        fresh = self._create_configuration("Autumn follow-up")
        e1 = self._create_step(fresh, "Hello", "mail")
        t1 = self._create_step(fresh, "Text", "sms")
        fresh.campaign_id = other_campaign
        self.assertEqual(e1.mailing_id.campaign_id, other_campaign)
        self.assertEqual(t1.mailing_id.campaign_id, other_campaign)

    def test_at17_kind_change_archives_traced_mailing(self):
        """AT-17 (R13), second part: after test 15, S1 becomes a server action;
        its traced step mailing is archived, not deleted."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._run_until_at10()
        old_mailing = self.s1.mailing_id
        figures_before = self._figures(self.a1)
        self.assertEqual(figures_before, A1_EMAIL_FIGURES | S2_SMS_FIGURES)
        self.s1.write(
            {"step_type": "action", "server_action_id": self.action_mark_hot.id}
        )
        self.assertFalse(self.s1.mailing_id)
        self.assertTrue(old_mailing.exists())
        self.assertFalse(old_mailing.active)
        self.assertFalse(old_mailing.automation_step_id)
        self.assertEqual(old_mailing.automation_configuration_id, self.a1)
        self.assertEqual(len(old_mailing.mailing_trace_ids), 3)
        # Section D counts archived step mailings.
        self.assertEqual(self._figures(self.a1), figures_before)
        # Back to email: a new step mailing.
        self.s1.write({"step_type": "mail", "mail_template_id": self.mail_template.id})
        self.assertTrue(self.s1.mailing_id)
        self.assertNotEqual(self.s1.mailing_id, old_mailing)

    def test_at18_attributed_leads(self):
        """AT-18 (R39, R41): N1 (from P1's reply to T1's alias) and N2 (won)
        carry A6's campaign; C1's step mailing counts N1 through its source.
        A1 and A7, whose replies created no lead, have no lead."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
            n1 = self._at06()
        n2 = self.env["crm.lead"].create(
            {
                "name": "N2 Fern Lagos",
                "type": "opportunity",
                "email_from": "fern@example.com",
                "campaign_id": self.a6.campaign_id.id,
            }
        )
        n2.action_set_won()
        (self.a1 | self.a6 | self.a7).invalidate_recordset()
        self.assertRecordValues(
            self.a1 | self.a6 | self.a7,
            [
                {"crm_lead_count": 0, "crm_lead_won_count": 0},
                {"crm_lead_count": 2, "crm_lead_won_count": 1},
                {"crm_lead_count": 0, "crm_lead_won_count": 0},
            ],
        )
        self.assertEqual(self.c1.mailing_crm_lead_count, 1)
        leads = self.env["crm.lead"].with_context(active_test=False)
        action = self.a6.action_view_crm_leads()
        self.assertEqual(leads.search(action["domain"]), n1 | n2)
        action = self.a6.with_context(automation_figure="won").action_view_crm_leads()
        self.assertEqual(leads.search(action["domain"]), n2)
        action = self.c1.action_view_mailing_leads()
        self.assertEqual(leads.search(action["domain"]), n1)

    def test_at21_sms_indicators(self):
        """AT-21 (R26)."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self._at04()
            self._at07()
            self._at08()
            self._at09()

        def indicators(lead):
            record_step = self.record_step(self.s2, lead)
            record_step.invalidate_recordset(["step_actions"])
            return {a["name"]: a["done"] for a in record_step.step_actions}

        self.assertEqual(
            indicators(self.lead_1), {"Sent": True, "Clicked": True, "Bounced": False}
        )
        self.assertEqual(
            indicators(self.lead_2), {"Sent": False, "Clicked": False, "Bounced": True}
        )
        self.assertEqual(
            indicators(self.lead_3), {"Sent": True, "Clicked": False, "Bounced": False}
        )
