# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

import psycopg2

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import WorksheetCase, make_company


@tagged("post_install", "-at_install")
class TestChoice(WorksheetCase):
    """Section C: which worksheet an order gets, and the copy."""

    def _new_order(self, **values):
        return self.env["fsm.order"].create(
            dict({"location_id": self.loc_pinos.id}, **values)
        )

    def test_01_r12_r13_r15_choice(self):
        """Test 1 (R12, R13, R15): O1 has WT's six lines in sequence, O4 has
        WT2's line, an order of T_INST without category has none, and a
        template made afterwards does not reach an existing order."""
        self.assertEqual(self.o1.worksheet_id.template_id, self.wt)
        self.assertEqual(
            self.o1.worksheet_id.template_name, "Mantenimiento de aire acondicionado"
        )
        self.assertEqual(
            self.o1.worksheet_id.line_ids.mapped("label"),
            [
                "Inspección",
                "¿El equipo enciende?",
                "Presión de refrigerante",
                "Estado del filtro",
                "Foto del filtro dañado",
                "Observaciones",
            ],
        )
        self.assertEqual(
            self.o1.worksheet_id.line_ids.mapped("kind"),
            ["section", "yes_no", "number", "choice", "photo", "text"],
        )
        self.assertEqual(self.o4.worksheet_id.template_id, self.wt2)
        self.assertEqual(len(self.o4.worksheet_id.line_ids), 1)
        bare = self._new_order(type=self.type_inst.id)
        self.assertFalse(bare.worksheet_id)
        wt3 = self.env["fsm.worksheet.template"].create(
            {
                "name": "Instalación básica",
                "company_id": self.company.id,
                "order_type_ids": [(6, 0, self.type_inst.ids)],
                "question_ids": [(0, 0, {"kind": "yes_no", "label": "¿Instalado?"})],
            }
        )
        wt3.active = True
        self.assertFalse(bare.worksheet_id)
        # A new order of that type gets it.
        self.assertEqual(
            self._new_order(type=self.type_inst.id).worksheet_id.template_id, wt3
        )

    def test_r13_copy_settings(self):
        """R13: the line copies the question's settings, options and
        condition."""
        q2 = self.line(self.o1, "Presión de refrigerante")
        self.assertEqual(
            (q2.required, q2.number_min, q2.number_max, q2.number_digits, q2.unit),
            (True, 0.0, 600.0, 1, "psi"),
        )
        self.assertTrue(q2.number_min_set and q2.number_max_set)
        q3 = self.line(self.o1, "Estado del filtro")
        self.assertEqual(q3.option_ids.mapped("label"), ["Limpio", "Sucio", "Dañado"])
        q4 = self.line(self.o1, "Foto del filtro dañado")
        self.assertEqual(q4.condition_line_id, q3)
        self.assertEqual(q4.condition_option_id, self.option(q3, "Dañado"))
        self.assertEqual((q4.photo_min, q4.photo_max), (1, 3))
        self.assertEqual(self.line(self.o1, "Observaciones").text_max, 500)
        self.assertTrue(self.wt.used)

    def test_r12_lowest_sequence_wins(self):
        """R12: among templates for the type, the lowest sequence, then
        the lowest id."""
        first = self.env["fsm.worksheet.template"].create(
            {
                "name": "Antes",
                "company_id": self.company.id,
                "sequence": 5,
                "order_type_ids": [(6, 0, self.type_mant.ids)],
            }
        )
        self.assertEqual(
            self._new_order(type=self.type_mant.id).worksheet_id.template_id,
            self.wt,
            "an inactive template is not picked",
        )
        first.active = True
        self.assertEqual(
            self._new_order(type=self.type_mant.id).worksheet_id.template_id, first
        )
        # The type wins over the category.
        order = self._new_order(
            type=self.type_mant.id, category_ids=[(6, 0, self.cat_e.ids)]
        )
        self.assertEqual(order.worksheet_id.template_id, first)

    def test_r12_other_company_not_picked(self):
        """R12: only templates of the order's company are picked."""
        other = make_company(self.env, "Ajena SRL")
        other.fsm_worksheet_retention = "10"
        self.wt.company_id = other
        self.assertFalse(self._new_order(type=self.type_mant.id).worksheet_id)

    def test_02_r11_r12_order_template_first(self):
        """Test 2 (R11, R12): order template FT with WT2: a new order of
        type T_MANT with FT gets WT2."""
        ft = self.env["fsm.template"].create(
            {"name": "Mantenimiento estándar", "worksheet_template_id": self.wt2.id}
        )
        order = self._new_order(type=self.type_mant.id, template_id=ft.id)
        self.assertEqual(order.worksheet_id.template_id, self.wt2)
        # An archived worksheet template on FT is skipped.
        self.wt2.active = False
        order = self._new_order(type=self.type_mant.id, template_id=ft.id)
        self.assertEqual(order.worksheet_id.template_id, self.wt)

    def test_03_r10_r13_r16_copy_is_independent(self):
        """Test 3 (R10, R13, R16): renaming WT's Q1 leaves O1's line; a
        second worksheet for O1 breaks the database's unique constraint."""
        self.wt.question_ids.filtered(lambda q: q.kind == "yes_no").label = "¿Enciende?"
        self.assertTrue(
            self.o1.worksheet_id.line_ids.filtered(
                lambda r: r.label == "¿El equipo enciende?"
            )
        )
        with (
            self.assertRaises(psycopg2.errors.UniqueViolation),
            mute_logger("odoo.sql_db"),
        ):
            self.env["fsm.worksheet"].create({"order_id": self.o1.id})
            self.env.flush_all()

    def test_04_r12_r14_type_change_and_answers(self):
        """Test 4 (R12, R14): changing type and category without answers
        replaces the worksheet; with an answer, setting another template by
        code is refused."""
        self.o1.write(
            {"type": self.type_inst.id, "category_ids": [(6, 0, self.cat_e.ids)]}
        )
        self.assertEqual(self.o1.worksheet_id.template_id, self.wt2)
        self.assertEqual(len(self.o1.worksheet_ids), 1)
        self.o1.write({"type": self.type_mant.id, "category_ids": [(5, 0, 0)]})
        self.assertEqual(self.o1.worksheet_id.template_id, self.wt)
        self.line(self.o1, "¿El equipo enciende?").value_yes_no = "yes"
        with self.assertRaisesText(
            UserError, r"^Ya hay respuestas; no se puede cambiar la plantilla\.$"
        ):
            self.o1.worksheet_template_id = self.wt2
        # With an answer, a type change keeps the worksheet and its answer.
        self.o1.write({"type": self.type_inst.id})
        self.assertEqual(self.o1.worksheet_id.template_id, self.wt)
        self.assertEqual(self.line(self.o1, "¿El equipo enciende?").value_yes_no, "yes")

    def test_r12_no_pick_removes_worksheet(self):
        """R12: a type change to a type with no template removes an
        unanswered worksheet."""
        other = self.env["fsm.order.type"].create({"name": "Otro"})
        self.o1.type = other
        self.assertFalse(self.o1.worksheet_ids)

    def test_r14_manual_set_clear_recopy(self):
        """R14: a dispatcher sets and clears the worksheet template while no
        answer exists, and copies the current version again."""
        order = self.o2.with_user(self.user_marta)
        order.worksheet_template_id = self.wt2
        self.assertEqual(order.worksheet_id.template_id, self.wt2)
        order.worksheet_template_id = False
        self.assertFalse(order.worksheet_id)
        order.worksheet_template_id = self.wt
        self.wt.question_ids.filtered(lambda q: q.kind == "text").label = "Notas"
        self.assertFalse(
            order.worksheet_id.line_ids.filtered(lambda r: r.label == "Notas")
        )
        order.action_fsm_worksheet_recopy()
        self.assertTrue(
            order.worksheet_id.line_ids.filtered(lambda r: r.label == "Notas")
        )
        self.assertTrue(order.fsm_worksheet_template_editable)
        self.line(self.o2, "¿El equipo enciende?").value_yes_no = "no"
        self.assertFalse(order.fsm_worksheet_template_editable)
        with self.assertRaisesText(
            UserError, r"^Ya hay respuestas; no se puede cambiar la plantilla\.$"
        ):
            order.action_fsm_worksheet_recopy()
        # Only dispatchers.
        with self.assertRaises(AccessError):
            self.o4.with_user(self.user_ana).worksheet_template_id = self.wt

    def test_r14_explicit_template_on_create(self):
        """R14: a template given when the order is created is the one it
        gets."""
        order = self._new_order(
            type=self.type_mant.id, worksheet_template_id=self.wt2.id
        )
        self.assertEqual(order.worksheet_id.template_id, self.wt2)

    def test_r15_existing_orders_untouched_on_install(self):
        """R15: the module gives no worksheet to orders that exist when it is
        installed: nothing in its data or hooks creates worksheets, so an
        order written without type, template or category changes keeps
        having none."""
        order = self._new_order(
            scheduled_date_start=datetime(2027, 3, 16, 13, 0), type=False
        )
        self.assertFalse(order.worksheet_id)
        order.write({"scheduled_date_start": datetime(2027, 3, 16, 14, 0)})
        self.assertFalse(order.worksheet_id)
