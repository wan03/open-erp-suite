# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/l10n_do_payroll.md, "Acceptance tests": the fictional company
"Prueba Nómina SRL", its departments, people and users. Every name, RNC, cédula
and NSS here is made up."""

from datetime import date

from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user

TZ = "America/Santo_Domingo"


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
        if "account.journal" in cls.env:
            cls.journal = cls.env["account.journal"].create(
                {
                    "name": "Nómina de prueba",
                    "code": "NOMP",
                    "type": "general",
                    "company_id": cls.company.id,
                }
            )

    @classmethod
    def _company_figure(cls, code, value, start, company=None, **extra):
        """A company version of a figure, as the setup page writes it."""
        return cls.env["base.time.parameter"].l10n_do_set_company_figure(
            company or cls.company, code, value, start, source="prueba", **extra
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


D = date
