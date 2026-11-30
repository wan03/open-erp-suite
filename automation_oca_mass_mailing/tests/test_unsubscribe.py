# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 25 (R44): unsubscribing from automation emails, through
Community's mass-mailing unsubscribe pages and email blocklist."""

import html
import re
from urllib.parse import urlsplit

from lxml import html as lxml_html

from odoo.tests import tagged

from .common import DAY, T0, AutomationMassMailingCase

TRACKING_PIXEL = re.compile(r"<img[^>]*>")
SHORT_LINK_AU = re.compile(r"/r/\w+/au/\d+/\w+$")


@tagged("post_install", "-at_install")
class TestUnsubscribe(AutomationMassMailingCase):
    def setUp(self):
        super().setUp()
        # A8 "Two notes": U1 at once, U2 one day later, both with MT1.
        self.a8 = self._create_configuration(
            "Two notes", domain="[('type', '=', 'lead')]"
        )
        self.u1 = self._create_step(self.a8, "First note", "mail")
        self.u2 = self._create_step(
            self.a8,
            "Second note",
            "mail",
            parent=self.u1,
            trigger_interval=1,
            trigger_interval_type="days",
        )

    def _blocklisted(self, email):
        return bool(
            self.env["mail.blacklist"].search(
                [("email", "=", email), ("active", "=", True)]
            )
        )

    def _post_oneclick(self, url):
        """POST the RFC 8058 body to a one-click URL, as a mail client does.

        Community's one-click route hands the posted ``List-Unsubscribe``
        field on to its unsubscribe route, which ignores it and logs a
        warning: the test expects that warning instead of letting it reach
        the server log."""
        with self.assertLogs("odoo.http", "WARNING") as logs:
            response = self._http_request(
                self.url_open,
                self.url_path(url),
                data="List-Unsubscribe=One-Click",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                allow_redirects=False,
            )
        self.assertTrue(all("ignoring args" in line for line in logs.output))
        return response

    def _body_links(self, body):
        return [html.unescape(url) for url in self.links(body)]

    def _check_unsubscribe_email(self, sent, mailing, lead):
        """The headers and the single opt-out link of one sent email."""
        email, doc_id = lead.email_from, lead.id
        oneclick_url = mailing._get_unsubscribe_oneclick_url(email, doc_id)
        unsubscribe_url = mailing._get_unsubscribe_url(email, doc_id)
        headers = sent["headers"]
        self.assertEqual(headers["List-Unsubscribe"], f"<{oneclick_url}>")
        self.assertEqual(
            urlsplit(oneclick_url).path, f"/mailing/{mailing.id}/unsubscribe_oneclick"
        )
        self.assertNotIn("mailto:", headers["List-Unsubscribe"])
        self.assertEqual(headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
        self.assertEqual(headers["Precedence"], "list")
        self.assertEqual(headers["X-Auto-Response-Suppress"], "OOF")
        message = sent["EmailMessage"]
        self.assertEqual(message["List-Unsubscribe"], f"<{oneclick_url}>")
        self.assertEqual(message["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")

        links = self._body_links(sent["body"])
        self.assertEqual(links.count(unsubscribe_url), 1, links)
        self.assertEqual(
            urlsplit(unsubscribe_url).path,
            f"/mailing/{mailing.id}/confirm_unsubscribe",
        )
        self.assertNotIn("/au/", unsubscribe_url)
        self.assertNotIn("/r/", unsubscribe_url)
        self.assertNotIn("utm_", unsubscribe_url)
        opt_out_links = [url for url in links if "unsubscribe" in url]
        self.assertEqual(opt_out_links, [unsubscribe_url], "one opt-out link")
        offer = [url for url in links if "/r/" in url]
        self.assertEqual(len(offer), 1)
        self.assertRegex(offer[0], SHORT_LINK_AU)
        self.assertEqual(len(TRACKING_PIXEL.findall(sent["body"])), 1)
        return oneclick_url, unsubscribe_url

    def _no_unsubscribe_tracker(self):
        trackers = self.env["link.tracker"].search([])
        self.assertFalse(
            [url for url in trackers.mapped("url") if "unsubscribe" in url],
            "no link.tracker targets an unsubscribe URL",
        )

    def test_at25_unsubscribe(self):
        """AT-25 (R44): one-click header and body opt-out link on every
        automation email; both blocklist the recipient's address, after which
        the next email step sends nothing to it."""
        mailing_u1 = self.u1.mailing_id
        with self.mock_mail_gateway(), self.at(T0):
            self.a8.start_automation()
            self.a8.run_automation()
            self.run_steps()
        urls = {}
        for lead in self.leads:
            urls[lead] = self._check_unsubscribe_email(
                self.sent_email(lead.email_from), mailing_u1, lead
            )
        self._no_unsubscribe_tracker()

        # Body link (L1): a confirmation page, then the form's POST.
        _oneclick, unsubscribe_url = urls[self.lead_1]
        response = self._http_request(self.url_open, self.url_path(unsubscribe_url))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self._blocklisted("ana@example.com"))
        page = lxml_html.fromstring(response.text)
        forms = page.xpath("//form[.//input[@name='hash_token']]")
        self.assertEqual(len(forms), 1, "a confirmation form")
        form = forms[0]
        fields = {
            field.get("name"): field.get("value") or ""
            for field in form.xpath(".//input[@name]")
        }
        self.assertIn("csrf_token", fields)
        response = self._http_request(
            self.url_open, self.url_path(form.get("action")), data=fields
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self._blocklisted("ana@example.com"))
        trace_l1 = self.traces(self.u1, self.lead_1)
        self.assertFalse(trace_l1.links_click_datetime)
        self.assertEqual(trace_l1.trace_status, "sent")

        # One-click (L2): a POST with no session cookie.
        oneclick_url, _unsubscribe = urls[self.lead_2]
        self.opener.cookies.pop("session_id", None)
        self.assertNotIn("session_id", self.opener.cookies)
        response = self._post_oneclick(oneclick_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self._blocklisted("ben@example.com"))

        # Wrong token (L3): refused, nothing blocklisted.
        oneclick_url, _unsubscribe = urls[self.lead_3]
        token = re.search(r"hash_token=(\w)", oneclick_url)
        wrong = "0" if token[1] != "0" else "1"
        bad_url = oneclick_url[: token.start(1)] + wrong + oneclick_url[token.end(1) :]
        self.assertNotEqual(bad_url, oneclick_url)
        response = self._post_oneclick(bad_url)
        self.assertEqual(response.status_code, 401)
        self.assertFalse(self._blocklisted("cleo@example.com"))

        # U2, one day later: L1 and L2 are blocklisted, L3 gets its email.
        with self.mock_mail_gateway(), self.at(T0 + DAY):
            self.run_steps()
            for lead in self.lead_1 | self.lead_2:
                trace = self.traces(self.u2, lead)
                self.assertEqual(
                    (trace.trace_status, trace.failure_type), ("cancel", "mail_bl")
                )
                self.assertFalse(
                    [m for m in self._mails if lead.email_from in str(m["email_to"])]
                )
            self._check_unsubscribe_email(
                self.sent_email("cleo@example.com"), self.u2.mailing_id, self.lead_3
            )
        self.assertNotEqual(self.u2.mailing_id, mailing_u1)

    def test_at25_placeholder(self):
        """AT-25 (R44): Community's unsubscribe placeholder link is replaced by
        the recipient's opt-out link, and no paragraph is appended."""
        template = self.env["mail.template"].create(
            {
                "name": "MT4",
                "model_id": self.model_lead.id,
                "subject": "Leave",
                "body_html": '<p>Hi</p><p><a href="/unsubscribe_from_list">'
                "Leave this list</a></p>",
            }
        )
        a9 = self._create_configuration(
            "Placeholder", domain=f"[('id', '=', {self.lead_3.id})]"
        )
        step = self._create_step(a9, "Leave", "mail", mail_template_id=template.id)
        with self.mock_mail_gateway(), self.at(T0):
            a9.start_automation()
            a9.run_automation()
            self.run_steps()
        body = self.sent_email("cleo@example.com")["body"]
        expected = step.mailing_id._get_unsubscribe_url(
            "cleo@example.com", self.lead_3.id
        )
        node = lxml_html.fromstring(body).xpath(
            "//a[contains(text(), 'Leave this list')]"
        )
        self.assertEqual(len(node), 1)
        self.assertEqual(node[0].get("href"), expected)
        self.assertNotIn("/unsubscribe_from_list", body)
        links = self._body_links(body)
        self.assertEqual([url for url in links if "unsubscribe" in url], [expected])
        self.assertNotIn("Opt out here", body)
        self._no_unsubscribe_tracker()

    def test_at25_mailing_contact(self):
        """AT-25 (R44): on an automation over mailing contacts, the one-click
        request blocklists the address (a step mailing has no list)."""
        contact = self.env["mailing.contact"].create(
            {"name": "Jo Diaz", "email": "jo@example.com"}
        )
        model_contact = self.env["ir.model"]._get("mailing.contact")
        template = self.env["mail.template"].create(
            {
                "name": "MT1 for contacts",
                "model_id": model_contact.id,
                "subject": "Welcome",
                "body_html": self.mail_template.body_html,
            }
        )
        a10 = self._create_configuration(
            "Contacts of lists",
            domain=f"[('id', '=', {contact.id})]",
            model=model_contact,
        )
        step = self._create_step(a10, "Welcome", "mail", mail_template_id=template.id)
        self.assertFalse(step.mailing_id.mailing_on_mailing_list)
        with self.mock_mail_gateway(), self.at(T0):
            a10.start_automation()
            a10.run_automation()
            self.run_steps()
        sent = self.sent_email("jo@example.com")
        oneclick_url = step.mailing_id._get_unsubscribe_oneclick_url(
            "jo@example.com", contact.id
        )
        self.assertEqual(sent["headers"]["List-Unsubscribe"], f"<{oneclick_url}>")
        response = self._post_oneclick(oneclick_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(self._blocklisted("jo@example.com"))
