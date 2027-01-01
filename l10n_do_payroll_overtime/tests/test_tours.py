# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journey F2 of specs/l10n_do_payroll_statutory_pay.md, in Spanish."""

from odoo import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import REGULAR_WEEK, DoOvertimeData


@tagged("post_install", "-at_install")
class TestTours(DoOvertimeData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls._setup_overtime()
        cls._officer_manages_ventas()
        # Read the Spanish translations of the web client once, before the
        # browser asks for them (as l10n_do_payroll's tours do).
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        readonly = cls.env.ref("account.group_account_readonly", False)
        for user in (cls.manager, cls.officer):
            user.write({"lang": "es_DO", "tz": "America/Santo_Domingo"})
            if readonly:
                user.group_ids = [Command.link(readonly.id)]

    def test_f2_sheet_to_payslip(self):
        """F2 (R40, R46): the payroll officer opens Eva's sheet of the week of
        2026-03-09, records "Pago" for the Sunday row, approves it and sees the
        hours on her March payslip (D17 ``doble``: 4 × 250.00 × 2 =
        2,000.00)."""
        self._answer("D17", "doble", D(2025, 1, 1))
        sheet = self.sheet(
            self.eva,
            D(2026, 3, 9),
            REGULAR_WEEK + [(6, "08:00", "12:00")],
            approve=False,
        )
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        self.start_tour(
            "/odoo/action-l10n_do_payroll_overtime.action_hours_sheets",
            "l10n_do_payroll_overtime_sheet_tour",
            login="nomina_oficial",
        )
        self.assertEqual(sheet.state, "aprobada")
        self.assertEqual(sheet.approved_by_id, self.officer)
        sunday = sheet.line_ids.filtered(lambda line: line.date == D(2026, 3, 15))
        self.assertEqual(sunday.rest_choice, "pago")
        self.assertEqual(slip.state, "verify")
        self.assertAmounts(slip, {"DO_DESCANSO": 2000.00})
