# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import WorksheetCase

MISSING_Q1 = ("worksheet_missing", "Falta responder: ¿El equipo enciende?")
MISSING_Q2 = ("worksheet_missing", "Falta responder: Presión de refrigerante")
MISSING_Q3 = ("worksheet_missing", "Falta responder: Estado del filtro")
PHOTOS_Q4 = (
    "worksheet_photos",
    "Foto del filtro dañado: tiene 0 de 1 fotos obligatorias.",
)


@tagged("post_install", "-at_install")
class TestBlockers(WorksheetCase):
    """Sections C (R8) and E: blockers, the refused completion, the box."""

    def _q3(self, label):
        q3 = self.line(self.o1, "Estado del filtro")
        q3.value_option_id = self.option(q3, label)

    def test_10_r8_r23_blockers(self):
        """Test 10 (R8, R23): with Q3 «Limpio» the blockers are Q1 and Q2;
        with «Dañado» and no photo, the photo is a third."""
        self._q3("Limpio")
        self.assertEqual(self.o1._fsm_completion_blockers(), [MISSING_Q1, MISSING_Q2])
        self._q3("Dañado")
        self.assertEqual(
            self.o1._fsm_completion_blockers(), [MISSING_Q1, MISSING_Q2, PHOTOS_Q4]
        )

    def test_11_r8_hidden_answer_kept(self):
        """Test 11 (R8): a photo on Q4 stays when Q3 hides Q4, Q4 is not a
        blocker then, and is visible again with its photo."""
        self.answer_o1(q3="Dañado")
        photo = self.add_photo()
        q4 = self.line(self.o1, "Foto del filtro dañado")
        self.assertTrue(q4.visible)
        self._q3("Limpio")
        self.assertFalse(q4.visible)
        self.assertEqual(q4.photo_ids, photo)
        self.assertNotIn(q4, self.o1.worksheet_line_ids)
        self.assertFalse(self.o1._fsm_completion_blockers())
        self._q3("Dañado")
        self.assertTrue(q4.visible)
        self.assertEqual(q4.photo_ids, photo)
        self.assertIn(q4, self.o1.worksheet_line_ids)

    def test_r8_chained_conditions(self):
        """R8: a question whose source is hidden is hidden too."""
        q5 = self.wt.question_ids.filtered(lambda q: q.label == "Observaciones")
        q4 = self.wt.question_ids.filtered(lambda q: q.kind == "photo")
        q1 = self.wt.question_ids.filtered(lambda q: q.kind == "yes_no")
        # Q4 is a photo question: not a valid source; Q1 is.
        q5.write({"condition_question_id": q1.id, "condition_yes_no": "yes"})
        q4.sequence = 7  # after Q5 now; its condition (Q3) stays earlier
        order = self.env["fsm.order"].create(
            {"type": self.type_mant.id, "location_id": self.loc_pinos.id}
        )
        line5 = self.line(order, "Observaciones")
        self.assertFalse(line5.visible)
        self.line(order, "¿El equipo enciende?").value_yes_no = "yes"
        self.assertTrue(line5.visible)
        # A choice condition whose source becomes hidden.
        q3 = self.wt.question_ids.filtered(lambda q: q.kind == "choice")
        q3.write({"condition_question_id": q1.id, "condition_yes_no": "yes"})
        order = self.env["fsm.order"].create(
            {"type": self.type_mant.id, "location_id": self.loc_pinos.id}
        )
        self.line(order, "¿El equipo enciende?").value_yes_no = "yes"
        line3 = self.line(order, "Estado del filtro")
        line3.value_option_id = self.option(line3, "Dañado")
        line4 = self.line(order, "Foto del filtro dañado")
        self.assertTrue(line4.visible)
        self.line(order, "¿El equipo enciende?").value_yes_no = "no"
        self.assertFalse(line3.visible)
        self.assertFalse(line4.visible)

    def test_12_r3_r24_completion_refused(self):
        """Test 12 (R3, R24): O1 with no answers cannot be completed, by
        action_complete() or by a write of the completed stage;
        cancelling works."""
        message = (
            "No se puede completar OS-0101:\n"
            "- Falta responder: ¿El equipo enciende?\n"
            "- Falta responder: Presión de refrigerante\n"
            "- Falta responder: Estado del filtro"
        )
        with self.assertRaises(UserError) as caught:
            self.o1.action_complete()
        self.assertEqual(caught.exception.args[0], message)
        with self.assertRaises(UserError) as caught:
            self.o1.with_context(bypass_order_completed_stage=True).write(
                {"stage_id": self.stage_completed.id}
            )
        self.assertEqual(caught.exception.args[0], message)
        self.assertFalse(self.o1.is_closed)
        self.o1.action_cancel()
        self.assertEqual(self.o1.stage_id, self.stage_cancelled)

    def test_r24_completed_when_answered(self):
        """R24: with every required answer the order completes."""
        self.answer_o1()
        self.complete(self.o1)

    def test_13_r24_more_than_ten(self):
        """Test 13 (R24): twelve missing answers: ten lines, then «- y 2
        más»."""
        template = self.env["fsm.worksheet.template"].create(
            {
                "name": "Doce preguntas",
                "company_id": self.company.id,
                "order_type_ids": [(6, 0, self.type_inst.ids)],
                "question_ids": [
                    (
                        0,
                        0,
                        {
                            "sequence": index,
                            "kind": "yes_no",
                            "label": f"Pregunta {index:02d}",
                            "required": True,
                        },
                    )
                    for index in range(1, 13)
                ],
            }
        )
        template.active = True
        order = self.env["fsm.order"].create(
            {
                "name": "OS-0999",
                "type": self.type_inst.id,
                "location_id": self.loc_rosa.id,
            }
        )
        with self.assertRaises(UserError) as caught:
            order.action_complete()
        lines = caught.exception.args[0].split("\n")
        self.assertEqual(lines[0], "No se puede completar OS-0999:")
        self.assertEqual(
            lines[1:11], [f"- Falta responder: Pregunta {i:02d}" for i in range(1, 11)]
        )
        self.assertEqual(lines[11:], ["- y 2 más"])

    def test_14_r22_r25_r26_count_and_filter(self):
        """Test 14 (R22, R25, R26): the stored count, the filter, the badge."""
        self.assertEqual(self.o1.fsm_blocker_count, 3)
        self.assertEqual(self.o1.fsm_blocker_badge, "3 pendientes")
        self.answer_o1()
        self.assertEqual(self.o1.fsm_blocker_count, 0)
        self.assertFalse(self.o1.fsm_blocker_badge)
        filter_domain = [("fsm_blocker_count", ">", 0)]
        found = self.env["fsm.order"].search(
            filter_domain + [("id", "in", (self.o1 | self.o2).ids)]
        )
        self.assertEqual(found, self.o2)
        self.line(self.o1, "¿El equipo enciende?").value_yes_no = False
        self.assertEqual(self.o1.fsm_blocker_count, 1)
        self.assertEqual(self.o1.fsm_blocker_badge, "1 pendiente")
        self.assertIn(
            self.o1,
            self.env["fsm.order"].search(filter_domain),
        )
        # The search view has the filter.
        arch = self.env["fsm.order"].get_view(view_type="search")["arch"]
        self.assertIn('name="fsm_with_blockers"', arch)
        # A closed order counts none.
        self.o2.action_cancel()
        self.assertEqual(self.o2.fsm_blocker_count, 0)

    def test_r25_box(self):
        """R25: the box lists every blocker message while the order is
        open, then the information lines other modules add."""
        box = self.o1.fsm_pending_html
        self.assertIn("Pendiente para completar", box)
        for _code, message in (MISSING_Q1, MISSING_Q2, MISSING_Q3):
            self.assertIn(message, box)
        self.answer_o1()
        self.assertFalse(self.o1.fsm_pending_html)

    def test_r23_r25_extension_points(self):
        """R23, R24, R25 (extension points for I2): another module's
        blockers and information lines appear in the count, the box and the
        one combined completion message, after the worksheet's."""
        Order = type(self.env["fsm.order"])
        original = Order._fsm_completion_blockers

        def blockers(order):
            return original(order) + [("signature_missing", "Falta la firma <b>.")]

        self.answer_o1()
        with (
            patch.object(Order, "_fsm_completion_blockers", blockers),
            patch.object(
                Order,
                "_fsm_completion_info_lines",
                lambda order: ["Teléfono de Ana: 3 cambios sin enviar."],
            ),
        ):
            self.line(self.o1, "Presión de refrigerante")._fsm_set_answer(None)
            self.assertEqual(self.o1.fsm_blocker_count, 2)
            box = self.o1.fsm_pending_html
            self.assertIn("Falta la firma &lt;b&gt;.", box)
            self.assertIn("Teléfono de Ana: 3 cambios sin enviar.", box)
            self.assertLess(
                box.index("Presión de refrigerante"), box.index("Falta la firma")
            )
            with self.assertRaises(UserError) as caught:
                self.o1._fsm_check_completion()
            self.assertEqual(
                caught.exception.args[0],
                "No se puede completar OS-0101:\n"
                "- Falta responder: Presión de refrigerante\n"
                "- Falta la firma <b>.",
            )
            with self.assertRaises(UserError):
                self.o1.action_complete()

    def test_r25_count_follows_signature(self):
        """R25: the count is recomputed when the order's signature changes
        (I2 adds a signature blocker)."""
        self.answer_o1()
        Order = type(self.env["fsm.order"])
        original = Order._fsm_completion_blockers

        def blockers(order):
            missing = [] if order.signed_by else [("signature_missing", "Falta")]
            return original(order) + missing

        with patch.object(Order, "_fsm_completion_blockers", blockers):
            self.o1.write({"signed_by": False, "signature": False})
            self.assertEqual(self.o1.fsm_blocker_count, 1)
            self.o1.write({"signed_by": "Pedro Almonte"})
            self.assertEqual(self.o1.fsm_blocker_count, 0)

    def test_r20_answers_changed_hook(self):
        """R73 (extension point for I2): every answer change calls the
        order's hook with the lines and the origin."""
        Order = type(self.env["fsm.order"])
        calls = []
        original = Order._fsm_worksheet_answers_changed

        def hook(order, lines, origin):
            calls.append((order.name, lines.mapped("label"), origin))
            return original(order, lines, origin)

        with patch.object(Order, "_fsm_worksheet_answers_changed", hook):
            self.line(self.o1, "Observaciones").value_text = "Ruido"
            self.line(self.o1, "¿El equipo enciende?").with_context(
                fsm_answer_origin="phone"
            )._fsm_set_answer("yes")
            # No change, no call.
            self.line(self.o1, "Observaciones").value_text = "Ruido"
        self.assertEqual(
            calls,
            [
                ("OS-0101", ["Observaciones"], "office"),
                ("OS-0101", ["¿El equipo enciende?"], "phone"),
            ],
        )
