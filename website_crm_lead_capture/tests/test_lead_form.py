# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 44-53 of specs/website_storefront.md (website_crm_lead_capture).

Visitors post the form the way the browser does: the page is rendered, its
hidden inputs and signature are read from the HTML, and the submission goes to
Community's /website/form/crm.lead route as a public visitor.
"""

import json
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from lxml import html
from markupsafe import Markup

from odoo import fields
from odoo.tests import RecordCapturer, tagged
from odoo.tools import html2plaintext, mute_logger

from .common import (
    CONSENT_LABEL_EN,
    CONSENT_LABEL_ES,
    QUOTE_URL,
    LeadCaptureCase,
)


@tagged("post_install", "-at_install")
class TestLeadTagsAndSource(LeadCaptureCase):
    def assert_signature_error(self, response):
        """Community's answer to a bad signature: its form controller turns
        the AccessDenied into a JSON error, which the form script shows."""
        self.assertEqual(response.status_code, 200)
        answer = response.json()
        self.assertFalse(answer.get("id"))
        self.assertEqual(answer.get("error"), "invalid website_form_signature")

    def test_44_form_tags_source_and_page(self):
        """R70, R71, R73 (test 44): a public visitor without cookies sends the
        quote form. The lead has the form's tag and source, Community's medium
        "Website", and the form page."""
        self.make_quote_page(tags=self.tag_quote, source=self.source_form)
        form = self.get_form()
        lead = self.lead_from(self.submit(self.visitor_data(form)))
        self.assertEqual(lead.tag_ids, self.tag_quote)
        self.assertEqual(lead.source_id, self.source_form)
        self.assertEqual(lead.medium_id.name, "Website")
        self.assertEqual(lead.website_form_page, QUOTE_URL)
        self.assertEqual(lead.contact_name, "Marta Prueba")
        self.assertEqual(lead.email_from, "marta@cliente.test")

    def test_44_form_page_from_referer(self):
        """R73: without the hidden field, the form page is the Referer's path,
        without its query string."""
        self.make_quote_page(tags=self.tag_quote)
        data = self.visitor_data(self.get_form())
        del data["lead_capture_form_page"]
        base = self.base_url()
        lead = self.lead_from(
            self.submit(data, referer=f"{base}/es/cotizacion?utm_source=Facebook#top")
        )
        self.assertEqual(lead.website_form_page, "/es/cotizacion")

    def test_44_private_fields_not_in_description(self):
        """R72, R73: the script's hidden values are not added to the lead's
        notes as "Other Information"."""
        self.make_quote_page(tags=self.tag_quote)
        data = self.visitor_data(
            self.get_form(), description="Necesito 10 sillas", website_url_extra=""
        )
        lead = self.lead_from(self.submit(data))
        notes = html2plaintext(lead.description or "")
        self.assertIn("Necesito 10 sillas", notes)
        self.assertNotIn("lead_capture", notes)
        self.assertNotIn("website_url_extra", notes)

    def test_45_altered_tag_refused(self):
        """R70 (test 45): the same submission with tag_ids changed to another
        tag and the original signature is refused by Community's signature
        check, and no lead is created."""
        self.make_quote_page(tags=self.tag_quote, source=self.source_form)
        data = self.visitor_data(self.get_form())
        self.assertTrue(data.get("website_form_signature"))
        data["tag_ids"] = str(self.tag_other.id)
        with RecordCapturer(self.Lead, []) as capture, mute_logger("odoo.http"):
            response = self.submit(data)
        self.assertFalse(capture.records)
        self.assert_signature_error(response)

    def test_45_signed_fields(self):
        """R70: the signed fields of crm.lead forms."""
        signed = self.env["website"]._get_website_form_signature_fields("crm.lead")
        for name in ("tag_ids", "source_id", "campaign_id"):
            self.assertIn(name, signed)

    def test_45_added_values_refused(self):
        """R70: values added to a form that has none (a source, or a consent
        list) are refused too."""
        self.make_quote_page(tags=self.tag_quote)
        for extra in (
            {"source_id": str(self.source_google.id)},
            {"lead_capture_consent_list": str(self.list_other.id)},
        ):
            with self.subTest(extra=extra):
                data = self.visitor_data(self.get_form(), **extra)
                with RecordCapturer(self.Lead, []) as capture, mute_logger("odoo.http"):
                    response = self.submit(data)
                self.assertFalse(capture.records)
                self.assert_signature_error(response)


@tagged("post_install", "-at_install")
class TestLeadUtm(LeadCaptureCase):
    def landing_utm(self, source="Facebook", medium="Paid", campaign="Navidad2026"):
        return {
            "lead_capture_utm_source": source,
            "lead_capture_utm_medium": medium,
            "lead_capture_utm_campaign": campaign,
        }

    def refuse_optional_cookies(self):
        self.website.cookies_bar = True
        self.opener.cookies.set(
            "website_cookies_bar", json.dumps({"required": True, "optional": False})
        )

    def utm_counts(self):
        return [
            self.env[model].with_context(active_test=False).search_count([])
            for model in ("utm.source", "utm.medium", "utm.campaign")
        ]

    def test_46_landing_page_utm_without_cookies(self):
        """R72 (test 46): the visitor refused optional cookies and opened
        /cotizacion?utm_source=Facebook&utm_medium=Paid&utm_campaign=Navidad2026.
        Facebook and Paid exist, Navidad2026 does not."""
        self.make_quote_page(tags=self.tag_quote, source=self.source_form)
        self.refuse_optional_cookies()
        before = self.utm_counts()
        data = self.visitor_data(self.get_form(), **self.landing_utm())
        lead = self.lead_from(self.submit(data))
        self.assertEqual(lead.source_id, self.source_facebook)
        self.assertEqual(lead.medium_id, self.medium_paid)
        # The form has no campaign: empty.
        self.assertFalse(lead.campaign_id)
        self.assertTrue(
            html2plaintext(lead.description or "")
            .strip()
            .endswith(
                "Landing page UTM: source=Facebook, medium=Paid, campaign=Navidad2026"
            ),
            lead.description,
        )
        self.assertEqual(self.utm_counts(), before, "no UTM record may be created")

    def test_46_form_campaign_kept(self):
        """R71, R72 (test 46): with a campaign on the form and no match for the
        URL's campaign, the lead gets the form's campaign."""
        self.make_quote_page(
            tags=self.tag_quote, source=self.source_form, campaign=self.campaign_form
        )
        self.refuse_optional_cookies()
        data = self.visitor_data(self.get_form(), **self.landing_utm())
        lead = self.lead_from(self.submit(data))
        self.assertEqual(lead.source_id, self.source_facebook)
        self.assertEqual(lead.campaign_id, self.campaign_form)

    def test_46_match_is_trimmed_and_case_insensitive(self):
        """R72: values match by name, case-insensitive and trimmed; a value
        with wildcard characters matches nothing; values in the note are cut
        to 64 characters."""
        self.make_quote_page(tags=self.tag_quote, source=self.source_form)
        long_campaign = "x" * 80
        data = self.visitor_data(
            self.get_form(),
            **self.landing_utm(
                source="  fACEBOOK ", medium="P%", campaign=long_campaign
            ),
        )
        before = self.utm_counts()
        lead = self.lead_from(self.submit(data))
        self.assertEqual(lead.source_id, self.source_facebook)
        self.assertEqual(lead.medium_id.name, "Website")
        notes = html2plaintext(lead.description or "").strip()
        self.assertTrue(
            notes.endswith(f"medium=P%, campaign={'x' * 64}"),
            notes,
        )
        self.assertEqual(self.utm_counts(), before)

    def test_46_no_note_when_all_match(self):
        """R72: no "Landing page UTM" line when every URL value matched."""
        self.make_quote_page(tags=self.tag_quote)
        data = self.visitor_data(
            self.get_form(),
            **self.landing_utm(campaign=self.campaign_form.name),
        )
        lead = self.lead_from(self.submit(data))
        self.assertEqual(lead.campaign_id, self.campaign_form)
        self.assertNotIn("Landing page UTM", html2plaintext(lead.description or ""))

    def test_47_accepted_cookies_win(self):
        """R72 (test 47): the visitor accepted cookies and has Community's UTM
        cookie for source Google: the lead's source is Google, whatever the
        URL and the form say."""
        self.make_quote_page(tags=self.tag_quote, source=self.source_form)
        self.website.cookies_bar = True
        self.opener.cookies.set(
            "website_cookies_bar", json.dumps({"required": True, "optional": True})
        )
        self.opener.cookies.set("odoo_utm_source", "Google")
        data = self.visitor_data(self.get_form(), **self.landing_utm())
        lead = self.lead_from(self.submit(data))
        self.assertEqual(lead.source_id, self.source_google)
        self.assertEqual(lead.tag_ids, self.tag_quote)

    def test_47_refused_cookies_ignored(self):
        """R72: a UTM cookie sent although optional cookies were refused does
        not set the source; the form's source does."""
        self.make_quote_page(tags=self.tag_quote, source=self.source_form)
        self.refuse_optional_cookies()
        self.opener.cookies.set("odoo_utm_source", "Google")
        self.opener.cookies.set("odoo_utm_medium", "Paid")
        lead = self.lead_from(self.submit(self.visitor_data(self.get_form())))
        self.assertEqual(lead.source_id, self.source_form)
        self.assertEqual(lead.medium_id.name, "Website")


