# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of section B of specs/l10n_do_payroll_statutory_pay.md,
in Spanish: test F1 (the manager answers D11, the officer runs "Navidad
2026") and the list of differences with its complement (R30)."""

from odoo import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.l10n_do_payroll.tests.common import TZ, D, DoPayrollData

from .common import MODULE, PAY_DATE


@tagged("post_install", "-at_install")
class TestChristmasTours(DoPayrollData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls._users()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll", MODULE], ["es_DO"], overwrite=True
        )
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        readonly = cls.env.ref("account.group_account_readonly", False)
        for user in (cls.manager, cls.officer):
            user.write({"lang": "es_DO", "tz": TZ})
            if readonly:
                user.group_ids = [Command.link(readonly.id)]
        # Only Ana and Gerardo work for the company (test F1).
        cls._company_figure("DO_COMPANY_SIZE", "mediana", D(2025, 1, 1))
        cls._company_figure("DO_SRL_RATE", 1.10, D(2025, 1, 1))
        cls.env["l10n_do.payroll.setup"]._ensure_partners(cls.company)
        cls.calendar = cls.env.ref("l10n_do_payroll.calendar_rd_44")
        cls.ventas = cls.env["hr.department"].create(
            {"name": "Ventas", "company_id": cls.company.id}
        )
        cls.ana = cls._employee(
            "Ana Ficticia Pérez", 60000.0, "99900000011", "199000021", cls.ventas
        )
        cls.gerardo = cls._employee(
            "Gerardo Gerente Mota", 400000.0, "99900000177", department=cls.ventas
        )
        cls._officer_manages_ventas()
        History = cls.env["l10n_do.payroll.salary.history"]
        for employee in (cls.ana, cls.gerardo):
            History.create(
                [
                    {
                        "employee_id": employee.id,
                        "month": D(2026, month, 1),
                        "amount": employee.version_id.wage,
                        "note": "Registro anterior de prueba",
                    }
                    for month in range(1, 12)
                ]
            )

    def test_f1_december_run(self):
        """F1 (R23, R26, R91): the payroll manager answers D11 with
        ``minimo_empresa``; the payroll officer creates "Navidad 2026" for
        2026-12-18, sees Ana 60,000.00 and Gerardo 137,448.00, and confirms
        the run; all texts in Spanish."""
        self.start_tour(
            "/odoo", "l10n_do_payroll_christmas_d11_tour", login="nomina_admin"
        )
        answer = self.env["l10n_do.payroll.decision.answer"].search(
            [("company_id", "=", self.company.id), ("decision_id.code", "=", "D11")]
        )
        self.assertEqual(
            (answer.option_id.code, answer.date_from, answer.user_id),
            ("minimo_empresa", D(2026, 1, 1), self.manager),
        )
        self.start_tour(
            "/odoo", "l10n_do_payroll_christmas_run_tour", login="nomina_oficial"
        )
        run = self.env["hr.payslip.run"].search(
            [("l10n_do_christmas", "=", True), ("company_id", "=", self.company.id)]
        )
        self.assertEqual((run.name, run.l10n_do_pay_date), ("Navidad 2026", PAY_DATE))
        self.assertEqual(run.l10n_do_christmas_year, 2026)
        amounts = {
            slip.employee_id: (slip.state, slip.l10n_do_christmas_amount)
            for slip in run.slip_ids
        }
        self.assertEqual(
            amounts,
            {self.ana: ("done", 60000.0), self.gerardo: ("done", 137448.0)},
        )

    def test_r30_differences(self):
        """R30: the payroll officer opens "Nómina › Navidad › Diferencias",
        reads Ana's difference of 500.00 and creates its complement."""
        decision = self.env["l10n_do.payroll.decision"].search([("code", "=", "D11")])
        self.env["l10n_do.payroll.decision.answer"].create(
            {
                "decision_id": decision.id,
                "option_id": decision.option_ids[:1].id,
                "date_from": D(2026, 1, 1),
                "adviser_name": "Contadora de prueba",
                "company_id": self.company.id,
            }
        )
        christmas = self.env["hr.payslip"]._l10n_do_christmas_new(
            self.ana, 2026, PAY_DATE, journal=self.journal
        )
        christmas.compute_sheet()
        christmas.action_payslip_done()
        december = self.payslip(self.ana, 2026, 12, inputs={"DO_COM": 6000.0})
        december.action_payslip_done()
        self.start_tour(
            "/odoo",
            "l10n_do_payroll_christmas_differences_tour",
            login="nomina_oficial",
        )
        complement = self.env["hr.payslip"].search(
            [("l10n_do_christmas_origin_id", "=", christmas.id)]
        )
        self.assertTrue(complement.l10n_do_christmas_complement)
        self.assertEqual(
            {line.code: line.total for line in complement.line_ids}["DO_NAV"], 500.0
        )
