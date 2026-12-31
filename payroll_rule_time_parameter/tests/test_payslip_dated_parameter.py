# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""A salary rule reads the version of a figure valid on the payslip's date
(specs/hr-payroll-survey.md §6 H2, §2.10 and R12; issue #239, part 1.3)."""

import ast
from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestPayslipDatedParameter(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Parameter = cls.env["base.time.parameter"]
        cls.payslip_model = cls.env["ir.model"]._get("hr.payslip")
        cls.company_a = cls.env["res.company"].create({"name": "Prueba Nómina SRL"})
        cls.company_b = cls.env["res.company"].create({"name": "Otra Prueba SRL"})
        cls.categ = cls.env["hr.salary.rule.category"].create(
            {"name": "Básico", "code": "BASIC", "company_id": False}
        )
        cls.rule = cls.env["hr.salary.rule"].create(
            {
                "name": "Tope de cotización",
                "code": "CAP",
                "sequence": 1,
                "company_id": False,
                "category_id": cls.categ.id,
                "condition_select": "none",
                "amount_select": "code",
                "amount_python_compute": 'result = payslip.rule_parameter("TEST_CAP")',
            }
        )
        # Structures need a company (19.0 payroll): one per company.
        cls.structures = {
            company: cls.env["hr.payroll.structure"].create(
                {
                    "name": "Estructura de prueba",
                    "code": f"TESTCAP{company.id}",
                    "company_id": company.id,
                    "rule_ids": [Command.link(cls.rule.id)],
                }
            )
            for company in (cls.company_a, cls.company_b)
        }
        # The figure changes on 2026-02-01; the values are made up.
        cls.cap = cls.Parameter.create(
            {
                "name": "Tope de prueba",
                "code": "TEST_CAP",
                "type": "float",
                "company_id": False,
                "model_id": cls.payslip_model.id,
                "version_ids": [
                    Command.create({"date_from": date(2025, 1, 1), "value": "1000.0"}),
                    Command.create({"date_from": date(2026, 2, 1), "value": "1200.0"}),
                ],
            }
        )
        cls.employee_a = cls._employee("Ana Ficticia Pérez", cls.company_a)
        cls.employee_b = cls._employee("Bruno Inventado Gómez", cls.company_b)

    @classmethod
    def _employee(cls, name, company):
        employee = (
            cls.env["hr.employee"]
            .with_company(company)
            .create({"name": name, "company_id": company.id})
        )
        employee.version_id.write(
            {
                "date_version": date(2025, 1, 1),
                "contract_date_start": date(2025, 1, 1),
                "wage": 60000.0,
                "struct_id": cls.structures[company].id,
            }
        )
        return employee

    def _payslip(self, employee, date_from, date_to=None):
        return (
            self.env["hr.payslip"]
            .with_company(employee.company_id)
            .create(
                {
                    "employee_id": employee.id,
                    "company_id": employee.company_id.id,
                    "contract_id": employee.version_id.id,
                    "struct_id": self.structures[employee.company_id].id,
                    "date_from": date_from,
                    "date_to": date_to or date_from,
                }
            )
        )

    def _line(self, payslip, code):
        return payslip.line_ids.filtered(lambda line: line.code == code).total

    def _cap(self, payslip):
        payslip.compute_sheet()
        return self._line(payslip, "CAP")

    def test_h2_payslip_day_before_of_after_change(self):
        """H2, R12: the payslip of the day before a change uses the old value;
        the day of the change and the day after use the new one."""
        self.assertEqual(self._cap(self._payslip(self.employee_a, "2026-01-31")), 1000)
        self.assertEqual(self._cap(self._payslip(self.employee_a, "2026-02-01")), 1200)
        self.assertEqual(self._cap(self._payslip(self.employee_a, "2026-02-02")), 1200)

    def test_h2_payslip_start_date_decides(self):
        """H2: a payslip whose period spans the change uses the value valid on
        its first day, and a new version leaves earlier payslips' value alone
        (survey acceptance test 10, the mechanism)."""
        january = self._payslip(self.employee_a, "2026-01-15", "2026-02-14")
        self.assertEqual(self._cap(january), 1000)
        self.cap.version_ids = [
            Command.create({"date_from": date(2027, 1, 1), "value": "1500.0"})
        ]
        self.assertEqual(self._cap(self._payslip(self.employee_a, "2027-03-01")), 1500)
        self.assertEqual(self._cap(self._payslip(self.employee_a, "2026-03-01")), 1200)

    def test_h2_payslip_company_value(self):
        """H2, several companies: each payslip uses its own company's value, even
        when the user's current company is another one; a company without its
        own value uses the shared one."""
        self.Parameter.create(
            {
                "code": "TEST_CAP",
                "type": "float",
                "company_id": self.company_b.id,
                "model_id": self.payslip_model.id,
                "version_ids": [
                    Command.create({"date_from": date(2026, 1, 1), "value": "900.0"})
                ],
            }
        )
        slip_a = self._payslip(self.employee_a, "2026-03-01")
        slip_b = self._payslip(self.employee_b, "2026-03-01")
        both = (slip_a | slip_b).with_context(
            allowed_company_ids=[self.company_a.id, self.company_b.id]
        )
        self.assertEqual(both.env.company, self.company_a)
        both.compute_sheet()
        self.assertEqual(
            slip_a.line_ids.filtered(lambda x: x.code == "CAP").total, 1200
        )
        self.assertEqual(slip_b.line_ids.filtered(lambda x: x.code == "CAP").total, 900)

    def test_h2_payslip_missing_parameter(self):
        """H2: a rule that reads a parameter with no value on the payslip's date
        stops the computation with an error naming the parameter, and writes no
        line with zero."""
        self.rule.amount_python_compute = 'result = payslip.rule_parameter("NO_SUCH")'
        payslip = self._payslip(self.employee_a, "2026-03-01")
        with self.assertRaisesRegex(UserError, "NO_SUCH"):
            payslip.compute_sheet()
        self.assertFalse(payslip.line_ids)
        self.rule.amount_python_compute = 'result = payslip.rule_parameter("TEST_CAP")'
        before_first = self._payslip(self.employee_a, "2024-12-31")
        self.employee_a.version_id.write(
            {"date_version": date(2024, 1, 1), "contract_date_start": date(2024, 1, 1)}
        )
        with self.assertRaisesRegex(UserError, "TEST_CAP"):
            before_first.compute_sheet()

    def test_h2_payroll_access_rights(self):
        """H2, access rights: a payroll officer computes payslips that read rule
        parameters but cannot change them; a payroll manager can; an internal
        user without HR rights cannot read them."""
        officer = new_test_user(
            self.env,
            login="nomina_oficial",
            groups="base.group_user,payroll.group_payroll_user",
            company_id=self.company_a.id,
            company_ids=[Command.set(self.company_a.ids)],
        )
        manager = new_test_user(
            self.env,
            login="nomina_gerente",
            groups="base.group_user,payroll.group_payroll_manager",
            company_id=self.company_a.id,
            company_ids=[Command.set(self.company_a.ids)],
        )
        plain = new_test_user(
            self.env,
            login="nomina_ninguno",
            groups="base.group_user",
            company_id=self.company_a.id,
            company_ids=[Command.set(self.company_a.ids)],
        )
        payslip = self._payslip(self.employee_a, "2026-03-01")
        payslip.with_user(officer).compute_sheet()
        self.assertEqual(
            payslip.line_ids.filtered(lambda x: x.code == "CAP").total, 1200
        )
        with self.assertRaises(AccessError):
            self.cap.with_user(officer).write({"name": "Cambio"})
        with self.assertRaises(AccessError):
            self.cap.version_ids[:1].with_user(officer).write({"value": "1.0"})
        with self.assertRaises(AccessError):
            self.cap.with_user(plain).read(["code"])
        self.cap.with_user(manager).version_ids = [
            Command.create({"date_from": date(2026, 7, 1), "value": "1300.0"})
        ]
        self.assertEqual(
            payslip.with_user(manager).rule_parameter(
                "TEST_CAP", date=date(2026, 7, 1)
            ),
            1300,
        )

    def test_h2_rule_parameters_menu(self):
        """H2: Payroll's Rule Parameters list shows payslip parameters and creates
        new ones for payslips."""
        action = self.env.ref("payroll_rule_time_parameter.base_time_parameter_action")
        menu = self.env.ref(
            "payroll_rule_time_parameter.menu_action_base_time_parameter"
        )
        self.assertEqual(menu.action, action)
        self.assertIn(self.cap, self.Parameter.search(ast.literal_eval(action.domain)))
