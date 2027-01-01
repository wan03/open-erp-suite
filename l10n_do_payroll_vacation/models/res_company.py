# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R83 and Appendix B of specs/l10n_do_payroll_statutory_pay.md: the vacation
payout of a settlement debits 61010400, as the vacation pay does."""

from odoo import models

# Appendix B: xml id of the rule -> (debit code, credit code) of the l10n_do
# chart.
ACCOUNTS = {
    "rule_do_vac_nod": ("61010400", None),
}
MODULE = "l10n_do_payroll_vacation"


class ResCompany(models.Model):
    _inherit = "res.company"

    def _l10n_do_payroll_map_accounts(self):
        """R83: ``DO_VAC_NOD`` debits 61010400 "Vacaciones"; an account the
        company chose stays."""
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
