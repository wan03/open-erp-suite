# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/l10n_do_payroll.md, "Acceptance tests": the fictional company
"Prueba Nómina SRL", its departments, people and users. Every name, RNC, cédula
and NSS here is made up."""

import calendar
from datetime import date

from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user

TZ = "America/Santo_Domingo"
D = date


class DoPayrollData:
    @classmethod
    def _setup_company(cls):
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env["res.company"].create(
            {
                "name": "Prueba Nómina SRL",
                "vat": "199000013",
                "country_id": cls.env.ref("base.do").id,
                "currency_id": cls.env.ref("base.DOP").id,
            }
        )
        cls.env = cls.env(
            context=dict(cls.env.context, allowed_company_ids=[cls.company.id])
        )
        cls.env.user.company_ids |= cls.company
        cls.env.user.company_id = cls.company
        # The fixtures' company uses the chart of l10n_do (R82).
        cls.env["account.chart.template"].try_loading(
            "do", cls.company, install_demo=False
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "Nómina de prueba",
                "code": "NOMP",
                "type": "general",
                "company_id": cls.company.id,
            }
        )

    @classmethod
    def _account(cls, code, company=None):
        """The account of the company's chart with this code."""
        company = company or cls.company
        return (
            cls.env["account.account"]
            .with_company(company)
            .search([("code", "=", code), ("company_ids", "in", company.ids)], limit=1)
        )

    @classmethod
    def _analytic_departments(cls):
        """Fixtures: the analytic accounts "Ventas" and "Administración" of the
        departments (R84)."""
        plan = cls.env["account.analytic.plan"].create({"name": "Departamentos"})
        Analytic = cls.env["account.analytic.account"]
        cls.analytic_ventas = Analytic.create(
            {"name": "Ventas", "plan_id": plan.id, "company_id": cls.company.id}
        )
        cls.analytic_administracion = Analytic.create(
            {
                "name": "Administración",
                "plan_id": plan.id,
                "company_id": cls.company.id,
            }
        )
        cls.ventas.l10n_do_analytic_account_id = cls.analytic_ventas
        cls.administracion.l10n_do_analytic_account_id = cls.analytic_administracion

    @classmethod
    def _company_figure(cls, code, value, start, company=None, **extra):
        """A company version of a figure, as the setup page writes it."""
        return cls.env["base.time.parameter"].l10n_do_set_company_figure(
            company or cls.company, code, value, start, source="prueba", **extra
        )

    @classmethod
    def _setup_people(cls):
        """Departments, the 44-hour schedule and the people of the fixtures, with
        the company figures and partners of the shared fixtures."""
        cls._company_figure("DO_COMPANY_SIZE", "mediana", D(2025, 1, 1))
        cls._company_figure("DO_SRL_RATE", 1.10, D(2025, 1, 1))
        cls.env["l10n_do.payroll.setup"]._ensure_partners(cls.company)
        cls.calendar = cls.env.ref("l10n_do_payroll.calendar_rd_44", False) or cls.env[
            "resource.calendar"
        ].create({"name": "Horario de prueba", "tz": TZ, "company_id": cls.company.id})
        Department = cls.env["hr.department"]
        cls.ventas = Department.create({"name": "Ventas", "company_id": cls.company.id})
        cls.administracion = Department.create(
            {"name": "Administración", "company_id": cls.company.id}
        )
        cls.ana = cls._employee(
            "Ana Ficticia Pérez", 60000.0, "99900000011", "199000021", cls.ventas
        )
        cls.bruno = cls._employee(
            "Bruno Inventado Gómez",
            300000.0,
            "99900000029",
            "199000031",
            cls.administracion,
        )
        cls.carla = cls._employee(
            "Carla Ejemplo Díaz", 25000.0, "99900000037", "199000064", cls.ventas
        )
        cls.dario = cls._employee(
            "Darío Muestra Peña", 40000.0, "99900000045", "199000072", cls.ventas
        )

    @classmethod
    def _employee(
        cls,
        name,
        wage,
        cedula=False,
        nss=False,
        department=None,
        start=None,
        calendar=None,
        **extra,
    ):
        """An employee with one version from ``start`` (2025-01-01 when not
        given) on the monthly structure."""
        start = start or D(2025, 1, 1)
        values = {
            "name": name,
            "company_id": cls.company.id,
            "department_id": department.id if department else False,
            "identification_id": cedula,
            "ssnid": nss,
            "resource_calendar_id": (calendar or cls.calendar).id,
            "tz": TZ,
        }
        values.update(extra)
        employee = cls.env["hr.employee"].create(values)
        employee.version_id.write(
            {
                "date_version": start,
                "contract_date_start": start,
                "wage": wage,
                "struct_id": cls.company.l10n_do_payroll_structure("monthly").id,
                "schedule_pay": "monthly",
                "resource_calendar_id": (calendar or cls.calendar).id,
            }
        )
        return employee

    @classmethod
    def _officer_manages_ventas(cls):
        """The payroll officer's employee manages Ventas, so that OCA's officer
        rule shows the officer the payslips of Ventas (fixtures)."""
        manager = cls.env["hr.employee"].create(
            {
                "name": "Oficial de nómina",
                "company_id": cls.company.id,
                "user_id": cls.officer.id,
            }
        )
        cls.ventas.manager_id = manager

    def payslip(self, employee, year, month, inputs=None, user=None, compute=True):
        """The monthly payslip of ``employee`` for the month, with the inputs typed
        (code -> amount), computed unless ``compute`` is False."""
        start = D(year, month, 1)
        end = D(year, month, calendar.monthrange(year, month)[1])
        return self.payslip_for(employee, start, end, inputs, user, compute)

    def payslip_for(
        self, employee, start, end, inputs=None, user=None, compute=True, contract=None
    ):
        """The payslip of ``employee`` from ``start`` to ``end``, on the version
        OCA finds for the period, or on ``contract``."""
        Payslip = self.env["hr.payslip"]
        if user:
            Payslip = Payslip.with_user(user)
        values = Payslip.get_payslip_vals(start, end, employee.id)["value"]
        contract = contract or self.env["hr.version"].browse(values["contract_id"])
        slip = Payslip.create(
            {
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_from": start,
                "date_to": end,
                "contract_id": contract.id,
                "struct_id": values["struct_id"] or contract.struct_id.id,
                "journal_id": self.journal.id,
                "worked_days_line_ids": [
                    Command.create(line) for line in values["worked_days_line_ids"]
                ],
                "input_line_ids": [
                    Command.create(line) for line in values["input_line_ids"]
                ],
            }
        )
        for code, amount in (inputs or {}).items():
            line = slip.input_line_ids.filtered(lambda i, code=code: i.code == code)
            if not line:
                line = slip.input_line_ids.create(
                    {
                        "payslip_id": slip.id,
                        "code": code,
                        "name": code,
                        "contract_id": slip.contract_id.id,
                    }
                )
            line.amount = amount
        if compute:
            slip.compute_sheet()
        return slip

    @staticmethod
    def amounts(slip):
        """The payslip's line totals by code."""
        return {line.code: round(line.total, 2) for line in slip.line_ids}

    def assertAmounts(self, slip, expected):
        """Each code's line total equals the amount, to the cent; ``None`` means
        the payslip has no such line."""
        amounts = self.amounts(slip)
        for code, amount in expected.items():
            with self.subTest(code=code):
                if amount is None:
                    self.assertNotIn(code, amounts)
                else:
                    self.assertIn(code, amounts)
                    self.assertAlmostEqual(amounts[code], amount, places=2)

    def answer(self, code, option, start, user=None, company=None, **extra):
        """Record a company's answer to a decision (R20)."""
        decision = self.env["l10n_do.payroll.decision"].search([("code", "=", code)])
        values = {
            "decision_id": decision.id,
            "option_id": decision.option_ids.filtered(lambda o: o.code == option).id,
            "date_from": start,
            "adviser_name": "Contadora de prueba",
            "adviser_role": "Contador externo",
            "company_id": (company or self.company).id,
        }
        values.update(extra)
        Answer = self.env["l10n_do.payroll.decision.answer"]
        if user:
            Answer = Answer.with_user(user)
        return Answer.create(values)

    @classmethod
    def _spanish(cls):
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll"], ["es_DO"], overwrite=True
        )

    @classmethod
    def _users(cls):
        company = cls.company
        common = {"company_id": company.id, "company_ids": [Command.set(company.ids)]}
        cls.manager = new_test_user(
            cls.env,
            login="nomina_admin",
            name="Administradora de nómina",
            groups="base.group_user,payroll.group_payroll_manager",
            **common,
        )
        cls.officer = new_test_user(
            cls.env,
            login="nomina_oficial",
            name="Oficial de nómina",
            groups="base.group_user,payroll.group_payroll_user",
            **common,
        )
        cls.hr_user = new_test_user(
            cls.env,
            login="rrhh_usuario",
            name="Usuario de RR. HH.",
            groups="base.group_user,hr.group_hr_user",
            **common,
        )
        cls.accountant = new_test_user(
            cls.env,
            login="contable",
            name="Contable",
            groups="base.group_user,account.group_account_user",
            **common,
        )


class DoPayrollCase(DoPayrollData, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls.Parameter = cls.env["base.time.parameter"]
        cls.Version = cls.env["base.time.parameter.version"]

    def figure(self, code, company=None):
        """The shared (or the company's) figure with this code."""
        return self.Parameter.search(
            [
                ("code", "=", code),
                ("company_id", "=", company.id if company else False),
            ]
        )

    def version(self, code, start, company=None):
        return self.figure(code, company).version_ids.filtered(
            lambda v: v.date_from == start
        )
