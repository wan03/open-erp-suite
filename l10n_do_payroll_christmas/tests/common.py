# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of section B of specs/l10n_do_payroll_statutory_pay.md: those of
the statutory pay spec (l10n_do_payroll's tests), D13 ``con_liquidacion``
answered from 2025-01-01, and Gerardo. Every name, cédula and amount here is
made up."""

from odoo.addons.l10n_do_payroll.tests.common import D
from odoo.addons.l10n_do_payroll.tests.statutory import DoStatutoryCase

MODULE = "l10n_do_payroll_christmas"
PAY_DATE = D(2026, 12, 18)


class DoChristmasCase(DoStatutoryCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.answer(cls, "D13", "con_liquidacion", D(2025, 1, 1))
        cls.gerardo = cls._employee("Gerardo Gerente Mota", 400000.0, "99900000177")
        cls.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_DO"], overwrite=True
        )

    def christmas(
        self, employee, pay_date=PAY_DATE, inputs=None, compute=True, year=2026
    ):
        """A Christmas payslip of ``employee`` for ``year``, paid on
        ``pay_date``, with the inputs typed (code -> amount)."""
        slip = self.env["hr.payslip"]._l10n_do_christmas_new(
            employee, year, pay_date, journal=self.journal
        )
        for code, amount in (inputs or {}).items():
            slip.input_line_ids.create(
                {
                    "payslip_id": slip.id,
                    "code": code,
                    "name": code,
                    "contract_id": slip.contract_id.id,
                    "amount": amount,
                }
            )
        if compute:
            slip.compute_sheet()
        return slip

    def christmas_run(
        self, employees=None, pay_date=PAY_DATE, uncapped=False, year=2026, user=None
    ):
        """The run "Navidad <year>" paid on ``pay_date``, with a Christmas
        payslip for ``employees`` (those due when None)."""
        Run = self.env["hr.payslip.run"]
        if user:
            Run = Run.with_user(user)
        run = Run.create(
            {
                "name": f"Navidad {year}",
                "l10n_do_christmas": True,
                "l10n_do_christmas_year": year,
                "l10n_do_pay_date": pay_date,
                "l10n_do_christmas_uncapped": uncapped,
                "journal_id": self.journal.id,
                "company_id": self.company.id,
            }
        )
        run.action_l10n_do_christmas_add(employees)
        return run

    def slip_of(self, run, employee):
        return run.slip_ids.filtered(lambda p: p.employee_id == employee)

    def messages(self, slip, code):
        return slip.l10n_do_check_ids.filtered(lambda c: c.code == code).mapped(
            "message"
        )

    def year_history(self, employee, wage=None, skip=()):
        """History for January to November 2026 at the wage (section B)."""
        return self.history(
            employee, (2026, 1), (2026, 11), wage or employee.version_id.wage, skip
        )
