# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Fixtures of specs/website_storefront.md, acceptance tests 44-55.

All data is fictional. The quote page is generated here with the markup the
website editor produces for a "Create an Opportunity" form with the options of
R70 and R74 (static/src/website_builder/lead_capture_form_option.esm.js).
"""

from lxml import html
from markupsafe import Markup, escape

from odoo.tests import HttpCase

CONSENT_LABEL_EN = "Send me news and offers by email. I can unsubscribe at any time."
CONSENT_LABEL_ES = (
    "Quiero recibir noticias y ofertas por correo. Puedo darme de baja cuando quiera."
)
QUOTE_URL = "/cotizacion"
FORM_URL = "/website/form/crm.lead"


def quote_form_arch(
    key,
    tags=None,
    source=None,
    campaign=None,
    consent_list=None,
    consent_label=CONSENT_LABEL_EN,
):
    def hidden(name, value):
        return Markup(
            '<div class="mb-3 col-12 s_website_form_field s_website_form_dnone">'
            '<label class="s_website_form_label" style="width: 200px">'
            '<span class="s_website_form_label_content"/></label>'
            '<input type="hidden" class="form-control s_website_form_input" '
            'name="%s" value="%s"/></div>'
        ) % (name, value)

    def field(name, label, input_type="text", required=True):
        return Markup(
            '<div class="mb-3 col-12 s_website_form_field%s" data-type="char" '
            'data-name="Field"><label class="s_website_form_label" '
            'style="width: 200px" for="quote_%s">'
            '<span class="s_website_form_label_content">%s</span></label>'
            '<input id="quote_%s" type="%s" class="form-control s_website_form_input" '
            'name="%s"%s/></div>'
        ) % (
            Markup(" s_website_form_required") if required else "",
            name,
            label,
            name,
            input_type,
            name,
            Markup(' required=""') if required else "",
        )

    rows = [
        field("contact_name", "Your Name"),
        field("email_from", "Your Email", "email"),
        field("phone", "Phone Number", "tel", required=False),
        field("name", "Subject"),
    ]
    if tags:
        rows.append(hidden("tag_ids", ",".join(str(t.id) for t in tags)))
    if source:
        rows.append(hidden("source_id", source.id))
    if campaign:
        rows.append(hidden("campaign_id", campaign.id))
    if consent_list:
        rows.append(
            Markup(
                '<div class="mb-3 col-12 s_lead_capture_consent" '
                'data-name="Marketing consent"><div class="form-check">'
                '<input type="checkbox" class="form-check-input" '
                'id="quote_consent" name="lead_capture_consent" value="1"/>'
                '<label class="form-check-label s_lead_capture_consent_label" '
                'for="quote_consent">%s</label></div>'
                '<input type="hidden" name="lead_capture_consent_list" value="%s"/>'
                "</div>"
            )
            % (consent_label, consent_list.id)
        )
    rows.append(
        Markup(
            '<div class="mb-0 py-2 col-12 s_website_form_submit" '
            'data-name="Submit Button"><div style="width: 200px;" '
            'class="s_website_form_label"/><a href="#" role="button" '
            'class="btn btn-primary s_website_form_send">Request a quote</a>'
            '<span id="s_website_form_result"/></div>'
        )
    )
    return Markup(
        '<t t-name="%s"><t t-call="website.layout"><div id="wrap" class="oe_structure">'
        '<section class="s_website_form" data-snippet="s_website_form">'
        '<div class="container"><form id="quote_form" action="/website/form/" '
        'method="post" enctype="multipart/form-data" class="o_mark_required" '
        'data-mark="*" data-model_name="crm.lead" data-success-mode="nothing">'
        '<div class="s_website_form_rows row s_col_no_bgcolor">%s</div></form>'
        "</div></section></div></t></t>"
    ) % (escape(key), Markup("").join(rows))


class LeadCaptureCase(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref("website.default_website")
        cls.website.write({"name": "Tienda Ejemplo", "cookies_bar": False})
        cls.lang_es = cls.env["res.lang"]._activate_lang("es_DO")
        cls.website.language_ids = [(4, cls.lang_es.id)]
        cls.Lead = cls.env["crm.lead"]
        cls.tag_quote = cls.env["crm.tag"].create({"name": "Web: quote"})
        cls.tag_other = cls.env["crm.tag"].create({"name": "Web: other"})
        Source = cls.env["utm.source"]
        cls.source_form = Source.create({"name": "Formulario web"})
        cls.source_facebook = Source.search([("name", "=ilike", "Facebook")], limit=1)
        if not cls.source_facebook:
            cls.source_facebook = Source.create({"name": "Facebook"})
        cls.source_google = Source.search([("name", "=ilike", "Google")], limit=1)
        if not cls.source_google:
            cls.source_google = Source.create({"name": "Google"})
        cls.medium_paid = cls.env["utm.medium"].create({"name": "Paid"})
        cls.campaign_form = cls.env["utm.campaign"].create({"title": "Cotizaciones"})
        cls.list_web = cls.env["mailing.list"].create(
            {"name": "Clientes web", "is_public": True}
        )
        cls.list_other = cls.env["mailing.list"].create({"name": "Lista interna"})
        cls.salesman = cls.env["res.users"].create(
            {
                "name": "Sandra Ventas",
                "login": "lead_capture_salesman",
                "email": "sandra.ventas@ejemplo.test",
                "group_ids": [
                    (6, 0, [cls.env.ref("sales_team.group_sale_salesman").id])
                ],
            }
        )

    def make_quote_page(self, **options):
        """The "Request a quote" page of test 44: an opportunity form with the
        given lead options."""
        key = "website_crm_lead_capture.test_cotizacion"
        page = self.env["website.page"].create(
            {
                "name": "Cotizacion",
                "type": "qweb",
                "key": key,
                "arch": quote_form_arch(key, **options),
                "url": QUOTE_URL,
                "website_id": self.website.id,
                "is_published": True,
            }
        )
        return page

    def get_form(self, url=QUOTE_URL):
        """The rendered form of a page, as a visitor's browser gets it."""
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200)
        doc = html.fromstring(response.content)
        forms = doc.xpath("//form[contains(@action, '/website/form/')]")
        self.assertTrue(forms, f"no website form on {url}")
        return forms[0]

    def form_values(self, form):
        """What the form sends by itself: its hidden inputs and signature."""
        return {
            el.get("name"): el.get("value") or ""
            for el in form.xpath(".//input[@type='hidden']")
            if el.get("name")
        }

    def submit(self, data, model="crm.lead", referer=None):
        headers = {"Referer": referer} if referer else {}
        return self.url_open(f"/website/form/{model}", data=data, headers=headers)

    def visitor_data(self, form, **extra):
        data = self.form_values(form)
        data.update(
            {
                "contact_name": "Marta Prueba",
                "email_from": "marta@cliente.test",
                "name": "Solicitud de cotizacion",
                "lead_capture_form_page": QUOTE_URL,
            }
        )
        data.update(extra)
        return data

    def lead_from(self, response):
        self.assertEqual(response.status_code, 200, response.text[:500])
        lead_id = response.json().get("id")
        self.assertTrue(lead_id, response.text[:500])
        lead = self.Lead.browse(lead_id)
        self.assertTrue(lead.exists())
        return lead
