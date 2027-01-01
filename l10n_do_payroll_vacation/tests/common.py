# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/l10n_do_payroll_statutory_pay.md, "Acceptance tests", for
the vacation module: the people of l10n_do_payroll's statutory fixtures, the
vacation allocations and leaves. Every name, cédula and amount
here is made up."""

from odoo.addons.l10n_do_payroll.tests.common import D
from odoo.addons.l10n_do_payroll.tests.statutory import DoStatutoryCase

MODULE = "l10n_do_payroll_vacation"


class DoVacationCase(DoStatutoryCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_DO"], overwrite=True
        )
        cls.vacation_type = cls.env.ref(f"{MODULE}.leave_type_vacation")
        cls.Allocation = cls.env["hr.leave.allocation"]
        cls.Employee = cls.env["hr.employee"]

    def allocate(self, employee, days, start, **extra):
        """An approved allocation of "Vacaciones" from ``start``."""
        values = {
            "holiday_status_id": self.vacation_type.id,
            "employee_id": employee.id,
            "allocation_type": "regular",
            "number_of_days": days,
            "date_from": start,
        }
        values.update(extra)
        allocation = self.Allocation.create(values)
        if allocation.state != "validate":
            allocation._action_validate()
        return allocation

    def vacation(self, employee, start, end, approve=True, days=30):
        """A vacation of ``employee`` from ``start`` to ``end``, approved
        unless ``approve`` is False; an allocation of ``days`` days from a year
        before covers it when the employee has none."""
        if not self.Allocation.search_count(
            [
                ("employee_id", "=", employee.id),
                ("holiday_status_id", "=", self.vacation_type.id),
            ]
        ):
            self.allocate(employee, days, D(start.year - 1, start.month, 1))
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Vacaciones de prueba",
                    "employee_id": employee.id,
                    "holiday_status_id": self.vacation_type.id,
                    "request_date_from": start,
                    "request_date_to": end,
                }
            )
        )
        if approve:
            leave.action_approve()
        return leave

    def es(self, record):
        return record.with_context(lang="es_DO")
