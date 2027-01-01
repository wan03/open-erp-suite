# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The module's Spanish translation (issue #148), as loaded for es_DO."""

from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged

from .common import WhatsAppCommon

LANG = "es_DO"


@tagged("post_install", "-at_install")
@freeze_time("2026-12-01 12:00:00")
class TestTranslations(WhatsAppCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["mail_gateway_whatsapp_document"], [LANG], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang=LANG))

    def test_labels(self):
        """R30, R35: consent states, sources, the consent policy and the
        consents menu are in Spanish."""
        Consent = self.env_es["mail.whatsapp.consent"]
        states = dict(Consent._fields["state"]._description_selection(self.env_es))
        self.assertEqual(states["opt_in"], "Aceptado")
        self.assertEqual(states["opt_out"], "Dado de baja")
        sources = dict(Consent._fields["source"]._description_selection(self.env_es))
        self.assertEqual(sources["web_form"], "Formulario web")
        policy = self.env_es["mail.gateway"]._fields["whatsapp_consent_policy"]
        self.assertEqual(
            policy._description_string(self.env_es), "Política de consentimiento"
        )
        menu = self.env_es.ref(
            "mail_gateway_whatsapp_document.mail_whatsapp_consent_menu"
        )
        self.assertEqual(menu.name, "Consentimientos de WhatsApp")

    def test_composer(self):
        """R32, R34 (test 17): a Spanish-speaking agent reads why a template
        cannot be sent in Spanish."""
        composer = (
            self.env["whatsapp.composer"]
            .with_user(self.agent)
            .with_context(
                lang=LANG,
                default_res_model=self.p2._name,
                default_res_id=self.p2.id,
            )
            .create({"gateway_id": self.g1.id, "template_id": self.t1.id})
        )
        composer.onchange_template_id()
        self.assertEqual(composer.consent_summary, "No hay consentimiento registrado")
        self.assertEqual(
            composer.block_reason,
            "Esta persona no ha aceptado recibir mensajes de WhatsApp de Demo Company.",
        )
        self.assertEqual(
            composer.window_summary,
            "Solo se puede enviar una plantilla aprobada: el cliente no ha escrito "
            "en las últimas 24 horas.",
        )
        with self.assertNoCall(), self.assertRaises(UserError) as error:
            composer.action_send_whatsapp()
        self.assertIn("no ha aceptado", str(error.exception))

    def test_issue_158_opted_in_on(self):
        """Issue #158: the consent summary reads "Aceptó el <date>"."""
        consent = self.k1.with_env(self.env_es)
        summary = consent._whatsapp_summary()
        self.assertTrue(summary.startswith("Aceptó el "), summary)
        self.assertTrue(summary.endswith(" (Formulario web)"), summary)
        consent.source = False
        summary = consent._whatsapp_summary()
        self.assertTrue(summary.startswith("Aceptó el "), summary)
        self.assertNotIn("(", summary)

    def test_s1_route_labels(self):
        """S1-R1, S1-R5 (specs/mail_gateway_whatsapp_helpdesk.md, section 11):
        the route field, its value and its help are in Spanish."""
        field = self.env_es["mail.gateway"]._fields["whatsapp_route"]
        self.assertEqual(
            field._description_string(self.env_es), "Mensajes nuevos sin documento"
        )
        self.assertEqual(
            field._description_help(self.env_es),
            "Un número atiende ventas o soporte, nunca ambos. Para ambos use dos "
            "números.",
        )
        values = dict(field._description_selection(self.env_es))
        self.assertEqual(values["none"], "Solo en la conversación")
