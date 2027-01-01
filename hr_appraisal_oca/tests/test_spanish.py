# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #315: every user-visible string has a Spanish translation."""

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import AppraisalPeopleMixin


@tagged("post_install", "-at_install")
class TestSpanish(AppraisalPeopleMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["hr_appraisal_oca"], ["es_DO"], overwrite=True
        )
        cls._setup_people()

    def test_es_po_complete(self):
        """Every term of the module's own template has a Spanish translation,
        none fuzzy, and es.po has no term the template lacks."""
        po = PoFileReader(file_path("hr_appraisal_oca/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("hr_appraisal_oca/i18n/hr_appraisal_oca.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def test_es_screens(self):
        """The labels, states and the form read in Spanish."""
        Appraisal = self.env["hr.appraisal"].with_context(lang="es_DO")
        fields = Appraisal.fields_get(
            ["manager_feedback", "note", "state", "visibility"],
            ["string", "selection"],
        )
        self.assertEqual(
            fields["manager_feedback"]["string"], "Comentarios del gerente"
        )
        self.assertEqual(fields["note"]["string"], "Notas exclusivas del gerente")
        self.assertIn(("2_pending", "Confirmado"), fields["state"]["selection"])
        self.assertIn(
            ("manager", "Visible para gerentes"),
            fields["visibility"]["selection"],
        )
        arch = Appraisal.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn("Marcar como Hecho", arch)
        self.assertIn("No visible para el empleado", arch)

    def test_es_errors_and_mail(self):
        """The refusal the employee meets and the emails are in Spanish."""
        as_employee = self.appraisal.with_user(self.employee_user).with_context(
            lang="es_DO"
        )
        with self.assertRaisesRegex(AccessError, "gerentes"):
            as_employee.action_publish_manager_feedback()
        template = self.env.ref(
            "hr_appraisal_oca.mail_template_appraisal_confirmation"
        ).with_context(lang="es_DO")
        subject = template._render_field("subject", self.appraisal.ids)[
            self.appraisal.id
        ]
        self.assertIn("Valoración confirmada", subject)

    def test_es_self_assessment(self):
        """#327: who can read a draft, on the employee's screen, and the
        refusals a manager meets, read in Spanish."""
        Appraisal = self.env["hr.appraisal"].with_context(lang="es_DO")
        arch = Appraisal.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn(
            "Solo usted y los oficiales de Recursos Humanos de valoraciones "
            "pueden leer este borrador",
            arch,
        )
        self.appraisal.with_user(self.manager_user).action_confirm()
        as_manager = self.appraisal.with_user(self.manager_user).with_context(
            lang="es_DO"
        )
        with self.assertRaisesRegex(AccessError, "pueden publicar esta autoevalu"):
            as_manager.action_publish_employee_feedback()
        with self.assertRaisesRegex(AccessError, "pueden cambiar esta autoevalu"):
            as_manager.write({"employee_feedback": "<p>Reescrito</p>"})
        self.appraisal.with_user(self.employee_user).action_publish_employee_feedback()
        with self.assertRaisesRegex(AccessError, "retirar una autoevaluación"):
            as_manager.action_publish_employee_feedback()