@tagged("post_install", "-at_install")
class TestLeadConsent(LeadCaptureCase):
    def contacts(self, email="marta@cliente.test"):
        return self.env["mailing.contact"].search([("email_normalized", "=", email)])

    def test_48_consent_ticked(self):
        """R74, R75 (test 48): Marta ticks the consent box of a form on list
        "Clientes web"."""
        self.make_quote_page(tags=self.tag_quote, consent_list=self.list_web)
        form = self.get_form()
        box = form.xpath(".//input[@name='lead_capture_consent']")[0]
        self.assertEqual(box.get("type"), "checkbox")
        self.assertIsNone(box.get("checked"), "R74: never pre-ticked")
        self.assertIsNone(box.get("required"), "R74: not required")
        data = self.visitor_data(
            form, lead_capture_consent="1", lead_capture_consent_text=CONSENT_LABEL_EN
        )
        before = fields.Datetime.now() - timedelta(seconds=1)
        lead = self.lead_from(self.submit(data))
        after = fields.Datetime.now() + timedelta(seconds=1)
        contact = self.contacts()
        self.assertEqual(len(contact), 1)
        self.assertEqual(contact.name, "Marta Prueba")
        subscription = contact.subscription_ids.filtered(
            lambda s: s.list_id == self.list_web
        )
        self.assertTrue(subscription)
        self.assertFalse(subscription.opt_out)
        self.assertTrue(lead.marketing_consent)
        self.assertTrue(before <= lead.marketing_consent_date <= after)
        self.assertEqual(lead.marketing_consent_list_id, self.list_web)
        self.assertEqual(lead.marketing_consent_text, CONSENT_LABEL_EN)
        notes = lead.message_ids.filtered(
            lambda m: "Marketing consent" in (m.body or "")
        )
        self.assertEqual(len(notes), 1)
        self.assertIn("Clientes web", notes.body)
        self.assertIn(CONSENT_LABEL_EN, notes.body)
        self.assertIn("marta@cliente.test", notes.body)
        self.assertNotIn("blacklist", notes.body)

    def test_48_existing_contact_oldest_used(self):
        """R75: the oldest mailing contact with the normalised email is used."""
        Contact = self.env["mailing.contact"]
        oldest = Contact.create({"name": "Marta P.", "email": "Marta@Cliente.test"})
        Contact.create({"name": "Marta 2", "email": "marta@cliente.test"})
        self.make_quote_page(tags=self.tag_quote, consent_list=self.list_web)
        data = self.visitor_data(self.get_form(), lead_capture_consent="1")
        self.lead_from(self.submit(data))
        self.assertIn(self.list_web, oldest.list_ids)
        self.assertEqual(len(self.contacts()), 2)

    def test_49_resubscribe_and_blacklist(self):
        """R75 (test 49): Marta had opted out of "Clientes web" and ticks the
        box again: the subscription is active again. With her email on the
        blacklist, the subscription is active, the blacklist entry remains and
        the note says so."""
        contact = self.env["mailing.contact"].create(
            {"name": "Marta Prueba", "email": "marta@cliente.test"}
        )
        subscription = self.env["mailing.subscription"].create(
            {"contact_id": contact.id, "list_id": self.list_web.id, "opt_out": True}
        )
        self.make_quote_page(tags=self.tag_quote, consent_list=self.list_web)
        data = self.visitor_data(self.get_form(), lead_capture_consent="1")
        lead = self.lead_from(self.submit(data))
        self.assertFalse(subscription.opt_out)
        self.assertTrue(lead.marketing_consent)

        subscription.opt_out = True
        blacklist = self.env["mail.blacklist"].create({"email": "marta@cliente.test"})
        lead = self.lead_from(self.submit(data))
        self.assertFalse(subscription.opt_out)
        self.assertTrue(blacklist.exists() and blacklist.active)
        self.assertTrue(lead.marketing_consent)
        notes = lead.message_ids.filtered(
            lambda m: "Marketing consent" in (m.body or "")
        )
        self.assertIn("blacklist", notes.body)

    def test_50_label_in_visitor_language(self):
        """R75 (test 50): in es_DO the stored consent text is the Spanish
        label; a forged label is not stored, the saved label in the website's
        default language is stored instead."""
        page = self.make_quote_page(tags=self.tag_quote, consent_list=self.list_web)
        page.view_id.update_field_translations(
            "arch_db", {"es_DO": {CONSENT_LABEL_EN: CONSENT_LABEL_ES}}
        )
        url_code = self.lang_es.url_code
        form = self.get_form(f"/{url_code}{QUOTE_URL}")
        label = form.xpath(".//*[contains(@class, 's_lead_capture_consent_label')]")[0]
        self.assertEqual(label.text_content().strip(), CONSENT_LABEL_ES)
        data = self.visitor_data(
            form,
            lead_capture_consent="1",
            lead_capture_consent_text=CONSENT_LABEL_ES,
            lead_capture_form_page=f"/{url_code}{QUOTE_URL}",
        )
        lead = self.lead_from(self.submit(data))
        self.assertEqual(lead.marketing_consent_text, CONSENT_LABEL_ES)

        data["lead_capture_consent_text"] = "I agree to anything"
        lead = self.lead_from(self.submit(data))
        self.assertTrue(lead.marketing_consent)
        self.assertEqual(self.website.default_lang_id.code, "en_US")
        self.assertEqual(lead.marketing_consent_text, CONSENT_LABEL_EN)

    def test_50_edited_label(self):
        """R74, R75: the label is the one saved in the form, not the default."""
        label = "Quiero ofertas de Tienda Ejemplo por correo."
        self.make_quote_page(
            tags=self.tag_quote, consent_list=self.list_web, consent_label=label
        )
        data = self.visitor_data(
            self.get_form(),
            lead_capture_consent="1",
            lead_capture_consent_text=CONSENT_LABEL_EN,
        )
        lead = self.lead_from(self.submit(data))
        self.assertEqual(lead.marketing_consent_text, label)

    def test_51_consent_not_ticked(self):
        """R76 (test 51): Marta leaves the box unticked: no new mailing contact
        or subscription, and "Marketing consent" is no."""
        self.make_quote_page(tags=self.tag_quote, consent_list=self.list_web)
        subscriptions = self.env["mailing.subscription"].search_count([])
        data = self.visitor_data(self.get_form())
        lead = self.lead_from(self.submit(data))
        self.assertFalse(self.contacts())
        self.assertEqual(
            self.env["mailing.subscription"].search_count([]), subscriptions
        )
        self.assertFalse(lead.marketing_consent)
        self.assertFalse(lead.marketing_consent_list_id)

    def test_51_invalid_email(self):
        """R75: with an invalid email, the ticked box subscribes nobody."""
        self.make_quote_page(tags=self.tag_quote, consent_list=self.list_web)
        data = self.visitor_data(
            self.get_form(), lead_capture_consent="1", email_from="not an email"
        )
        lead = self.lead_from(self.submit(data))
        self.assertFalse(lead.marketing_consent)
        self.assertFalse(
            self.env["mailing.contact"].search([("list_ids", "in", self.list_web.ids)])
        )


