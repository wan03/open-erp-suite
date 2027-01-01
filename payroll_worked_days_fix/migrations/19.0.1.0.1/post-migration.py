# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Issue #340: on update, list the refunds made before in another company than
the payslip they refund. Nothing is changed (readme/USAGE.md)."""

from odoo import SUPERUSER_ID, api

from odoo.addons.payroll_worked_days_fix.hooks import report_foreign_refunds


def migrate(cr, version):
    if not version:
        return
    report_foreign_refunds(api.Environment(cr, SUPERUSER_ID, {}))
