# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of the labour forms' acceptance tests (specs/l10n_do_payroll_filings.md,
"Fixtures" and "Labour forms"): those of the TSS files, the contract types
Indefinido, Temporal and Ocasional, and Jorge. Every person, company and number
here is made up."""

import io

import openpyxl

from odoo.addons.l10n_do_payroll_tss.tests.common import D, TssCase

__all__ = ["D", "LabourCase"]


class LabourCase(TssCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The nationality column shows the country's name in Spanish.
        cls.env["ir.module.module"]._load_module_terms(
            ["base", "l10n_do_payroll_labour_forms"], ["es_DO"], overwrite=True
        )
        ContractType = cls.env["hr.contract.type"]
        cls.indefinido = ContractType.create(
            {"name": "Indefinido", "l10n_do_dgt_class": "fijo"}
        )
        cls.temporal = ContractType.create(
            {"name": "Temporal", "l10n_do_dgt_class": "fijo"}
        )
        cls.ocasional = ContractType.create(
            {"name": "Ocasional", "l10n_do_dgt_class": "movil_ocasional"}
        )
        for employee in (cls.ana, cls.bruno, cls.carla, cls.frank):
            employee.version_id.contract_type_id = cls.indefinido
        cls.jorge = cls._employee(
            "Jorge Temporal Cruz",
            35000.0,
            "99900000110",
            start=D(2026, 1, 1),
        )
        cls.jorge.version_id.contract_type_id = cls.temporal
        cls.vacation_type = cls.env["hr.leave.type"].create(
            {
                "name": "Vacaciones de prueba",
                "requires_allocation": False,
                "company_id": cls.company.id,
            }
        )
        cls.company.l10n_do_dgt_vacation_leave_type_ids = cls.vacation_type

    def dgt(self, kind, month=None, year=2026, user=None, compute=True, **values):
        """A labour form of the fixtures' company, in Spanish, made by
        ``user``."""
        Filing = self.Filing.with_user(user) if user else self.Filing
        filing = Filing.with_context(lang="es_DO").create(
            dict(
                {
                    "kind": kind,
                    "company_id": self.company.id,
                    "period_month": str(month) if month else False,
                    "period_year": year,
                },
                **values,
            )
        )
        if compute:
            filing.action_compute()
        return filing

    @staticmethod
    def rows(filing, with_excluded=False):
        """The rows of the list as printed: header -> value."""
        lines = filing.dgt_line_ids
        if not with_excluded:
            lines = lines.filtered(lambda line: not line.excluded)
        return [dict(line._l10n_do_columns()) for line in lines]

    @staticmethod
    def row_of(rows, name):
        found = [row for row in rows if row["Nombre"] == name]
        return found[0] if len(found) == 1 else found

    def vacation(self, employee, start, end):
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Vacaciones",
                    "employee_id": employee.id,
                    "holiday_status_id": self.vacation_type.id,
                    "request_date_from": start,
                    "request_date_to": end,
                }
            )
        )
        if leave.state != "validate":
            leave.action_approve()
        self.assertEqual(leave.state, "validate")
        return leave

    @staticmethod
    def xlsx_rows(content):
        sheet = openpyxl.load_workbook(io.BytesIO(content)).active
        return [list(row) for row in sheet.iter_rows(values_only=True)]

    def checks_of(self, filing, code):
        return filing.check_ids.filtered(lambda check: check.code == code)