@tagged("post_install", "-at_install")
class TestHoneypot(LeadCaptureCase):
    @contextmanager
    def count_emails(self):
        """mail.mail records created, even if sent and deleted at once."""
        MailMail = type(self.env["mail.mail"])
        original = MailMail.create
        created = []

        def create(records, vals_list):
            created.append(vals_list)
            return original(records, vals_list)

        with patch.object(MailMail, "create", create):
            yield created

    def assert_honeypot(self, form):
        inputs = form.xpath(".//input[@name='website_url_extra']")
        self.assertEqual(len(inputs), 1)
        honeypot = inputs[0]
        self.assertEqual(honeypot.get("tabindex"), "-1")
        self.assertEqual(honeypot.get("autocomplete"), "off")
        self.assertEqual(honeypot.get("type"), "text")
        self.assertEqual(honeypot.getparent().get("aria-hidden"), "true")
        self.assertIn("left:-10000px", honeypot.getparent().get("style"))

    def test_52_honeypot_on_lead_form(self):
        """R78, R79 (test 52): the form's HTML has the honeypot input. Posting
        with website_url_extra=x creates no lead and no email, answers like a
        success, and logs one INFO line without the field values."""
        self.make_quote_page(tags=self.tag_quote, consent_list=self.list_web)
        form = self.get_form()
        self.assert_honeypot(form)
        data = self.visitor_data(form, website_url_extra="x", lead_capture_consent="1")
        logger = "odoo.addons.website_crm_lead_capture.models.ir_http"
        with (
            RecordCapturer(self.Lead, []) as leads,
            self.count_emails() as mails,
            self.assertLogs(logger, "INFO") as logs,
        ):
            response = self.submit(data)
        self.assertEqual(response.status_code, 200)
        answer = response.json()
        self.assertTrue(answer.get("id"))
        self.assertFalse(self.Lead.browse(answer["id"]).exists())
        self.assertFalse(leads.records)
        self.assertFalse(mails)
        self.assertFalse(
            self.env["mailing.contact"].search([("email", "ilike", "marta")])
        )
        self.assertEqual(len(logs.records), 1)
        self.assertEqual(logs.records[0].levelname, "INFO")
        message = logs.output[0]
        self.assertIn("crm.lead", message)
        self.assertIn(QUOTE_URL, message)
        self.assertNotIn("marta", message.lower())

    def test_52_honeypot_in_html_field(self):
        """R78: a builder form kept in an HTML field (as in a product page
        description) gets the honeypot when rendered; other forms do not."""
        value = Markup(
            '<p>Pide tu cotizacion</p><form action="/website/form/" '
            'data-model_name="crm.lead"><input name="name"/></form>'
            '<form action="/shop/cart/update"><input name="qty"/></form>'
        )
        rendered = self.env["ir.qweb.field.html"].value_to_html(value, {})
        doc = html.fromstring(f"<div>{rendered}</div>")
        builder_form, other_form = doc.xpath("//form")
        self.assert_honeypot(builder_form)
        self.assertFalse(other_form.xpath(".//input[@name='website_url_extra']"))

    def test_52_honeypot_on_contact_form(self):
        """R78, R79 (test 52), Q7: the same applies to Community's contact form,
        which sends an email (mail.mail)."""
        form = self.get_form("/contactus")
        self.assertEqual(form.get("data-model_name"), "mail.mail")
        self.assert_honeypot(form)
        data = self.form_values(form)
        data.update(
            {
                "name": "Bot",
                "email_from": "bot@spam.test",
                "subject": "Offer",
                "description": "Buy now",
                "website_url_extra": "x",
            }
        )
        logger = "odoo.addons.website_crm_lead_capture.models.ir_http"
        with (
            self.count_emails() as mails,
            self.assertLogs(logger, "INFO") as logs,
        ):
            response = self.submit(data, model="mail.mail", referer="/contactus")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json().get("id"))
        self.assertFalse(mails)
        self.assertEqual(len(logs.records), 1)
        self.assertIn("mail.mail", logs.output[0])

        # Without the honeypot, the contact form still sends its email.
        data["website_url_extra"] = ""
        with self.count_emails() as mails:
            response = self.submit(data, model="mail.mail", referer="/contactus")
        self.assertTrue(response.json().get("id"), response.text[:300])
        self.assertEqual(len(mails), 1)


