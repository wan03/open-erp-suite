# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance test 54 and R77, R82, R83 of specs/website_storefront.md
(website_crm_lead_capture)."""

from datetime import datetime

from lxml import etree

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader, code_translations

from odoo.addons.mail.tests.common import mail_new_test_user


@tagged("post_install", "-at_install")
class TestLeadMerge(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.list_a = cls.env["mailing.list"].create({"name": "Lista A"})
        cls.list_b = cls.env["mailing.list"].create({"name": "Lista B"})
        cls.tag_quote = cls.env["crm.tag"].create({"name": "Web: quote"})
        cls.source = cls.env["utm.source"].create({"name": "Formulario web"})
        cls.campaign = cls.env["utm.campaign"].create({"title": "Cotizaciones"})
        cls.salesman = mail_new_test_user(
            cls.env,
            login="lead_capture_merge_salesman",
            name="Sandra Ventas",
            email="sandra.ventas@ejemplo.test",
            groups="base.group_user,sales_team.group_sale_salesman",
        )

    def make_lead(self, name, **values):
        return self.env["crm.lead"].create(
            {"name": name, "type": "lead", "email_from": "marta@cliente.test", **values}
        )

    def consent(self, date, mailing_list):
        return {
            "marketing_consent": True,
            "marketing_consent_date": date,
            "marketing_consent_list_id": mailing_list.id,
            "marketing_consent_text": f"Consent for {mailing_list.name}",
        }

    def test_54_merge_keeps_earliest_consent(self):
        """R82 (test 54): merging a lead with consent of 2026-11-01 on list A
        and one with consent of 2026-11-15 on list B gives consent yes, date
        2026-11-01 and list A, whichever lead is kept."""
        early = self.make_lead(
            "Early", **self.consent(datetime(2026, 11, 1, 9), self.list_a)
        )
        late = self.make_lead(
            "Late",
            probability=90,
            **self.consent(datetime(2026, 11, 15, 9), self.list_b),
        )
        merged = (early | late).merge_opportunity(auto_unlink=False)
        self.assertEqual(merged, late, "the more confident lead is kept")
        self.assertTrue(merged.marketing_consent)
        self.assertEqual(merged.marketing_consent_date, datetime(2026, 11, 1, 9))
        self.assertEqual(merged.marketing_consent_list_id, self.list_a)
        self.assertEqual(merged.marketing_consent_text, "Consent for Lista A")

    def test_54_merge_any_consent(self):
        """R82: consent stays yes if any merged lead had it."""
        with_consent = self.make_lead(
            "With", **self.consent(datetime(2026, 11, 10), self.list_b)
        )
        without = self.make_lead("Without", probability=95)
        merged = (with_consent | without).merge_opportunity(auto_unlink=False)
        self.assertEqual(merged, without)
        self.assertTrue(merged.marketing_consent)
        self.assertEqual(merged.marketing_consent_list_id, self.list_b)
        self.assertEqual(merged.marketing_consent_date, datetime(2026, 11, 10))

    def test_82_merge_keeps_form_values(self):
        """R82: tags, source, campaign and form page survive a merge."""
        web = self.make_lead(
            "Web",
            tag_ids=[(6, 0, self.tag_quote.ids)],
            source_id=self.source.id,
            campaign_id=self.campaign.id,
            website_form_page="/cotizacion",
        )
        other = self.make_lead("Other", probability=95)
        merged = (web | other).merge_opportunity(auto_unlink=False)
        self.assertEqual(merged, other)
        self.assertEqual(merged.tag_ids, self.tag_quote)
        self.assertEqual(merged.source_id, self.source)
        self.assertEqual(merged.campaign_id, self.campaign)
        self.assertEqual(merged.website_form_page, "/cotizacion")

    def test_82_convert_keeps_values(self):
        """R82: converting a lead to an opportunity keeps its form values."""
        lead = self.make_lead(
            "Web",
            tag_ids=[(6, 0, self.tag_quote.ids)],
            source_id=self.source.id,
            website_form_page="/cotizacion",
            **self.consent(datetime(2026, 11, 1), self.list_a),
        )
        wizard = (
            self.env["crm.lead2opportunity.partner"]
            .with_context(
                active_model="crm.lead", active_id=lead.id, active_ids=lead.ids
            )
            .create({"name": "convert", "action": "create"})
        )
        wizard.action_apply()
        self.assertEqual(lead.type, "opportunity")
        self.assertTrue(lead.marketing_consent)
        self.assertEqual(lead.marketing_consent_list_id, self.list_a)
        self.assertEqual(lead.website_form_page, "/cotizacion")
        self.assertEqual(lead.tag_ids, self.tag_quote)
        self.assertEqual(lead.source_id, self.source)

    def test_77_fields_read_only_for_salespeople(self):
        """R77: the consent fields and the form page are in the lead form,
        read-only, and salespeople can read them."""
        lead = self.make_lead(
            "Web",
            user_id=self.salesman.id,
            website_form_page="/cotizacion",
            **self.consent(datetime(2026, 11, 1), self.list_a),
        )
        Lead = self.env["crm.lead"].with_user(self.salesman)
        arch = Lead.get_views([(False, "form")])["views"]["form"]["arch"]
        doc = etree.fromstring(arch)
        names = (
            "marketing_consent",
            "marketing_consent_date",
            "marketing_consent_list_id",
            "marketing_consent_text",
            "website_form_page",
        )
        for name in names:
            nodes = doc.xpath(f"//field[@name='{name}']")
            self.assertTrue(nodes, name)
            self.assertTrue(
                all(node.get("readonly") in ("1", "True") for node in nodes), name
            )
            self.assertTrue(Lead._fields[name].readonly, name)
        values = Lead.browse(lead.id).web_read(
            {
                "marketing_consent": {},
                "marketing_consent_date": {},
                "marketing_consent_list_id": {"fields": {"display_name": {}}},
                "marketing_consent_text": {},
                "website_form_page": {},
            }
        )[0]
        self.assertTrue(values["marketing_consent"])
        self.assertEqual(values["marketing_consent_list_id"]["id"], self.list_a.id)
        self.assertIn("Lista A", values["marketing_consent_list_id"]["display_name"])
        self.assertEqual(values["website_form_page"], "/cotizacion")

    def test_83_designer_can_pick_option_values(self):
        """R83: a website designer can search the values of the form options
        (CRM tags, UTM sources and campaigns, mailing lists)."""
        designer = mail_new_test_user(
            self.env,
            login="lead_capture_designer",
            name="Diego Diseño",
            email="diego@ejemplo.test",
            groups="base.group_user,website.group_website_designer",
        )
        for model in ("crm.tag", "utm.source", "utm.campaign", "mailing.list"):
            with self.subTest(model=model):
                self.assertTrue(
                    self.env[model].with_user(designer).name_search(""), model
                )
        self.assertFalse(
            self.env["crm.tag"].with_user(designer).has_access("write"),
            "designers only read tags",
        )

    def test_83_fields_not_writable_by_forms(self):
        """R83: visitors cannot post the consent fields or the form page."""
        crm_model = self.env["ir.model"].sudo()._get("crm.lead")
        writable = crm_model._get_form_writable_fields()
        for name in ("tag_ids", "source_id", "campaign_id"):
            self.assertIn(name, writable)
        for name in (
            "marketing_consent",
            "marketing_consent_date",
            "marketing_consent_list_id",
            "marketing_consent_text",
            "website_form_page",
            "medium_id",
        ):
            self.assertNotIn(name, writable)


@tagged("post_install", "-at_install")
class TestSpanish(TransactionCase):
    def test_r2_spanish_terms(self):
        """R2: the module ships Spanish for its strings, with the wording the
        spec gives in brackets."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            ["website_crm_lead_capture"], ["es_DO"], overwrite=True
        )
        field = (
            self.env["ir.model.fields"]
            ._get("crm.lead", "website_form_page")
            .with_context(lang="es_DO")
        )
        self.assertEqual(field.field_description, "Página del formulario")
        env_es = self.env["crm.lead"].with_context(lang="es_DO").env
        self.assertEqual(
            env_es._(
                "Send me news and offers by email. I can unsubscribe at any time."
            ),
            "Quiero recibir noticias y ofertas por correo. Puedo darme de baja "
            "cuando quiera.",
        )

    def test_r2_es_po_complete(self):
        """R2: every term of the module's POT has a Spanish translation in
        es.po, none fuzzy (issue #147)."""
        # PoFileReader merges the module's POT into the PO file.
        po = PoFileReader(file_path("website_crm_lead_capture/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])

    def test_issue_158_terms(self):
        """Issue #158: the form option reads "Etiquetas del lead", like the
        "Leads" of the marketing module, and "Display Name" is "Nombre
        mostrado"."""
        web = code_translations.get_web_translations(
            "website_crm_lead_capture", "es_DO"
        )
        strings = {message["id"]: message["string"] for message in web["messages"]}
        self.assertEqual(strings["Lead tags"], "Etiquetas del lead")
        po = PoFileReader(file_path("website_crm_lead_capture/i18n/es.po")).pofile
        self.assertEqual(po.find("Display Name").msgstr, "Nombre mostrado")
