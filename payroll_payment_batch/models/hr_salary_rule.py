# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class HrSalaryRule(models.Model):
    _inherit = "hr.salary.rule"

    is_net_pay = fields.Boolean(
        string="Net pay to the employee",
        help="The result of this rule is what the employee receives. A payslip "
        "can be paid by bank only when exactly one of its lines with an amount "
        "comes from a rule with this flag.",
    )
    net_pay_warning = fields.Char(compute="_compute_net_pay_warning")

    @api.depends_context("company")
    @api.depends("is_net_pay", "account_credit", "account_credit.reconcile")
    def _compute_net_pay_warning(self):
        """R6: the credit account of the net-pay rule must be reconcilable."""
        for rule in self:
            account = rule.account_credit
            if rule.is_net_pay and account and not account.reconcile:
                rule.net_pay_warning = self.env._(
                    "The credit account %(account)s does not allow reconciliation: "
                    "payslips of this rule cannot be paid by bank.",
                    account=account.display_name,
                )
            else:
                rule.net_pay_warning = False
