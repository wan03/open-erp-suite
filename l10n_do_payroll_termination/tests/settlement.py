# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of section E of specs/l10n_do_payroll_statutory_pay.md, step T2:
those of the statutory pay spec (l10n_do_payroll's and the vacation module's
tests) with the decisions the acceptance tests answer from 2025-01-01, and
helpers that record a termination the way a person does (the reason chosen in
the form) and read its settlement. Every name, cédula and amount here is made
up."""

from dateutil.relativedelta import relativedelta

from odoo.tests import Form

from odoo.addons.l10n_do_payroll.tests.common import D
from odoo.addons.l10n_do_payroll_vacation.tests.common import DoVacationCase

from .common import ANSWERS

TERMINATION = "l10n_do.payroll.termination"
MODULES = [
    "l10n_do_payroll_christmas",
    "l10n_do_payroll_vacation",
    "l10n_do_payroll_termination",
]


class DoSettlementCase(DoVacationCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code, option in ANSWERS:
            cls.answer(cls, code, option, D(2025, 1, 1))
        cls.env["ir.module.module"]._load_module_terms(
            MODULES, ["es_DO"], overwrite=True
        )
        cls._officer_manages_ventas()

    # Helpers -----------------------------------------------------------------------

    def history_for(self, employee, end, amount=None, skip=()):
        """Salary history at the wage (or ``amount``) for every month the
        settlement of ``employee`` ending on ``end`` needs: from the month the
        last year starts in (or the service start) to the month before the
        settlement's period."""
        start = end - relativedelta(years=1) + relativedelta(days=1)
        served = employee.l10n_do_service(end)
        start = max(start, served.start)
        period_start = (
            self.env["hr.payslip"]
            .new({"employee_id": employee.id})
            ._l10n_do_regular_period(end)[0]
        )
        last = period_start - relativedelta(days=1)
        if last < start:
            return self.env["l10n_do.payroll.salary.history"]
        return self.history(
            employee,
            (start.year, start.month),
            (last.year, last.month),
            amount if amount is not None else employee.version_id.wage,
            skip,
        )

    def record(self, employee, end, reason, communicated=None, user=None, **extra):
        """A draft termination of ``employee`` on ``end`` whose ``reason`` a
        person chose in the form (R71), with the other fields of the form in
        ``extra``."""
        Termination = self.env[TERMINATION]
        if user:
            Termination = Termination.with_user(user)
        form = Form(Termination)
        form.employee_id = employee
        form.date_communicated = communicated or end
        form.date_end = end
        form.reason = reason
        for name, value in extra.items():
            setattr(form, name, value)
        return form.save().with_env(self.env)

    def terminate(self, employee, end, reason, communicated=None, **extra):
        """A termination confirmed by the payroll officer; returns its draft
        settlement, computed (R80)."""
        record = self.record(employee, end, reason, communicated, **extra)
        record.with_user(self.officer).action_confirm()
        return record.settlement_id

    def settle(self, settlement):
        """The officer confirms the settlement."""
        settlement.with_user(self.officer).action_payslip_done()
        self.assertEqual(settlement.state, "done")
        return settlement

    def recompute(self, settlement):
        settlement.compute_sheet()
        return settlement

    def messages(self, slip, code):
        return slip.l10n_do_check_ids.filtered(lambda c: c.code == code).mapped(
            "message"
        )

    def spanish_messages(self, slip, code):
        return self.messages(slip.with_context(lang="es_DO"), code)
