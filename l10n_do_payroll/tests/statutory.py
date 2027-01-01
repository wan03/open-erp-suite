# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/l10n_do_payroll_statutory_pay.md, "Acceptance tests": the
people of its table on top of the fixtures of specs/l10n_do_payroll.md, the
decisions its tests answer from 2025-01-01, and the salary history (R2) they
use. Every name, cédula and amount here is made up."""

import importlib
from datetime import date

from odoo.addons.l10n_do_payroll.models.engine import dec, money

from .common import D
from .test_partial import DoPartialCase

NOTE = "Registro anterior de prueba"


def statutory():
    """The module of the shared definitions, imported when a test needs it."""
    return importlib.import_module("odoo.addons.l10n_do_payroll.models.statutory")


def collector():
    return importlib.import_module(
        "odoo.addons.l10n_do_payroll.models.lookup"
    ).Collector()


def months(first, last):
    """The first days of the months from ``first`` to ``last`` ((year, month)
    pairs), both included."""
    year, month = first
    while (year, month) <= last:
        yield date(year, month, 1)
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


class DoStatutoryCase(DoPartialCase):
    """The fixtures of the statutory pay spec: H3's, plus its people, and the
    decisions D1 ``horas``, D2 ``ninguno``, D6 ``anualizar_todo`` and D7
    ``si`` answered from 2025-01-01. D22 is answered by the tests that need it,
    so that one can see it asked."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code, option in (
            ("D1", "horas"),
            ("D2", "ninguno"),
            ("D6", "anualizar_todo"),
            ("D7", "si"),
        ):
            cls.answer(cls, code, option, D(2025, 1, 1))
        # Ana: H3's version from 2025-01-01, and one from 2021-01-04 to
        # 2024-12-31 at the same wage.
        cls.ana.version_id.copy(
            {
                "date_version": D(2021, 1, 4),
                "contract_date_start": D(2021, 1, 4),
                "contract_date_end": D(2024, 12, 31),
            }
        )
        cls.eva = cls._employee("Eva Turnos Rosario", 47660.0, "99900000078")
        cls.luis = cls._employee(
            "Luis Breve Castillo", 45000.0, "99900000094", start=D(2026, 7, 16)
        )
        cls.rosa = cls._employee(
            "Rosa Aumento Cruz", 60000.0, "99900000102", start=D(2024, 3, 1)
        )
        cls.rosa.create_version({"date_version": D(2026, 7, 1), "wage": 66000.0})
        cls.tomas = cls._employee("Tomás Licencia Ortiz", 60000.0, "99900000110")
        cls.enrique = cls._employee(
            "Enrique Quincena Díaz", 60000.0, "99900000128", start=D(2024, 6, 1)
        )
        cls.enrique.version_id.write(
            {
                "struct_id": cls.company.l10n_do_payroll_structure("fortnightly").id,
                "schedule_pay": "bi-monthly",
            }
        )
        cls.sofia = cls._employee(
            "Sofía Semestre Lara", 40000.0, "99900000136", start=D(2026, 1, 1)
        )
        cls.marta = cls._employee(
            "Marta Cierre Gil", 50000.0, "99900000144", start=D(2024, 3, 1)
        )
        cls.pablo = cls._employee(
            "Pablo Despido Luna", 35000.0, "99900000151", start=D(2023, 5, 2)
        )
        cls.irene = cls._employee("Irene Renuncia Soto", 40000.0, "99900000169")
        cls.ramon = cls._employee(
            "Ramón Ejemplo Vidal", 30000.0, "99900000185", start=D(2022, 2, 1)
        )
        cls.hugo = cls._employee(
            "Hugo Antiguo Marte", 50000.0, "99900000201", start=D(1990, 6, 1)
        )

    # Helpers -----------------------------------------------------------------------

    def history(self, employee, first, last, amount, skip=()):
        """Salary history (R2) of ``amount`` for each month from ``first`` to
        ``last``, except the months in ``skip`` ((year, month) pairs)."""
        History = self.env["l10n_do.payroll.salary.history"]
        return History.create(
            [
                {
                    "employee_id": employee.id,
                    "month": month,
                    "amount": amount,
                    "note": NOTE,
                }
                for month in months(first, last)
                if (month.year, month.month) not in skip
            ]
        )

    def leaves_on(self, employee, day):
        """The employee's contract ends on ``day`` (T)."""
        versions = employee.version_ids.sorted("date_version")
        versions[-1].contract_date_end = day

    def amount(self, days, rate):
        """Days × a daily value, rounded to the cent."""
        return money(dec(days) * rate)

    def rate(self, value):
        return statutory().format_rate(value)

    def assertMoney(self, value, expected, msg=None):
        self.assertEqual(money(value), money(expected), msg)

    def fortnight(self, employee, start, end, inputs=None, compute=True):
        return self.payslip_for(employee, start, end, inputs=inputs, compute=compute)
