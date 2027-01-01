# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, new_test_user, tagged

from .common import LANG, TZ, setup_spanish


@tagged("post_install", "-at_install")
class TestTour(HttpCase):
    """Tour 60 of specs/fieldservice_worksheet.md as a browser journey
    (standards/testing.md), in Spanish."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        setup_spanish(cls.env)
        company = cls.env.ref("base.main_company")
        company.fsm_worksheet_retention = "10"
        cls.user_jefe = new_test_user(
            cls.env,
            login="jefe.campo",
            name="Rafael Peña",
            groups="fieldservice.group_fsm_manager",
            company_id=company.id,
            tz=TZ,
            lang=LANG,
        )
        cls.env["fsm.location"].create(
            {"name": "Bombas del Norte", "street": "Calle Primera 1", "city": "Moca"}
        )

    def test_60_design_and_answer(self):
        """Tour 60 (R4-R9, R18): design, activate, assign, answer, complete."""
        self.start_tour(
            "/odoo/action-fieldservice_worksheet.fsm_worksheet_template_action",
            "fieldservice_worksheet_tour",
            login="jefe.campo",
        )
        template = self.env["fsm.worksheet.template"].search(
            [("name", "=", "Revisión de bomba de agua")]
        )
        self.assertEqual(len(template), 1)
        self.assertTrue(template.active)
        self.assertEqual(template.create_uid, self.user_jefe)
        self.assertEqual(
            [
                (q.kind, q.label, q.required, q.unit or "")
                for q in template.question_ids
            ],
            [
                ("yes_no", "¿La bomba arranca?", True, ""),
                ("number", "Altura de bombeo", False, "m"),
            ],
        )
        order = self.env["fsm.order"].search(
            [("location_id.name", "=", "Bombas del Norte")]
        )
        self.assertEqual(len(order), 1)
        self.assertEqual(order.worksheet_id.template_id, template)
        self.assertEqual(
            order.stage_id, self.env.ref("fieldservice.fsm_stage_completed")
        )
        lines = order.worksheet_id.line_ids
        self.assertEqual(lines[0].value_yes_no, "yes")
        self.assertEqual(
            (lines[1].value_number, lines[1].value_number_set), (12.0, True)
        )
        self.assertEqual(set(lines.mapped("answered_by")), {self.user_jefe})
        self.assertTrue(order.worksheet_id.retention_until)
