# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/l10n_do_payroll_filings.md, "Acceptance tests", on top of
the payroll's shared fixtures. Every person, company, RNC, cédula, NSS and
passport here is made up."""

import hashlib
from pathlib import Path

from odoo.addons.l10n_do_payroll.tests.common import D, DoPayrollCase

FILES = Path(__file__).parent / "files"
# The fixtures' answers, recorded from 2025-01-01 unless a test says otherwise.
ANSWERS = {
    "DT1": "instructivo",
    "DT2": "ceros",
    "DT3": "aplicado",
    "DT4": "ss_cero",
    "DT5": "incluir",
}
# Appendix B.1 (test 1).
B1_SHA256 = "6c88ec1ca61f2e716a4c674102997ecc83582a9a03a1692dcb84b459f97d647a"
G_E1 = (
    "Este documento ya se generó y no se puede modificar. Para corregirlo, use "
    "«Crear corrección»."
)
G_E2 = "Un documento presentado no se puede descartar, eliminar ni volver a borrador."
G_E3 = (
    "El archivo guardado no coincide con su huella y no se descargará. Avise al "
    "administrador de nómina."
)


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def example(name):
    """An example file of Appendix B, byte for byte."""
    return (FILES / name).read_bytes()


class TssCase(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()
        cls._setup_people()
        # Darío belongs to the payroll's fixtures, not to these: his contract
        # ended before 2026 and he is archived.
        cls.dario.version_id.contract_date_end = D(2025, 12, 31)
        cls.dario.active = False
        cls._spanish()
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll_tss"], ["es_DO"], overwrite=True
        )
        cls.env["l10n_do.payroll.withholding.agent"].create(
            {
                "employee_id": cls.bruno.id,
                "date_from": D(2025, 1, 1),
                "kind": "otro_agente",
                "agent_rnc": "199000048",
            }
        )
        cls.frank = cls._employee(
            "Frank Extranjero Lima",
            60000.0,
            passport_id="X0000001",
            l10n_do_contributes=False,
            sex="male",
            birthday=D(1990, 4, 15),
            l10n_do_tss_first_names="Frank",
            l10n_do_tss_last_name1="Extranjero",
            l10n_do_tss_last_name2="Lima",
        )
        # Ana's incentive needs D6 (the payroll's fixtures). Carla's salary is
        # below the medium company's minimum wage: her payslip needs D2, answered
        # as in the payroll's test 4, and, to be confirmed, a recorded exception
        # to the minimum wage (the payroll's D-C5, D-C6).
        cls._record_answer("D6", "anualizar_todo", D(2025, 1, 1))
        cls._record_answer("D2", "ninguno", D(2025, 1, 1))
        cls.carla.version_id.l10n_do_min_wage_exception = "Excepción de prueba"
        cls.Filing = cls.env["l10n_do.payroll.filing"]

    @classmethod
    def _record_answer(cls, code, option, start, company=None):
        decision = cls.env["l10n_do.payroll.decision"].search([("code", "=", code)])
        return cls.env["l10n_do.payroll.decision.answer"].create(
            {
                "decision_id": decision.id,
                "option_id": decision.option_ids.filtered(
                    lambda o: o.code == option
                ).id,
                "date_from": start,
                "adviser_name": "Contadora de prueba",
                "adviser_role": "Contador externo",
                "company_id": (company or cls.company).id,
            }
        )

    @classmethod
    def _other_company(cls, name, **values):
        """A second Dominican company, with the chart of l10n_do and so with a
        bank journal."""
        company = cls.env["res.company"].create(
            dict(
                {
                    "name": name,
                    "country_id": cls.env.ref("base.do").id,
                    "currency_id": cls.env.ref("base.DOP").id,
                },
                **values,
            )
        )
        cls.env["account.chart.template"].try_loading("do", company, install_demo=False)
        return company

    def answers(self, start=None, **options):
        """Record the fixtures' answers to DT1-DT5, or ``options`` instead;
        an option None leaves that decision unanswered."""
        values = dict(ANSWERS, **options)
        for code, option in values.items():
            if option:
                self._record_answer(code, option, start or D(2025, 1, 1))

    def confirm(self, employee, year, month, inputs=None):
        slip = self.payslip(employee, year, month, inputs=inputs)
        slip.action_payslip_done()
        return slip

    def march(self, without=()):
        """Test 1's March 2026 payslips, confirmed: Ana with an incentive of
        10,000.00, Bruno, Carla with travel allowances of 5,000.00, Frank."""
        inputs = {
            self.ana: {"DO_INC": 10000.0},
            self.carla: {"DO_VIAT": 5000.0},
        }
        slips = self.env["hr.payslip"]
        for employee in (self.ana, self.bruno, self.carla, self.frank):
            if employee not in without:
                slips |= self.confirm(employee, 2026, 3, inputs.get(employee))
        return slips

    def filing(self, kind="AM", month=3, year=2026, user=None, compute=True):
        Filing = self.Filing.with_user(user) if user else self.Filing
        filing = Filing.create(
            {
                "kind": kind,
                "company_id": self.company.id,
                "period_month": str(month),
                "period_year": year,
            }
        )
        if compute:
            filing.action_compute()
        return filing

    @staticmethod
    def content(filing):
        output = filing.output_ids
        return output._l10n_do_bytes()

    def generated(self, kind="AM", month=3, year=2026, user=None):
        filing = self.filing(kind, month, year, user=user)
        filing.action_generate()
        return filing

    def checks(self, filing, code=None, severity=None):
        checks = filing.check_ids
        if code:
            checks = checks.filtered(lambda c: c.code == code)
        if severity:
            checks = checks.filtered(lambda c: c.severity == severity)
        return checks

    def spanish(self, filing):
        return filing.with_context(lang="es_DO")

    def line_of(self, filing, employee):
        return filing.line_ids.filtered(lambda line: line.employee_id == employee)
