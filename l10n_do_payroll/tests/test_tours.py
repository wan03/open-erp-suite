# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys (acceptance test 43; the employee and payslip screens of I3
and I4), in Spanish."""

from unittest.mock import patch

from odoo import Command
from odoo.tests import HttpCase, tagged

from ..models.payslip_control import LIMIT_PARAMETER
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

    def test_minimum_wage_banner(self):
        """R71: the payroll manager sees the warning on the version of an
        employee paid below the minimum."""
        self._setup_people()
        employee = self._employee(
            "Irma Mínimo Ruiz", 27000.0, "99900000086", start=D(2026, 3, 1)
        )
        self.start_tour(
            f"/odoo/action-hr.open_view_employee_list_my/{employee.id}",
            "l10n_do_payroll_minimum_tour",
            login="nomina_admin",
        )

    def test_run_checks_and_confirmation(self):
        """R75: the payroll manager confirms a prepared run with Ana and Carla,
        Carla with an advance that makes her net negative."""
        self._setup_people()
        self._officer_manages_ventas()
        self._answer("D2", "ninguno")
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Nómina marzo 2026",
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        ana = self.payslip(self.ana, 2026, 3)
        carla = self.payslip(self.carla, 2026, 3, inputs={"DO_ANT": 30000.0})
        (ana | carla).payslip_run_id = run
        self.start_tour(
            f"/odoo/action-payroll.hr_payslip_run_action/{run.id}",
            "l10n_do_payroll_run_tour",
            login="nomina_admin",
        )
        self.assertEqual((ana.state, carla.state), ("done", "verify"))

    def test_run_confirmed_in_the_background(self):
        """Issue #346: the payroll manager confirms a run larger than the limit
        of one request: it is queued and shows its progress; after the
        scheduled job, the run names the payslip it left unconfirmed."""
        self._setup_people()
        self._answer("D2", "ninguno")
        self.env["ir.config_parameter"].sudo().set_param(LIMIT_PARAMETER, "1")
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Nómina marzo 2026",
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        ana = self.payslip(self.ana, 2026, 3, compute=False)
        carla = self.payslip(
            self.carla, 2026, 3, inputs={"DO_ANT": 30000.0}, compute=False
        )
        (ana | carla).payslip_run_id = run
        self.start_tour(
            f"/odoo/action-payroll.hr_payslip_run_action/{run.id}",
            "l10n_do_payroll_background_run_tour",
            login="nomina_admin",
        )
        self.assertEqual(run.l10n_do_confirm_state, "queued")
        self.assertEqual(run.l10n_do_confirm_user_id, self.manager)
        with patch.object(
            type(self.env["ir.cron"]), "_commit_progress", lambda *a, **k: 60.0
        ):
            run._cron_l10n_do_confirm_runs()
        self.assertEqual((ana.state, carla.state), ("done", "verify"))
        self.start_tour(
            f"/odoo/action-payroll.hr_payslip_run_action/{run.id}",
            "l10n_do_payroll_background_report_tour",
            login="nomina_admin",
        )

    def test_44_run_by_the_officer(self):
        """Test 44 (R75, R79, R92): the payroll officer creates the run of March
        2026 with Ana and Carla in the browser, types Carla's advance of test
        32, sees one payslip with errors and confirms the run: Ana's payslip is
        confirmed and posted, Carla's stays with D-C7. The payroll manager
        then reverses Ana's payslip and creates the corrected one."""
        self._setup_people()
        self._officer_manages_ventas()
        self._answer("D2", "ninguno")
        self.start_tour(
            "/odoo/action-payroll.hr_payslip_run_action",
            "l10n_do_payroll_officer_run_tour",
            login="nomina_oficial",
        )
        run = self.env["hr.payslip.run"].search([("name", "=", "Nómina marzo 2026")])
        self.assertEqual(run.create_uid, self.officer)
        self.assertEqual(
            (run.date_start, run.date_end), (D(2026, 3, 1), D(2026, 3, 31))
        )
        ana = run.slip_ids.filtered(lambda p: p.employee_id == self.ana)
        carla = run.slip_ids.filtered(lambda p: p.employee_id == self.carla)
        self.assertEqual((ana.state, carla.state), ("done", "verify"))
        self.assertTrue(ana.move_id)
        self.assertIn("D-C7", carla.l10n_do_check_ids.mapped("code"))
        self.start_tour(
            f"/odoo/action-payroll.hr_payslip_action/{ana.id}",
            "l10n_do_payroll_reverse_tour",
            login="nomina_admin",
        )
        self.assertTrue(ana.l10n_do_reversed)
        self.assertEqual(ana.l10n_do_correction_ids.state, "verify")

    def test_document_sent_by_the_officer(self):
        """R94 (I9): the payroll officer sends Ana's pay stub by email from her
        payslip; the email carries the document."""
        self._setup_people()
        self._officer_manages_ventas()
        self.ana.work_email = "ana.ficticia@example.com"
        self.ana.work_contact_id.lang = "es_DO"
        slip = self.payslip(self.ana, 2026, 3)
        slip.action_payslip_done()
        self.start_tour(
            f"/odoo/action-payroll.hr_payslip_action/{slip.id}",
            "l10n_do_payroll_document_tour",
            login="nomina_oficial",
        )
        message = slip.message_ids.filtered(
            lambda m: m.message_type == "comment" and m.attachment_ids
        )[:1]
        self.assertIn("Volante de pago", message.subject)
        self.assertIn(self.ana.work_contact_id, message.partner_ids)

    def test_department_analytic_account(self):
        """R84 (I8): the payroll manager sees the department's payroll
        analytic account on its form, in Spanish, and sets it."""
        self._setup_people()
        self._analytic_departments()
        self.ventas.l10n_do_analytic_account_id = False
        self.start_tour(
            f"/odoo/action-hr.hr_department_kanban_action/{self.ventas.id}",
            "l10n_do_payroll_department_tour",
            login="nomina_admin",
        )
        self.assertEqual(self.ventas.l10n_do_analytic_account_id, self.analytic_ventas)

    def test_reverse_and_correct(self):
        """R79 (test 44): the payroll manager reverses Ana's confirmed payslip
        and creates the corrected one."""
        self._setup_people()
        slip = self.payslip(self.ana, 2026, 3)
        slip.action_payslip_done()
        self.start_tour(
            f"/odoo/action-payroll.hr_payslip_action/{slip.id}",
            "l10n_do_payroll_reverse_tour",
            login="nomina_admin",
        )
        self.assertTrue(slip.l10n_do_reversed)
        self.assertEqual(slip.l10n_do_reversal_reason, "Salario incorrecto")
        corrected = slip.l10n_do_correction_ids
        self.assertEqual(corrected.state, "verify")
        self.assertAlmostEqual(
            corrected.line_ids.filtered(lambda line: line.code == "DO_NETO").total,
            52967.35,
            places=2,
        )

    def test_second_fortnight(self):
        """R56, R57, R60: the payroll officer computes Ana's second fortnight of
        March 2026 in the browser, after her confirmed first one."""
        self._setup_people()
        self._officer_manages_ventas()
        self._answer("D10", "proporcional")
        self.ana.create_version(
            {
                "date_version": D(2026, 1, 1),
                "struct_id": self.company.l10n_do_payroll_structure("fortnightly").id,
                "schedule_pay": "bi-monthly",
            }
        )
        first = self.payslip_for(self.ana, D(2026, 3, 1), D(2026, 3, 15))
        first.action_payslip_done()
        self.start_tour(
            "/odoo/action-payroll.hr_payslip_action",
            "l10n_do_payroll_fortnight_tour",
            login="nomina_oficial",
        )
        second = self.env["hr.payslip"].search(
            [("employee_id", "=", self.ana.id), ("date_from", "=", D(2026, 3, 16))]
        )
        self.assertEqual(second.state, "verify")
        self.assertEqual(second.struct_id.l10n_do_kind, "fortnightly")
        self.assertAlmostEqual(
            second.line_ids.filtered(lambda line: line.code == "DO_NETO").total,
            26483.68,
            places=2,
        )

    def test_salary_history_journey(self):
        """R2 of the statutory pay spec: the payroll manager records, in
        Spanish, Bruno's ordinary salary of December 2025; the month is kept
        as its first day, with the user who recorded it."""
        self._setup_people()
        self.start_tour(
            "/odoo", "l10n_do_payroll_salary_history_tour", login="nomina_admin"
        )
        entry = self.env["l10n_do.payroll.salary.history"].search(
            [("employee_id", "=", self.bruno.id)]
        )
        self.assertEqual(
            (entry.month, entry.amount, entry.note, entry.user_id),
            (D(2025, 12, 1), 300000.0, "Registro del sistema anterior", self.manager),
        )

    def test_offcycle_journey(self):
        """R8 of the statutory pay spec: the payroll officer gives Ana's
        off-cycle payslip with a commission of 10,000.00 its pay date,
        10 March 2026, and computes it: it withholds the TSS of its own pay
        only (test A6)."""
        self._setup_people()
        self._officer_manages_ventas()
        self._answer("D2", "ninguno")
        version = self.ana.version_id
        slip = self.env["hr.payslip"].create(
            {
                "employee_id": self.ana.id,
                "company_id": self.company.id,
                "date_from": D(2026, 3, 10),
                "date_to": D(2026, 3, 10),
                "contract_id": version.id,
                "struct_id": self.company.l10n_do_payroll_structure("offcycle").id,
                "journal_id": self.journal.id,
                "input_line_ids": [
                    Command.create(
                        {
                            "code": "DO_COM",
                            "name": "Comisión",
                            "contract_id": version.id,
                            "amount": 10000.0,
                        }
                    )
                ],
            }
        )
        self.start_tour(
            f"/odoo/action-payroll.hr_payslip_action/{slip.id}",
            "l10n_do_payroll_offcycle_tour",
            login="nomina_oficial",
        )
        self.assertEqual(slip.state, "verify")
        self.assertEqual(
            (slip.l10n_do_pay_date, slip.l10n_do_month),
            (D(2026, 3, 10), D(2026, 3, 1)),
        )
        totals = {line.code: line.total for line in slip.line_ids}
        self.assertAlmostEqual(totals["DO_SFS"], 304.00, places=2)
        self.assertAlmostEqual(totals["DO_AFP"], 287.00, places=2)
        self.assertNotIn("DO_SAL", totals)

    def _answer(self, code, option):
        decision = self.env["l10n_do.payroll.decision"].search([("code", "=", code)])
        self.env["l10n_do.payroll.decision.answer"].create(
            {
                "decision_id": decision.id,
                "option_id": decision.option_ids.filtered(
                    lambda o: o.code == option
                ).id,
                "date_from": D(2026, 1, 1),
                "adviser_name": "Contadora de prueba",
                "company_id": self.company.id,
            }
        )
