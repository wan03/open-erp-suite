# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section L of specs/l10n_do_payroll.md: privacy and access (R89-R94), with
the acceptance tests 38-41, checked by direct calls and, in TestByAddress, by
the addresses a browser would use."""

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools import mute_logger

from .common import D, DoPayrollData
from .test_monthly import DoMonthlyCase

REPORT = "l10n_do_payroll.report_volante_pago"
REPORT_URL = "/report/html/l10n_do_payroll.report_volante_pago_template"
PAYROLL_MODELS = (
    "hr.payslip",
    "hr.payslip.run",
    "hr.payslip.input",
    "hr.payslip.line",
    "l10n_do.payroll.dependant",
    "l10n_do.payroll.withholding.agent",
    "l10n_do.payroll.isr.credit",
    "l10n_do.payroll.decision",
    "l10n_do.payroll.decision.answer",
    "l10n_do.payroll.setup",
)


class DoPrivacyMixin:
    @classmethod
    def _ana_user(cls):
        """Ana's user: an internal user with no HR group, linked to Ana."""
        cls.ana_user = new_test_user(
            cls.env,
            login="ana_ficticia",
            name="Ana Ficticia Pérez",
            groups="base.group_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.ana.user_id = cls.ana_user


@tagged("post_install", "-at_install")
class TestPrivacy(DoPrivacyMixin, DoMonthlyCase):
    """Acceptance tests 38-41 (R89-R94)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._ana_user()

    def setUp(self):
        super().setUp()
        self.slip = self.payslip(self.ana, 2026, 3)
        self.slip.action_payslip_done()

    def assertNoAccess(self, user, model):
        with self.subTest(user=user.login, model=model):
            with self.assertRaises(AccessError), mute_logger("odoo.models"):
                self.env[model].with_user(user).search_read([], ["id"], limit=1)

    def assertNoPayrollMenu(self, user):
        menus = self.env["ir.ui.menu"].with_user(user).load_menus(debug=False)
        self.assertNotIn(self.env.ref("payroll.payroll_menu_root").id, menus)

    def test_38_hr_user(self):
        """Test 38 (R89): an HR user reads the cédula, not the wage, and no
        payslip, run, input, dependant, agent, credit, decision or setting."""
        for model in PAYROLL_MODELS:
            self.assertNoAccess(self.hr_user, model)
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.ana.version_id.with_user(self.hr_user).read(["wage"])
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.ana.with_user(self.hr_user).l10n_do_dependant_ids.mapped("name")
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.env["l10n_do.payroll.setup"].with_user(self.hr_user).action_open()
        ana = self.ana.with_user(self.hr_user)
        self.assertEqual(
            (ana.identification_id, ana.ssnid), ("99900000011", "199000021")
        )
        self.assertNoPayrollMenu(self.hr_user)

    def test_39_accountant(self):
        """Test 39 (R90): an accountant without a payroll group opens no
        payslip, run, input or employee payroll data; the entry is readable."""
        for model in PAYROLL_MODELS:
            self.assertNoAccess(self.accountant, model)
        entry = self.slip.move_id.with_user(self.accountant)
        self.assertEqual(entry.ref, self.slip.number)
        self.assertTrue(entry.line_ids.mapped("balance"))

    def test_40_employee(self):
        """Test 40 (R91): Ana's user sees nothing of payroll in the back
        office: not by search, not by reading her payslip's id, not its
        document, and no payroll menu."""
        for model in PAYROLL_MODELS:
            self.assertNoAccess(self.ana_user, model)
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.slip.with_user(self.ana_user).read(["number", "line_ids"])
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.env["ir.actions.report"].with_user(self.ana_user)._render_qweb_html(
                REPORT, self.slip.ids
            )
        self.assertNoPayrollMenu(self.ana_user)

    def test_41_officer(self):
        """Test 41 (R92, R24, R14): the payroll officer cannot change figures,
        decisions, the setup page or shipped rules, reverse a payslip or set a
        minimum-wage exception."""
        officer = self.officer
        version = self.env["base.time.parameter.version"].search(
            [("code", "=", "DO_SFS_EMPLEADO")], limit=1
        )
        attempts = {
            "figure": lambda: version.with_user(officer).write({"value": "3.05"}),
            "decision": lambda: self.answer("D1", "horas", D(2026, 1, 1), officer),
            "setup": lambda: self.env["l10n_do.payroll.setup"]
            .with_user(officer)
            .action_open(),
            "rule": lambda: self.env.ref("l10n_do_payroll.rule_do_sal")
            .with_user(officer)
            .write({"name": "Otro"}),
            "reverse": lambda: self.slip.with_user(officer)
            .with_context(l10n_do_reversal_reason="Prueba")
            .refund_sheet(),
            "exception": lambda: self.ana.version_id.with_user(officer).write(
                {"l10n_do_min_wage_exception": "Prueba"}
            ),
        }
        self._officer_manages_ventas()
        for name, attempt in attempts.items():
            with self.subTest(attempt=name):
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    attempt()

    def test_r92_officer_sees_the_payslips_of_the_rules(self):
        """R92: an officer sees their own payslips, those of employees without
        a department and those of departments they manage, and no other."""
        self._officer_manages_ventas()
        bruno = self.payslip(self.bruno, 2026, 3)
        Payslip = self.env["hr.payslip"].with_user(self.officer)
        self.assertIn(self.slip, Payslip.search([]))
        self.assertNotIn(bruno, Payslip.search([]))
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            bruno.with_user(self.officer).read(["number"])
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.env["ir.actions.report"].with_user(self.officer)._render_qweb_html(
                REPORT, bruno.ids
            )

    def test_r92_officer_runs_a_pay_run(self):
        """R92, test 44 (issue #293): OCA payroll opens pay runs to payroll
        managers only; the spec has the officer create and confirm one. The
        officer creates a run, sees in it only the payslips the record rules
        show, and confirms those; deleting a run stays with managers."""
        self._officer_manages_ventas()
        Run = self.env["hr.payslip.run"].with_user(self.officer)
        run = Run.create(
            {
                "name": "Nómina marzo 2026",
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        self.answer("D2", "ninguno", D(2026, 1, 1))
        carla = self.payslip(self.carla, 2026, 3, compute=False)
        bruno = self.payslip(self.bruno, 2026, 3, compute=False)
        (carla | bruno).payslip_run_id = run
        self.assertEqual(
            run.slip_ids._filtered_access("read"), carla, "only those it may see"
        )
        self.assertEqual((run.l10n_do_error_count, run.l10n_do_warning_count), (0, 0))
        self.assertEqual(Run.search([("id", "=", run.id)]), run)
        run.action_l10n_do_confirm()
        self.assertEqual(carla.state, "verify", "Carla's D-C5 stops her")
        self.assertEqual(bruno.state, "draft", "not the officer's to confirm")
        carla.contract_id.l10n_do_min_wage_exception = "Contrato de aprendizaje"
        run.action_l10n_do_confirm()
        self.assertEqual(carla.state, "done")
        self.assertEqual(bruno.state, "draft")
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            run.unlink()

    def test_r93_company_figures(self):
        """R93: a company's figures are visible only in that company."""
        other = self.env["res.company"].create(
            {
                "name": "Otra Empresa de Prueba",
                "country_id": self.env.ref("base.do").id,
                "currency_id": self.env.ref("base.DOP").id,
            }
        )
        self.env["account.journal"].create(
            {"name": "Banco", "code": "BNO", "type": "bank", "company_id": other.id}
        )
        self.officer.company_ids |= other
        srl = self.env["base.time.parameter.version"].search(
            [("code", "=", "DO_SRL_RATE"), ("company_id", "=", self.company.id)]
        )
        self.assertTrue(srl)
        Version = self.env["base.time.parameter.version"].with_user(self.officer)
        self.assertEqual(
            Version.with_context(allowed_company_ids=self.company.ids).search(
                [("id", "in", srl.ids)]
            ),
            srl,
        )
        self.assertFalse(
            Version.with_context(allowed_company_ids=other.ids).search(
                [("id", "in", srl.ids)]
            )
        )

    def test_r94_document_for_payroll_users(self):
        """R94: the payslip document and its email are for payroll officers
        and managers."""
        report = self.env.ref(REPORT)
        self.assertEqual(
            report.group_ids, self.env.ref("payroll.group_payroll_user")
        )
        template = self.env.ref("l10n_do_payroll.mail_template_volante_pago")
        self.assertEqual(template.model, "hr.payslip")
        self._officer_manages_ventas()
        action = self.slip.with_user(self.officer).action_l10n_do_send()
        self.assertEqual(action["context"]["default_template_id"], template.id)
        for user in (self.hr_user, self.accountant, self.ana_user):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.slip.with_user(user).action_l10n_do_send()


@tagged("post_install", "-at_install")
class TestByAddress(DoPrivacyMixin, DoPayrollData, HttpCase):
    """R91, R92, R94 by address: what a browser asks the server for."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls._users()
        cls._setup_people()
        cls._ana_user()
        cls.ana_user.password = "ana_ficticia"

    def setUp(self):
        super().setUp()
        self.ana_slip = self.payslip(self.ana, 2026, 3)
        self.bruno_slip = self.payslip(self.bruno, 2026, 3)

    def call(self, model, method, args, kwargs=None):
        return self.make_jsonrpc_request(
            f"/web/dataset/call_kw/{model}/{method}",
            {"model": model, "method": method, "args": args, "kwargs": kwargs or {}},
        )

    def test_employee_by_address(self):
        """Ana's user reaches no payslip, hers included (H11 will give her
        own): not by RPC, not by the document's address."""
        self.authenticate("ana_ficticia", "ana_ficticia")
        for slip in (self.ana_slip, self.bruno_slip):
            with self.subTest(slip=slip.employee_id.name):
                with (
                    mute_logger("odoo.http"),
                    self.assertRaises(JsonRpcException) as error,
                ):
                    self.call(
                        "hr.payslip",
                        "web_read",
                        [slip.ids],
                        {"specification": {"number": {}}},
                    )
                self.assertIn("AccessError", str(error.exception))
                with mute_logger("odoo.http"):
                    response = self.url_open(f"{REPORT_URL}/{slip.id}")
                self.assertNotEqual(response.status_code, 200)
                self.assertNotIn("Volante de pago", response.text)
                self.assertNotIn("52,967.35", response.text)
        with mute_logger("odoo.http"), self.assertRaises(JsonRpcException) as error:
            self.call("hr.payslip", "search_read", [[]], {"fields": ["number"]})
        self.assertIn("AccessError", str(error.exception))

    def test_officer_by_address(self):
        """The officer reads by address the payslips of Ventas, not Bruno's."""
        self._officer_manages_ventas()
        self.officer.password = "nomina_oficial"
        self.authenticate("nomina_oficial", "nomina_oficial")
        found = self.call("hr.payslip", "search_read", [[]], {"fields": ["id"]})
        ids = {row["id"] for row in found}
        self.assertIn(self.ana_slip.id, ids)
        self.assertNotIn(self.bruno_slip.id, ids)
        response = self.url_open(f"{REPORT_URL}/{self.ana_slip.id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Ana Ficticia", response.text)
        with mute_logger("odoo.http"):
            response = self.url_open(f"{REPORT_URL}/{self.bruno_slip.id}")
        self.assertNotEqual(response.status_code, 200)
        self.assertNotIn("Bruno Inventado", response.text)
