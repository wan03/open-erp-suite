# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #327: an unpublished self-assessment stays private, on screen.

The issue asks for no phone-sized run of these screens, so they run on the
default desktop viewport only.
"""

from odoo.tests import HttpCase, tagged

from .common import AppraisalPeopleMixin

APPRAISALS = "/odoo/action-hr_appraisal_oca.hr_appraisal_action_form"
DRAFT_WORDS = "Borrador del recorrido"


@tagged("post_install", "-at_install")
class TestSelfAssessmentTours(AppraisalPeopleMixin, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_people()
        cls.appraisal.with_user(cls.manager_user).action_confirm()

    def _stored(self):
        self.env.invalidate_all()
        return str(self.appraisal.employee_feedback or "")

    def test_r327_draft_screens(self):
        """#327: the employee writes a draft and their screen says who can
        read it; the assigned manager and a manager above see neither the
        draft nor a button to publish it; another employee does not see the
        appraisal; an appraisal HR officer reads the draft and publishes it
        through the confirmation dialog."""
        self.start_tour(
            APPRAISALS, "hr_appraisal_oca_draft_employee_tour", login="empleada_inv"
        )
        self.assertIn(DRAFT_WORDS, self._stored())
        self.assertFalse(self.appraisal.employee_feedback_published)
        for login in ("gerente_inv", "jefa_inv"):
            self.start_tour(
                APPRAISALS, "hr_appraisal_oca_draft_manager_tour", login=login
            )
        self.start_tour(
            APPRAISALS, "hr_appraisal_oca_draft_other_tour", login="colega_inv"
        )
        self.env.invalidate_all()
        self.assertFalse(self.appraisal.employee_feedback_published)
        self.assertIn(DRAFT_WORDS, self._stored())
        self.start_tour(
            APPRAISALS, "hr_appraisal_oca_draft_officer_tour", login="recursos_inv"
        )
        self.env.invalidate_all()
        self.assertTrue(self.appraisal.employee_feedback_published)

    def test_r327_publish_screens(self):
        """#327: the employee publishes on screen; the assigned manager and a
        manager above then read it, and have no button to withdraw it."""
        self.appraisal.with_user(self.employee_user).write(
            {"employee_feedback": f"<p>{DRAFT_WORDS}</p>"}
        )
        self.start_tour(
            APPRAISALS, "hr_appraisal_oca_publish_employee_tour", login="empleada_inv"
        )
        self.env.invalidate_all()
        self.assertTrue(self.appraisal.employee_feedback_published)
        for login in ("gerente_inv", "jefa_inv"):
            self.start_tour(
                APPRAISALS, "hr_appraisal_oca_published_manager_tour", login=login
            )
        self.env.invalidate_all()
        self.assertTrue(self.appraisal.employee_feedback_published)
