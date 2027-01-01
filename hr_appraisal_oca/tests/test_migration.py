# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #327: upgrading a database from 19.0.1.0.0."""

import importlib.util

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path

from .common import AppraisalPeopleMixin


def _pre_migration():
    path = file_path("hr_appraisal_oca/migrations/19.0.1.1.0/pre-migration.py")
    spec = importlib.util.spec_from_file_location(
        "hr_appraisal_oca_pre_migration_19_0_1_1_0", path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged("post_install", "-at_install")
class TestMigration(AppraisalPeopleMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_people()

    def test_r327_upgrade_from_19_0_1_0_0(self):
        """#327: the employees' text moves to the stored column; appraisals
        not yet confirmed, which 19.0.1.0.0 started published, become drafts;
        a self-assessment published after confirmation stays published."""
        confirmed = self.appraisal
        confirmed.action_confirm()
        confirmed.write(
            {
                "employee_feedback": "<p>Texto publicado inventado</p>",
                "employee_feedback_published": True,
            }
        )
        new = self.colleague_appraisal
        new.employee_feedback = "<p>Texto sin confirmar inventado</p>"
        self.env.flush_all()
        cr = self.env.cr
        # The 19.0.1.0.0 shape: the text in its own column, published by
        # default before confirmation.
        cr.execute(
            "ALTER TABLE hr_appraisal "
            "RENAME COLUMN employee_feedback_stored TO employee_feedback"
        )
        cr.execute(
            "UPDATE hr_appraisal SET employee_feedback_published = TRUE "
            "WHERE id = %s",
            [new.id],
        )
        _pre_migration().migrate(cr, "19.0.1.0.0")
        self.env.invalidate_all()
        self.assertIn("Texto publicado inventado", str(confirmed.employee_feedback))
        self.assertTrue(confirmed.employee_feedback_published)
        self.assertIn("Texto sin confirmar inventado", str(new.employee_feedback))
        self.assertFalse(new.employee_feedback_published)
        self.assertFalse(
            new.with_user(self.manager_user).employee_feedback,
        )
        # A fresh install is left alone.
        _pre_migration().migrate(cr, None)
