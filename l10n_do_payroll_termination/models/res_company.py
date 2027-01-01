# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The company's settlement structure (R80) and the accounts of the
termination pay items (R83, Appendix B of
specs/l10n_do_payroll_statutory_pay.md)."""

from odoo import models

# Appendix B: xml id of the rule -> (debit code, credit code) of the l10n_do
# chart. Net pay keeps l10n_do_payroll's account, 21010600.
ACCOUNTS = {
    "rule_do_preav": ("61011100", None),
    "rule_do_ces": ("61011100", None),
    "rule_do_asist": ("61010700", None),
    "rule_do_atraso": ("61010700", None),
    "rule_do_term_extra": ("61010800", None),
    # A placeholder the company reviews, as H3's salary advance.
    "rule_do_preav_trab": (None, "61011100"),
}
# The code of the structure "Liquidación RD" (data/salary_rules.xml), which
# the company's copy keeps.
SETTLEMENT_CODE = "DO_LIQUIDACION"
PLACEHOLDER_RULE = "rule_do_preav_trab"
PLACEHOLDER = "61011100"
MODULE = "l10n_do_payroll_termination"


class ResCompany(models.Model):
    _inherit = "res.company"

    def l10n_do_payroll_settlement_structure(self):
        """The company's structure "Liquidación RD": the shipped one, or a copy
        of it for this company, made when missing."""
        self.ensure_one()
        Structure = self.env["hr.payroll.structure"].sudo()
        structure = Structure.search(
            [
                ("company_id", "=", self.id),
                ("l10n_do_kind", "=", "offcycle"),
                ("l10n_do_payslip_kind", "=", "settlement"),
                ("code", "=", SETTLEMENT_CODE),
            ],
            order="id",
            limit=1,
        )
        if structure:
            return structure
        template = self.env.ref(f"{MODULE}.structure_settlement").sudo()
        structure = template.copy({"company_id": self.id})
        # OCA's copy marks the code as a copy; the company's structure keeps it.
        structure.code = template.code
        self._l10n_do_payroll_ensure_sequence()
        return structure

    def _l10n_do_payroll_prepare(self):
        res = super()._l10n_do_payroll_prepare()
        for company in self:
            company.l10n_do_payroll_settlement_structure()
        return res

    def _l10n_do_payroll_map_accounts(self):
        """R83: the termination pay items take the accounts of Appendix B; an
        account the company chose stays."""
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

    def _l10n_do_payroll_accounts_to_review(self):
        """Appendix B: the credit account of the deduction for notice not
        given is a placeholder, flagged until the company changes it."""
        messages = super()._l10n_do_payroll_accounts_to_review()
        rule = self.env.ref(f"{MODULE}.{PLACEHOLDER_RULE}", raise_if_not_found=False)
        if not rule:
            return messages
        account = rule.sudo().with_company(self).account_credit
        if account and account.code != PLACEHOLDER:
            return messages
        return messages + [
            self.env._(
                "%(rule)s (%(code)s): the credit account is the placeholder "
                "%(account)s; use the account where the company books it.",
                rule=rule.name,
                code=rule.code,
                account=PLACEHOLDER,
            )
        ]
