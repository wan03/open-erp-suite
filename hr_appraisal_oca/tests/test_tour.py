# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #315: the appraisal screens, in a browser.

The spec asks for no phone-sized run of these screens, so they run on the
default desktop viewport only.
"""

from odoo.tests import HttpCase, tagged

from .common import MANAGER_TEXT, NOTE_TEXT, AppraisalPeopleMixin

APPRAISALS = "/odoo/action-hr_appraisal_oca.hr_appraisal_action_form"


@tagged("post_install", "-at_install")
class TestAppraisalTours(AppraisalPeopleMixin, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_people()
        cls.appraisal.with_user(cls.manager_user).action_confirm()

    def test_r2_r3_manager_screen(self):
        """R2, R3: on screen, the manager sees the cards of their own people
        only, writes and shares the feedback, publishes the employee's
        feedback after confirming the dialog, closes the appraisal and sends
        a request by email for another one."""
        self.start_tour(
            APPRAISALS, "hr_appraisal_oca_manager_tour", login="gerente_inv"
        )
        self.env.invalidate_all()
        self.assertEqual(self.appraisal.state, "3_done")
        self.assertTrue(self.appraisal.employee_feedback_published)
        self.assertTrue(self.appraisal.manager_feedback_published)
        shared = self.appraisal.with_user(self.employee_user).manager_feedback
        self.assertIn("Comentario del gerente en el recorrido", str(shared))
        self.assertIn(
            "decided, as Appraisal Officer",
            " ".join(str(b) for b in self.appraisal.message_ids.mapped("body")),
        )
        request = self.colleague_appraisal.message_ids.filtered(
            lambda m: self.colleague.work_contact_id in m.partner_ids
            or "colega_inv@example.com" in (m.partner_ids.mapped("email") or [])
        )
        self.assertTrue(request)
        new = self.env["hr.appraisal"].search(
            [("employee_id", "=", self.colleague.id), ("date_close", "=", "2027-07-31")]
        )
        self.assertEqual(new.manager_ids, self.manager)
        self.assertEqual(new.state, "1_new")

    def test_r1_r3_employee_screen(self):
        """R1, R3: on screen, the employee sees their own appraisal only; the
        manager's unshared feedback and private note are not shown; once the
        manager shares the feedback, it is; the note never is."""
        self.appraisal.with_user(self.manager_user).write(
            {"manager_feedback": MANAGER_TEXT, "note": NOTE_TEXT}
        )
        self.start_tour(
            APPRAISALS, "hr_appraisal_oca_employee_hidden_tour", login="empleada_inv"
        )
        self.env.invalidate_all()
        self.assertIn(
            "Mi autoevaluación del recorrido", str(self.appraisal.employee_feedback)
        )
        self.assertIn("Texto privado", str(self.appraisal.manager_feedback))
        self.appraisal.with_user(self.manager_user).action_publish_manager_feedback()
        self.start_tour(
            APPRAISALS, "hr_appraisal_oca_employee_shared_tour", login="empleada_inv"
        )

    def test_config_screens(self):
        """The HR officer adds a template and a tag from the configuration
        menu."""
        self.start_tour(
            APPRAISALS, "hr_appraisal_oca_config_tour", login="recursos_inv"
        )
        template = self.env["hr.appraisal.template"].search(
            [("description", "=", "Evaluación semestral del recorrido")]
        )
        self.assertIn(
            "¿Qué logró en el semestre?",
            str(template.appraisal_manager_feedback_template),
        )
        self.assertTrue(
            self.env["hr.appraisal.tag"].search(
                [("name", "=", "Plan de mejora del recorrido")]
            )
        )

    def test_settings_screen(self):
        """Bug fixed: the administrator, not made an appraisal officer by hand,
        saw no appraisal settings. They make a template the default one."""
        self.start_tour(
            "/odoo/action-hr_appraisal_oca.action_hr_appraisal_config_settings",
            "hr_appraisal_oca_settings_tour",
            login="admin",
        )
        self.assertEqual(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("hr_appraisal_oca.default_appraisal_template_id"),
            str(self.template.id),
        )
