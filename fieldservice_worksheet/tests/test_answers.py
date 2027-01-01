# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import WorksheetCase, jpeg_bytes, pdf_bytes, png_bytes


@tagged("post_install", "-at_install")
class TestAnswers(WorksheetCase):
    """Section D: answering, validation, who and when, history."""

    def test_07_r19_number(self):
        """Test 7 (R19): numbers are rounded half-up to the question's
        decimals before the limits are checked."""
        q2 = self.line(self.o1, "Presión de refrigerante")
        message = r"^El valor debe estar entre 0 y 600 psi\.$"
        q2.write({"value_number": 600.04, "value_number_set": True})
        self.assertEqual(q2.value_number, 600.0)
        with self.assertRaisesText(ValidationError, message):
            q2.write({"value_number": 600.05, "value_number_set": True})
        q2.write({"value_number": 12.35, "value_number_set": True})
        self.assertEqual(q2.value_number, 12.4)
        with self.assertRaisesText(ValidationError, message):
            q2.write({"value_number": -1, "value_number_set": True})
        self.assertEqual(q2.value_number, 12.4)
        template = self.env["fsm.worksheet.template"].create(
            {
                "name": "Solo máximo",
                "company_id": self.company.id,
                "order_type_ids": [(6, 0, self.type_inst.ids)],
                "question_ids": [
                    (
                        0,
                        0,
                        {
                            "kind": "number",
                            "label": "Cantidad",
                            "number_max": 10,
                            "number_max_set": True,
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "kind": "number",
                            "label": "Mínimo",
                            "number_min": 2.5,
                            "number_min_set": True,
                            "number_digits": 2,
                            "unit": "m",
                        },
                    ),
                ],
            }
        )
        template.active = True
        order = self.env["fsm.order"].create(
            {"type": self.type_inst.id, "location_id": self.loc_rosa.id}
        )
        with self.assertRaisesText(
            ValidationError, r"^El valor debe ser como máximo 10\.$"
        ):
            self.line(order, "Cantidad")._fsm_set_answer(11)
        with self.assertRaisesText(
            ValidationError, r"^El valor debe ser al menos 2\.5 m\.$"
        ):
            self.line(order, "Mínimo")._fsm_set_answer(2.494)
        self.line(order, "Mínimo")._fsm_set_answer(2.495)
        self.assertEqual(self.line(order, "Mínimo").value_number, 2.5)
        with self.assertRaises(ValidationError):
            self.line(order, "Cantidad")._fsm_set_answer(float("nan"))

    def test_08_r19_text(self):
        """Test 8 (R19): text is trimmed; too long is refused; blank is no
        answer."""
        q5 = self.line(self.o1, "Observaciones")
        with self.assertRaisesText(
            ValidationError, r"^El texto tiene 501 caracteres; el máximo es 500\.$"
        ):
            q5.value_text = "x" * 501
        q5.value_text = "  Ruido  "
        self.assertEqual(q5.value_text, "Ruido")
        self.assertTrue(q5.is_answered)
        q5.value_text = " "
        self.assertFalse(q5.value_text)
        self.assertFalse(q5.is_answered)

    def test_r19_yes_no_and_choice(self):
        """R19: yes/no takes yes, no or empty; an option must belong to the
        line."""
        q1 = self.line(self.o1, "¿El equipo enciende?")
        q1._fsm_set_answer("no")
        self.assertEqual(q1.value_yes_no, "no")
        q1._fsm_set_answer(None)
        self.assertFalse(q1.value_yes_no)
        with self.assertRaises(ValidationError):
            q1._fsm_set_answer("quizás")
        q3 = self.line(self.o1, "Estado del filtro")
        foreign = self.line(self.o2, "Estado del filtro").option_ids[:1]
        with self.assertRaisesText(
            ValidationError, r"^La opción elegida no pertenece a esta pregunta\.$"
        ):
            q3.value_option_id = foreign
        with self.assertRaisesText(
            ValidationError, r"^La opción elegida no pertenece a esta pregunta\.$"
        ):
            q3._fsm_set_answer(foreign.id)
        q3._fsm_set_answer(self.option(q3, "Sucio").id)
        self.assertEqual(q3.value_option_id.label, "Sucio")

    def test_09_r19_photos(self):
        """Test 9 (R19): the content, not the name, must be JPEG, PNG or
        WebP; at most 8 MB; no more than the maximum."""
        q4 = self.line(self.o1, "Foto del filtro dañado")
        with self.assertRaisesText(
            ValidationError, r"^Solo se aceptan fotos JPEG, PNG o WebP\.$"
        ):
            q4._fsm_add_photo("filtro.jpg", pdf_bytes())
        big = png_bytes() + b"\0" * (9 * 1024 * 1024)
        with self.assertRaisesText(ValidationError, r"^La foto supera 8 MB\.$"):
            q4._fsm_add_photo("grande.png", big)
        for index in range(3):
            q4._fsm_add_photo(f"f{index}.jpg", jpeg_bytes())
        with self.assertRaisesText(
            ValidationError, r"^Esta pregunta admite como máximo 3 fotos\.$"
        ):
            q4._fsm_add_photo("f3.jpg", jpeg_bytes())
        self.assertEqual(q4.photo_count, 3)
        self.assertEqual(set(q4.photo_ids.mapped("res_model")), {q4._name})
        self.assertEqual(set(q4.photo_ids.mapped("res_id")), {q4.id})

    def test_r19_photos_through_the_form_field(self):
        """R19: photos linked through the field (the back office's upload)
        are checked the same way and attached to the line."""
        q4 = self.line(self.o1, "Foto del filtro dañado")
        attachment = self.env["ir.attachment"].create(
            {"name": "filtro.jpg", "raw": pdf_bytes(), "res_model": q4._name}
        )
        with self.assertRaisesText(
            ValidationError, r"^Solo se aceptan fotos JPEG, PNG o WebP\.$"
        ):
            q4.photo_ids = [(4, attachment.id)]
        good = self.env["ir.attachment"].create(
            {"name": "bien.jpg", "raw": jpeg_bytes(), "res_model": q4._name}
        )
        q4.photo_ids = [(4, good.id)]
        self.assertEqual(good.res_id, q4.id)
        self.assertEqual(q4.photo_count, 1)

    def test_16_r20_r21_who_when_history(self):
        """Test 16 (R20, R21): MARTA sets Q2 to 245.5 then 250: two history
        rows, user MARTA, origin office, version 2."""
        q2 = self.line(self.o1, "Presión de refrigerante").with_user(self.user_marta)
        q2.write({"value_number": 245.5, "value_number_set": True})
        q2.write({"value_number": 250, "value_number_set": True})
        logs = self.o1.worksheet_log_ids.sorted("id")
        self.assertEqual(
            [(log.old_value or "", log.new_value) for log in logs],
            [("", "245.5 psi"), ("245.5 psi", "250.0 psi")],
        )
        self.assertEqual(logs.user_id, self.user_marta)
        self.assertEqual(set(logs.mapped("origin")), {"office"})
        self.assertEqual(logs.mapped("question"), ["Presión de refrigerante"] * 2)
        self.assertEqual(logs[0].date, datetime(2027, 3, 15, 12, 0))
        self.assertEqual(q2.version, 2)
        self.assertEqual(q2.answered_by, self.user_marta)
        self.assertEqual(q2.answered_on, datetime(2027, 3, 15, 12, 0))
        self.assertEqual(q2.answer_origin, "office")
        self.assertEqual(
            dict(
                self.env["fsm.worksheet.line"]
                ._fields["answer_origin"]
                ._description_selection(self.env)
            )["office"],
            "Oficina",
        )
        # Writing the same value again is no change.
        q2.write({"value_number": 250, "value_number_set": True})
        self.assertEqual(q2.version, 2)
        self.assertEqual(len(self.o1.worksheet_log_ids), 2)

    def test_r21_history_of_photos_and_clearing(self):
        """R21: adding and removing a photo, and clearing an answer, are
        history rows too; the history is read-only."""
        self.answer_o1(q3="Dañado")
        photo = self.add_photo()
        q4 = self.line(self.o1, "Foto del filtro dañado")
        q4._fsm_remove_photo(photo)
        self.assertFalse(photo.exists())
        q1 = self.line(self.o1, "¿El equipo enciende?")
        q1._fsm_set_answer(None)
        rows = [
            (log.question, log.old_value or "", log.new_value or "")
            for log in self.o1.worksheet_log_ids.sorted("id")
        ]
        self.assertEqual(
            rows[-3:],
            [
                ("Foto del filtro dañado", "", "1 foto"),
                ("Foto del filtro dañado", "1 foto", ""),
                ("¿El equipo enciende?", "Sí", ""),
            ],
        )
        log = self.o1.worksheet_log_ids[:1]
        for user in (self.user_marta, self.user_jefe):
            with self.assertRaises(UserError):
                log.with_user(user).write({"new_value": "x"})
            with self.assertRaises(UserError):
                log.with_user(user).unlink()

    def test_r20_phone_origin(self):
        """R20 (extension point for I2): an answer written with origin
        ``phone`` keeps it, in the line and the history."""
        q1 = self.line(self.o1, "¿El equipo enciende?").with_user(self.user_ana)
        q1.with_context(fsm_answer_origin="phone")._fsm_set_answer("yes")
        self.assertEqual(q1.answer_origin, "phone")
        self.assertEqual(self.o1.worksheet_log_ids.origin, "phone")
        self.assertEqual(q1.answered_by, self.user_ana)

    def test_r22_clearing_a_required_answer(self):
        """R22: a required answer may be cleared while the order is open; it
        is a blocker again."""
        self.answer_o1()
        self.assertFalse(self.o1._fsm_completion_blockers())
        self.line(self.o1, "Presión de refrigerante")._fsm_set_answer(None)
        self.assertEqual(
            self.o1._fsm_completion_blockers(),
            [("worksheet_missing", "Falta responder: Presión de refrigerante")],
        )

    def test_17_r17_closed_orders(self):
        """Test 17 (R17): O1 completed, writing Q5 is refused; back to an
        open stage, it is allowed again."""
        self.answer_o1()
        self.complete(self.o1)
        message = r"^La orden está cerrada; las respuestas no se pueden cambiar\.$"
        q5 = self.line(self.o1, "Observaciones")
        with self.assertRaisesText(UserError, message):
            q5.value_text = "Tarde"
        with self.assertRaisesText(UserError, message):
            self.line(self.o1, "Foto del filtro dañado")._fsm_add_photo(
                "f.jpg", jpeg_bytes()
            )
        self.o1.stage_id = self.env.ref("fieldservice.fsm_stage_new")
        q5.value_text = "Tarde"
        self.assertEqual(q5.value_text, "Tarde")

    def test_r18_progress(self):
        """R18: the progress counts the visible required lines."""
        self.assertEqual(
            self.o1.worksheet_id.progress_text, "0 de 3 obligatorias respondidas"
        )
        self.answer_o1(q3="Dañado")
        self.assertEqual(
            self.o1.worksheet_id.progress_text, "3 de 4 obligatorias respondidas"
        )
        self.add_photo()
        self.assertEqual(
            self.o1.worksheet_id.progress_text, "4 de 4 obligatorias respondidas"
        )

    def test_r18_number_input_in_the_office(self):
        """R18: the office types a number as text; empty text clears it."""
        q2 = self.line(self.o1, "Presión de refrigerante")
        self.assertFalse(q2.number_input)
        q2.number_input = "245.5"
        self.assertEqual((q2.value_number, q2.value_number_set), (245.5, True))
        self.assertEqual(q2.number_input, "245.5")
        q2.number_input = ""
        self.assertFalse(q2.value_number_set)
        with self.assertRaises(ValidationError):
            q2.number_input = "mucho"
        q2.write({"value_number": 3, "value_number_set": True})
        q2.action_fsm_clear_answer()
        self.assertFalse(q2.is_answered)

    def test_r19_answer_text(self):
        """R19, R27 (extension point for I2's conflict note, R101): the
        answer as text, per kind."""
        self.answer_o1(q1="no", q2=250, q3="Sucio")
        self.assertEqual(
            self.line(self.o1, "¿El equipo enciende?")._fsm_answer_text(), "No"
        )
        self.assertEqual(
            self.line(self.o1, "Presión de refrigerante")._fsm_answer_text(),
            "250.0 psi",
        )
        self.assertEqual(
            self.line(self.o1, "Estado del filtro")._fsm_answer_text(), "Sucio"
        )
        self.assertEqual(self.line(self.o1, "Observaciones")._fsm_answer_text(), "")

    def test_r17_r23_settings_of_a_line_are_not_answers(self):
        """R13, R23: only the answer of a line can be written; its copied
        settings (which decide the blockers) and the worksheet's retention
        date cannot, except by the module itself."""
        q1 = self.line(self.o1, "¿El equipo enciende?")
        for user in (self.user_ana, self.user_marta, self.user_jefe):
            with self.assertRaises(AccessError):
                q1.with_user(user).write({"required": False})
            with self.assertRaises(AccessError):
                self.o1.worksheet_id.with_user(user).write(
                    {"retention_until": "2027-03-16"}
                )
        self.assertTrue(q1.required)
        q1.with_user(self.user_ana).value_yes_no = "yes"
        self.assertEqual(q1.value_yes_no, "yes")

    def test_r19_photo_must_be_uploaded_to_the_question(self):
        """R19: an attachment of another record cannot be taken as a
        photo (it would be moved away from that record)."""
        q4 = self.line(self.o1, "Foto del filtro dañado")
        foreign = self.env["ir.attachment"].create(
            {
                "name": "ajena.jpg",
                "raw": jpeg_bytes(),
                "res_model": "res.partner",
                "res_id": self.user_ana.partner_id.id,
            }
        )
        with self.assertRaisesText(
            ValidationError, r"^La foto debe subirse a esta pregunta\.$"
        ):
            q4.photo_ids = [(4, foreign.id)]
        self.assertEqual(foreign.res_model, "res.partner")
