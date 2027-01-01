# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    def _payroll_portal_notice(self, today):
        """Why the payslips of this employee record are hidden in the portal
        today, or False when they are shown. Section I (the former-employee
        policy) fills this in."""
        self.ensure_one()
        return False