@tagged("post_install", "-at_install")
class TestCaptcha(LeadCaptureCase):
    """R80 (test 53). The captcha service is faked: Google's siteverify answer
    is replaced, so no network call is made."""

    def setUp(self):
        super().setUp()
        params = self.env["ir.config_parameter"].sudo()
        params.set_param("recaptcha_public_key", "test-public-key")
        params.set_param("recaptcha_private_key", "test-private-key")
        params.set_param("enable_recaptcha", "True")
        self.verify_calls = []
        test = self

        class FakeAnswer:
            def json(self):
                return {"success": False, "error-codes": ["invalid-input-response"]}

        def fake_post(url, data=None, timeout=None, **kwargs):
            test.verify_calls.append(url)
            return FakeAnswer()

        patcher = patch(
            "odoo.addons.google_recaptcha.models.ir_http.requests.post", fake_post
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_53_captcha_still_refuses(self):
        """R80 (test 53): with the captcha on and a bad token, a submission
        with an empty honeypot is still refused by the captcha."""
        self.make_quote_page(tags=self.tag_quote)
        data = self.visitor_data(
            self.get_form(), website_url_extra="", recaptcha_token_response="bad-token"
        )
        with (
            RecordCapturer(self.Lead, []) as leads,
            mute_logger("odoo.http", "odoo.addons.google_recaptcha.models.ir_http"),
        ):
            response = self.submit(data)
        self.assertFalse(leads.records)
        self.assertTrue(self.verify_calls, "the captcha was checked")
        self.assertNotEqual(response.status_code, 200)

    def test_53_honeypot_before_captcha(self):
        """R80: the honeypot is checked before the captcha: a filled honeypot
        gets the success-shaped answer without asking the captcha service."""
        self.make_quote_page(tags=self.tag_quote)
        data = self.visitor_data(
            self.get_form(), website_url_extra="x", recaptcha_token_response="bad-token"
        )
        with (
            RecordCapturer(self.Lead, []) as leads,
            mute_logger("odoo.addons.website_crm_lead_capture.models.ir_http"),
        ):
            response = self.submit(data)
        self.assertFalse(leads.records)
        self.assertFalse(self.verify_calls)
        self.assertTrue(response.json().get("id"))
