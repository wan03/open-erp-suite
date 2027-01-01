# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import WorksheetCase, make_company


@tagged("post_install", "-at_install")
class TestTemplate(WorksheetCase):
    """Section B: worksheet templates and their questions."""

    def _template(self, **values):
        return self.env["fsm.worksheet.template"].create(
            dict(
                {"name": "Plantilla de prueba", "company_id": self.company.id}, **values
            )
        )

    def _question(self, template, **values):
        return self.env["fsm.worksheet.question"].create(
            dict({"template_id": template.id, "label": "Pregunta"}, **values)
        )

    def test_r5_r9_new_template_inactive(self):
        """R5, R9: a new template is created inactive, in the current
        company, with sequence 10."""
        template = self._template()
        self.assertFalse(template.active)
        self.assertEqual(template.company_id, self.env.company)
        self.assertEqual(template.sequence, 10)

    def test_05_r7_question_checks(self):
        """Test 5 (R7): the checks of the question settings."""
        template = self._template()
        with self.assertRaisesText(
            ValidationError, r"^El mínimo no puede ser mayor que el máximo\.$"
        ):
            self._question(
                template,
                kind="number",
                number_min=10,
                number_min_set=True,
                number_max=5,
                number_max_set=True,
            )
        with self.assertRaisesText(
            ValidationError,
            r"^Una pregunta de opción única necesita al menos dos opciones "
            r"distintas\.$",
        ):
            self._question(
                template,
                kind="choice",
                option_ids=[(0, 0, {"label": "Sí"}), (0, 0, {"label": " sí "})],
            )
        with self.assertRaisesText(
            ValidationError,
            r"^Una pregunta de opción única necesita al menos dos opciones "
            r"distintas\.$",
        ):
            self._question(template, kind="choice", option_ids=[(0, 0, {"label": "A"})])
        with self.assertRaisesText(
            ValidationError, r"^Una sección no puede ser obligatoria\.$"
        ):
            self._question(template, kind="section", required=True)
        with self.assertRaisesText(
            ValidationError,
            r"^El mínimo de fotos no puede ser mayor que el máximo\.$",
        ):
            self._question(template, kind="photo", photo_min=4, photo_max=3)

    def test_r7_ranges(self):
        """R7: decimals 0-3, maximum length 1-2000, photos 1-10."""
        template = self._template()
        with self.assertRaises(ValidationError):
            self._question(template, kind="number", number_digits=4)
        with self.assertRaises(ValidationError):
            self._question(template, kind="text", text_max=2001)
        with self.assertRaises(ValidationError):
            self._question(template, kind="text", text_max=0)
        with self.assertRaises(ValidationError):
            self._question(template, kind="photo", photo_min=1, photo_max=11)
        number = self._question(template, kind="number", number_digits=3)
        self.assertEqual(number.number_digits, 3)
        # Only one limit set: no comparison.
        self._question(
            template, kind="number", number_min=10, number_min_set=True, number_max=5
        )

    def test_06_r8_condition_checks(self):
        """Test 6 (R8): a condition must refer to an earlier yes/no or
        single-choice question of the same template."""
        message = (
            r"^La condición debe referirse a una pregunta anterior de tipo "
            r"Sí / No u Opción única\.$"
        )
        q4 = self.wt.question_ids.filtered(lambda q: q.kind == "photo")
        q5 = self.wt.question_ids.filtered(lambda q: q.label == "Observaciones")
        q1 = self.wt.question_ids.filtered(lambda q: q.kind == "yes_no")
        q3 = self.wt.question_ids.filtered(lambda q: q.kind == "choice")
        with self.assertRaisesText(ValidationError, message):
            q4.write({"condition_question_id": q5.id, "condition_option_id": False})
        with self.assertRaisesText(ValidationError, message):
            q1.write(
                {
                    "condition_question_id": q3.id,
                    "condition_option_id": q3.option_ids[:1].id,
                }
            )
        # Moving the source after the question that depends on it.
        with self.assertRaisesText(ValidationError, message):
            q3.sequence = 50
        # A question of another template.
        q6 = self.wt2.question_ids
        with self.assertRaisesText(ValidationError, message):
            q5.write({"condition_question_id": q6.id, "condition_yes_no": "yes"})
        # A yes/no source needs the expected answer.
        with self.assertRaisesText(ValidationError, message):
            q5.write({"condition_question_id": q1.id, "condition_yes_no": False})
        q5.write({"condition_question_id": q1.id, "condition_yes_no": "no"})
        self.assertEqual(q5.condition_question_id, q1)

    def test_r9_activation_gate(self):
        """R9: a template cannot be made active while L1 of its company is
        empty."""
        company2 = make_company(self.env, "Otra Empresa Ejemplo SRL")
        template = self._template(company_id=company2.id)
        with self.assertRaisesText(
            ValidationError,
            r"^Antes de activar plantillas, un responsable debe elegir el plazo "
            r"de conservación en Ajustes > Servicio de campo\.$",
        ):
            template.active = True
        with self.assertRaises(ValidationError):
            self._template(company_id=company2.id, active=True)

    def test_r4_access(self):
        """R4: managers create, edit and archive templates; dispatchers
        read them."""
        Template = self.env["fsm.worksheet.template"]
        self.assertEqual(
            Template.with_user(self.user_marta).search([("id", "=", self.wt.id)]),
            self.wt,
        )
        with self.assertRaises(AccessError):
            Template.with_user(self.user_marta).create(
                {"name": "No", "company_id": self.company.id}
            )
        with self.assertRaises(AccessError):
            self.wt.with_user(self.user_marta).name = "Otro"
        template = Template.with_user(self.user_jefe).create(
            {"name": "Sí", "company_id": self.company.id}
        )
        template.active = True
        template.action_archive()
        self.assertFalse(template.active)

    def test_03_r10_used_template_not_deleted(self):
        """Test 3 (R10): a template copied into a worksheet cannot be
        deleted; an unused one can."""
        with self.assertRaisesText(
            UserError,
            r"^Esta plantilla ya se usó en órdenes; archívela en lugar de "
            r"borrarla\.$",
        ):
            self.wt.with_user(self.user_jefe).unlink()
        unused = self._template()
        unused.with_user(self.user_jefe).unlink()
        self.assertFalse(unused.exists())

    def test_r11_order_template_field(self):
        """R11: OCA's order template gets a worksheet template, limited to
        the same company."""
        order_template = self.env["fsm.template"].create(
            {"name": "Mantenimiento estándar", "worksheet_template_id": self.wt2.id}
        )
        self.assertEqual(order_template.worksheet_template_id, self.wt2)
        domain = order_template._fields["worksheet_template_id"].domain
        self.assertIn("company_id", domain)

    def test_r8_r13_duplicate_keeps_conditions(self):
        """R8: a duplicated template keeps its conditions, on its own
        questions."""
        copy = self.wt.copy()
        self.assertFalse(copy.used)
        q3 = copy.question_ids.filtered(lambda q: q.kind == "choice")
        q4 = copy.question_ids.filtered(lambda q: q.kind == "photo")
        self.assertEqual(q4.condition_question_id, q3)
        self.assertEqual(
            q4.condition_option_id,
            q3.option_ids.filtered(lambda o: o.label == "Dañado"),
        )
