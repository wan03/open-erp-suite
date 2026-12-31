# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import LANG, setup_spanish


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Section 1 and R3: every user-visible string of the module has a
    Spanish translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        setup_spanish(cls.env)

    def test_r3_es_po_complete(self):
        """Every term of the module's own POT is translated in es.po, none
        fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("fieldservice_worksheet/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("fieldservice_worksheet/i18n/fieldservice_worksheet.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})
        self.assertTrue(len(pot) > 50)

    def test_r3_r6_labels_in_spanish(self):
        """R6, R20, R33: kinds, origins and the L1 options in Spanish."""
        env = self.env(context=dict(self.env.context, lang=LANG))

        def selection(model, field):
            return dict(env[model]._fields[field]._description_selection(env))

        self.assertEqual(
            selection("fsm.worksheet.question", "kind"),
            {
                "section": "Sección",
                "yes_no": "Sí / No",
                "number": "Número",
                "text": "Texto",
                "choice": "Opción única",
                "photo": "Fotos",
            },
        )
        self.assertEqual(
            selection("fsm.worksheet.line", "answer_origin"),
            {"office": "Oficina", "phone": "Teléfono"},
        )
        self.assertEqual(
            selection("res.company", "fsm_worksheet_retention"),
            {
                "10": "10 años",
                "custom": "Otro plazo, según la norma que indique su asesor",
            },
        )
        fields = env["fsm.worksheet.template"].fields_get(["name", "order_type_ids"])
        self.assertEqual(fields["name"]["string"], "Nombre")
        self.assertEqual(fields["order_type_ids"]["string"], "Tipos de orden")
        self.assertEqual(
            env["res.company"].fields_get(["fsm_worksheet_retention"])[
                "fsm_worksheet_retention"
            ]["string"],
            "Plazo mínimo de conservación de hojas de trabajo",
        )
        self.assertEqual(
            env.ref("fieldservice_worksheet.fsm_worksheet_template_action").name,
            "Plantillas de hoja de trabajo",
        )
        self.assertEqual(
            env.ref("fieldservice_worksheet.fsm_legal_decision_menu").name,
            "Historial de decisiones legales",
        )

    def test_r2_photo_notice_default(self):
        """Section 2.2: the company's photo notice, by default in Spanish;
        the company may write its own."""
        env = self.env(context=dict(self.env.context, lang=LANG))
        company = env.company
        company.fsm_photo_notice = False
        self.assertEqual(
            company._fsm_photo_notice_text(),
            "Fotografíe solo el equipo y el trabajo realizado. Evite que "
            "aparezcan personas o documentos personales.",
        )
        company.fsm_photo_notice = "Solo el equipo."
        self.assertEqual(company._fsm_photo_notice_text(), "Solo el equipo.")
