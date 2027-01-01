# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/l10n_do_payroll_filings.md, "Acceptance tests", for profit
sharing, on top of the payroll's shared fixtures. Every person, company, RNC
and cédula here is made up."""

import hashlib
from pathlib import Path

from odoo.addons.l10n_do_payroll.tests.common import D, DoPayrollCase

FILES = Path(__file__).parent / "files"
# The fixtures' answers for profit sharing ("Profit sharing" of the acceptance
# tests), recorded from 2025-01-01 unless a test says otherwise. DP1 is given
# by each test.
ANSWERS = {
    "DP2": "cierre",
    "DP3": "no",
    "DP4": "solo_participacion",
    "D6": "anualizar_todo",
}
# The TSS files' answers of the shared fixtures (test 34).
TSS_ANSWERS = {
    "DT1": "instructivo",
    "DT2": "ceros",
    "DT3": "aplicado",
    "DT4": "ss_cero",
    "DT5": "incluir",
}
# Appendix B.5 (test 32).
B5_SHA256 = "9408ea2cf3723377a514058f40eb660575a38b09ee6f386585818d2b94fb6a1e"
P_E4 = (
    "Este cálculo está confirmado y no se puede cambiar. Para corregirlo, use "
    "«Crear corrección»."
)


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def example(name):
    """An example file of Appendix B, byte for byte."""
    return (FILES / name).read_bytes()


class ProfitSharingCase(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()
        cls._setup_people()
        cls._spanish()
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll_tss", "l10n_do_payroll_profit_sharing"],
            ["es_DO"],
            overwrite=True,
        )
        ContractType = cls.env["hr.contract.type"]
        cls.indefinido = ContractType.create(
            {"name": "Indefinido", "l10n_do_indefinite": True}
        )
        cls.temporal = ContractType.create({"name": "Temporal"})
        # Bruno, Carla and Darío belong to the payroll's fixtures, not to these:
        # their contracts ended before 2026.
        for employee in (cls.bruno, cls.carla, cls.dario):
            employee.version_id.contract_date_end = D(2025, 12, 31)
        cls.ana.version_id.contract_type_id = cls.indefinido
        cls.Run = cls.env["l10n_do.payroll.profit.sharing"]

    @classmethod
    def _person(cls, name, wage, cedula, start, end=None, contract_type=None):
        employee = cls._employee(name, wage, cedula, department=cls.ventas, start=start)
        employee.version_id.write(
            {
                "contract_type_id": (contract_type or cls.indefinido).id,
                "contract_date_end": end or False,
            }
        )
        return employee

    @classmethod
    def _gabriela(cls):
        cls.gabriela = cls._person(
            "Gabriela Prueba Soto", 30000.0, "99900000086", D(2022, 6, 1)
        )

    @classmethod
    def _hugo(cls):
        cls.hugo = cls._person(
            "Hugo Salida Mota", 45000.0, "99900000094", D(2020, 2, 1), D(2026, 6, 30)
        )

    @classmethod
    def _irene(cls):
        cls.irene = cls._person(
            "Irene Reciente Vega", 36000.0, "99900000102", D(2026, 7, 1)
        )

    @classmethod
    def _jorge(cls):
        cls.jorge = cls._person(
            "Jorge Temporal Cruz",
            35000.0,
            "99900000110",
            D(2026, 1, 1),
            contract_type=cls.temporal,
        )

    @classmethod
    def _luis(cls):
        cls.luis = cls._person(
            "Luis Umbral Paz", 40000.0, "99900000128", D(2024, 2, 15)
        )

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

    def answers(self, start=None, **options):
        """Record the fixtures' answers, or ``options`` instead; an option None
        leaves that decision unanswered."""
        values = dict(ANSWERS, **options)
        for code, option in values.items():
            if option:
                self._record_answer(code, option, start or D(2025, 1, 1))

    def confirm(self, employee, year, month, inputs=None):
        slip = self.payslip(employee, year, month, inputs=inputs)
        slip.action_payslip_done()
        return slip

    def confirm_months(self, employee, year, months):
        for month in months:
            self.confirm(employee, year, month)

    def new_run(
        self,
        profit=5000000.0,
        source="IR-2 2026",
        payment=None,
        user=None,
        compute=True,
    ):
        """A run for the fiscal year 2026, paid on 2027-04-15 unless said."""
        Run = self.Run.with_user(user) if user else self.Run
        run = Run.create(
            {
                "company_id": self.company.id,
                "date_from": D(2026, 1, 1),
                "date_to": D(2026, 12, 31),
                "profit": profit,
                "profit_source": source,
                "payment_date": payment or D(2027, 4, 15),
            }
        )
        if compute:
            # Checks are written in the language of who computes.
            self.spanish(run).action_compute()
        return run

    @staticmethod
    def line_of(run, employee):
        return run.line_ids.filtered(lambda line: line.employee_id == employee)

    @staticmethod
    def checks(run, code=None):
        checks = run.check_ids
        if code:
            checks = checks.filtered(lambda c: c.code == code)
        return checks

    def spanish(self, record):
        return record.with_context(lang="es_DO")
