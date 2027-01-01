# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The pay items of the hours sheets in the Dominican structures (R12 and
Appendix B of specs/l10n_do_payroll_statutory_pay.md; H3 R101)."""

from odoo import api, models

# Appendix B: xml id of the rule -> (debit code, credit code) of the l10n_do
# chart.
ACCOUNTS = {
    "rule_do_hex35": ("61011300", None),
    "rule_do_hex100": ("61011300", None),
    "rule_do_noct": ("61011300", None),
    "rule_do_noct_hex": ("61011300", None),
    "rule_do_feriado": ("61011300", None),
    "rule_do_descanso": ("61011300", None),
}
MODULE = "l10n_do_payroll_overtime"


class HrPayrollStructure(models.Model):
    _inherit = "hr.payroll.structure"

    @api.model
    def _l10n_do_overtime_link_rules(self):
        """H3 R101: every Dominican structure, the shipped ones and each
        company's copy, accepts the hours items. Runs on install and update."""
        rules = self.env["hr.salary.rule"]
        for xmlid in ACCOUNTS:
            rules |= self.env.ref(f"{MODULE}.{xmlid}")
        structures = (
            self.sudo()
            .with_context(active_test=False)
            .search([("l10n_do_kind", "!=", False)])
        )
        for structure in structures:
            missing = rules - structure.rule_ids
            if missing:
                structure.rule_ids = [(4, rule.id) for rule in missing]


class ResCompany(models.Model):
    _inherit = "res.company"

    def _l10n_do_payroll_map_accounts(self):
        """Appendix B: the hours items debit 61011300 "Horas Extras" of the
        company's chart, unless the company chose another account."""
        missing = super()._l10n_do_payroll_map_accounts()
        for xmlid, codes in ACCOUNTS.items():
            rule = self.env.ref(f"{MODULE}.{xmlid}", raise_if_not_found=False)
            if not rule:
                continue
            rule = rule.sudo().with_company(self)
            for field, code in zip(
                ("account_debit", "account_credit"), codes, strict=False
            ):
                if not code or rule[field]:
                    continue
                account = self._l10n_do_payroll_account(code)
                if account:
                    rule[field] = account
                else:
                    missing.setdefault(rule, []).append(code)
        return missing
