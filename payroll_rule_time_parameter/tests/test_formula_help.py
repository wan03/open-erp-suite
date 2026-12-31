from odoo.tests.common import TransactionCase


class TestFormulaHelp(TransactionCase):
    def test_rule_parameter_is_documented(self):
        """The helper of this module shows in the Help page of a salary rule.

        19.0 payroll has no formula help hook (18.0's ``formula_help``): the help
        is a section of the Help page of the salary rule form."""
        arch = self.env["hr.salary.rule"].get_view(
            self.env.ref("payroll.hr_salary_rule_view_form").id, "form"
        )["arch"]
        self.assertIn("Rule parameters</h3>", arch)
        self.assertIn("payslip.rule_parameter(", arch)
