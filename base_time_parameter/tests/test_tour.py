# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import date

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestTimeParameterTour(HttpCase):
    def test_h2_time_parameter_screen(self):
        """H2: a manager of time parameters adds a parameter with two dated
        versions from the Time Parameters screen; each date gets its value."""
        manager = new_test_user(
            self.env,
            login="parametros_recorrido",
            groups="base.group_user,base_time_parameter.group_time_parameter",
        )
        manager.company_ids = [Command.set(self.env.company.ids)]
        self.start_tour(
            "/odoo/action-base_time_parameter.base_time_parameter_action",
            "base_time_parameter_tour",
            login=manager.login,
        )
        parameter = self.env["base.time.parameter"].search([("code", "=", "TOUR_RATE")])
        self.assertEqual(parameter.name, "Tasa de recorrido")
        self.assertEqual(parameter.company_id, self.env.company)
        self.assertEqual(len(parameter.version_ids), 2)
        Partner = self.env["res.partner"].with_user(manager)
        self.assertEqual(
            Partner.get_time_parameter("TOUR_RATE", date(2026, 6, 30)), 1.1
        )
        self.assertEqual(Partner.get_time_parameter("TOUR_RATE", date(2026, 7, 1)), 1.2)
