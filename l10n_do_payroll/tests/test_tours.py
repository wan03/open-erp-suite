# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys (acceptance test 43; the employee and payslip screens of I3
and I4), in Spanish."""

from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import D, DoPayrollData


@tagged("post_install", "-at_install")
class TestTours(DoPayrollData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls._users()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll"], ["es_DO"], overwrite=True
        )
        # On a fresh database, the first web client request for Spanish reads the
        # translation files of every installed module, which can take longer than
        # the browser waits for the page. Read them here, once, for both tours.
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        readonly = cls.env.ref("account.group_account_readonly", False)
        for user in (cls.manager, cls.officer):
            user.write({"lang": "es_DO", "tz": "America/Santo_Domingo"})
            # With payroll_account, the payslip form shows journals, which need
            # read-only accounting rights.
            if readonly:
                user.group_ids = [Command.link(readonly.id)]

    def test_43_setup_journey(self):
        """Test 43 (R3, R14, R20): the payroll manager sets size and SRL from
        2026-01-01, answers D1 and adds a version of DO_SMN, in Spanish."""
        self.start_tour("/odoo", "l10n_do_payroll_setup_tour", login="nomina_admin")
        Parameter = self.env["base.time.parameter"]
        size = Parameter.l10n_do_get_figure(
            "DO_COMPANY_SIZE", D(2026, 1, 1), self.company
        )
        self.assertEqual(size, "mediana")
        self.assertEqual(
            Parameter.l10n_do_get_figure("DO_SRL_RATE", D(2026, 1, 1), self.company),
            1.10,
        )
        answer = self.env["l10n_do.payroll.decision.answer"].search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(
            (
                answer.decision_id.code,
                answer.option_id.code,
                answer.date_from,
                answer.adviser_name,
                answer.user_id,
            ),
            ("D1", "horas", D(2026, 1, 1), "Contadora de prueba", self.manager),
        )
        version = self.env["base.time.parameter.version"].search(
            [("code", "=", "DO_SMN"), ("date_from", "=", D(2027, 2, 1))]
        )
        self.assertEqual(
            (version.value, version.l10n_do_state, version.l10n_do_source),
            ("25000.0", "provisional", "Aviso de prueba"),
        )

    def test_officer_employee_and_payslip(self):
        """R33, R40, R74: the payroll officer records a dependant on Darío's
        form, then computes his March 2026 payslip in the browser."""
        self._setup_people()
        self._officer_manages_ventas()
        decision = self.env["l10n_do.payroll.decision"].search([("code", "=", "D5")])
        self.env["l10n_do.payroll.decision.answer"].create(
            {
                "decision_id": decision.id,
                "option_id": decision.option_ids.filtered(lambda o: o.code == "no").id,
                "date_from": D(2026, 1, 1),
                "adviser_name": "Contadora de prueba",
                "company_id": self.company.id,
            }
        )
        self.start_tour(
            f"/odoo/action-hr.open_view_employee_list_my/{self.dario.id}",
            "l10n_do_payroll_payslip_tour",
            login="nomina_oficial",
        )
        self.assertEqual(self.dario.l10n_do_dependant_ids.name, "Madre de Darío")
        payslip = self.env["hr.payslip"].search([("employee_id", "=", self.dario.id)])
        self.assertEqual(payslip.state, "verify")
        totals = {line.code: line.total for line in payslip.line_ids}
        self.assertAlmostEqual(totals["DO_DEP"], 1919.78, places=2)
        self.assertAlmostEqual(totals["DO_NETO"], 35273.57, places=2)
