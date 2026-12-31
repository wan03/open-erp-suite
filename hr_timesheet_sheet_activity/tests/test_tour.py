# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import HttpCase, tagged

from .common import ReminderCase


@tagged("post_install", "-at_install")
class TestReviewTour(HttpCase, ReminderCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["hr_timesheet_sheet_activity"], ["es_DO"], overwrite=True
        )
        cls.officer.lang = "es_DO"

    def test_review_tour(self):
        """V10 (T4): the reviewer of three sheets of one week has one reminder,
        which moves to the next sheet once the first is approved."""
        for employee in self.technician_employees:
            self._submit(self._sheet(employee))
        self.start_tour(
            "/odoo",
            "hr_timesheet_sheet_activity_review_tour",
            login=self.officer.login,
        )
