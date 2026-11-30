# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance test 55 of specs/website_storefront.md (website_crm_lead_capture)."""

from odoo.tests import tagged

from .common import CONSENT_LABEL_EN, QUOTE_URL, LeadCaptureCase


@tagged("post_install", "-at_install")
class TestLeadCaptureTour(LeadCaptureCase):
    def test_55_quote_tour(self):
        """Test 55 (R70-R75, R78): a public visitor on
        /cotizacion?utm_source=Facebook fills the quote form in a browser,
        ticks consent and sends it. The lead's tag, source, form page and
        consent are then checked on the server."""
        # The visitor refuses optional cookies in the tour, so the source comes
        # from the URL through the form script, not from Community's cookie.
        self.website.cookies_bar = True
        self.make_quote_page(
            tags=self.tag_quote, source=self.source_form, consent_list=self.list_web
        )
        self.start_tour(
            f"{QUOTE_URL}?utm_source=Facebook", "website_crm_lead_capture_quote_tour"
        )
        lead = self.Lead.search([("email_from", "=", "marta@cliente.test")])
        self.assertEqual(len(lead), 1)
        self.assertEqual(lead.tag_ids, self.tag_quote)
        self.assertEqual(lead.source_id, self.source_facebook)
        self.assertEqual(lead.website_form_page, QUOTE_URL)
        self.assertTrue(lead.marketing_consent)
        self.assertEqual(lead.marketing_consent_list_id, self.list_web)
        self.assertEqual(lead.marketing_consent_text, CONSENT_LABEL_EN)
        contact = self.env["mailing.contact"].search(
            [("email_normalized", "=", "marta@cliente.test")]
        )
        self.assertIn(self.list_web, contact.list_ids)

    def test_70_74_editor_options(self):
        """R70, R74, R83: a website designer sets the lead tags, the lead source
        and the consent list of the form in the website editor. They are saved
        as hidden fields, and the consent box is added, not ticked."""
        page = self.make_quote_page()
        self.start_tour(
            self.env["website"].get_client_action_url(QUOTE_URL),
            "website_crm_lead_capture_editor_tour",
            login="admin",
        )
        form = self.get_form()
        values = self.form_values(form)
        self.assertEqual(values.get("tag_ids"), str(self.tag_quote.id))
        self.assertEqual(values.get("source_id"), str(self.source_form.id))
        self.assertEqual(values.get("lead_capture_consent_list"), str(self.list_web.id))
        self.assertTrue(values.get("website_form_signature"))
        box = form.xpath(".//*[contains(@class, 's_lead_capture_consent')]//input")[0]
        self.assertEqual(box.get("type"), "checkbox")
        self.assertIsNone(box.get("checked"))
        self.assertIsNone(box.get("required"))
        label = form.xpath(".//*[contains(@class, 's_lead_capture_consent_label')]")[0]
        self.assertEqual(label.text_content().strip(), CONSENT_LABEL_EN)
        self.assertEqual(len(form.xpath(".//input[@name='website_url_extra']")), 1)
        self.env.invalidate_all()
        self.assertIn("s_lead_capture_consent", page.view_id.arch_db)
        self.assertNotIn("website_url_extra", page.view_id.arch_db)
