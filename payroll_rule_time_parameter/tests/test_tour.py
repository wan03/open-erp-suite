# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import date

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestRuleParameterTour(HttpCase):
    def test_h2_rule_parameter_screen(self):
        """H2, §2.10: a payroll manager adds a dated figure from the Payroll
        menu; it is a payslip parameter of the manager's company and gives its
        value from its start date."""
        manager = new_test_user(
            self.env,
            login="nomina_recorrido",
            groups="base.group_user,payroll.group_payroll_manager",
        )
        manager.company_ids = [Command.set(self.env.company.ids)]
        self.start_tour(
            "/odoo", "payroll_rule_time_parameter_tour", login=manager.login
        )
        parameter = self.env["base.time.parameter"].search([("code", "=", "TOUR_CAP")])
        self.assertEqual(parameter.name, "Tope de recorrido")
        self.assertEqual(parameter.model_id.model, "hr.payslip")
        self.assertEqual(parameter.company_id, self.env.company)
        self.assertEqual(parameter.version_ids.date_from, date(2026, 2, 1))
        payslip_model = self.env["hr.payslip"].with_user(manager)
        self.assertEqual(
            payslip_model.get_time_parameter("TOUR_CAP", date(2026, 2, 1)), 23223.0
        )
        self.assertIsNone(
            payslip_model.get_time_parameter(
                "TOUR_CAP", date(2026, 1, 31), raise_if_not_found=False
            )
        )
