# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The company's Christmas structure (R20), the accounts of its pay items
(R31, Appendix B of specs/l10n_do_payroll_statutory_pay.md) and its default for
"pay one twelfth without the cap" (R24, R90)."""

from odoo import fields, models

# Appendix B: xml id of the rule -> (debit code, credit code) of the l10n_do
# chart. Net pay keeps l10n_do_payroll's account, 21010600, and the employee
# as partner.
ACCOUNTS = {
    "rule_do_nav": ("61010200", None),
    "rule_do_nav_extra": ("61010200", None),
    "rule_do_nav_grav": ("61010200", None),
}
MODULE = "l10n_do_payroll_christmas"


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_do_christmas_uncapped = fields.Boolean(
        string="Christmas salary: pay one twelfth without the cap",
        help="The default of new Christmas runs: when the cap of five minimum "
        "wages applies, pay the rest of one twelfth of the year's ordinary "
        "salary as additional Christmas salary.",
    )

    def l10n_do_payroll_christmas_structure(self):
        """The company's structure "Salario de Navidad RD": the shipped one,
        or a copy of it for this company, made when missing."""
        self.ensure_one()
        Structure = self.env["hr.payroll.structure"].sudo()
        structure = Structure.search(
            [
                ("company_id", "=", self.id),
                ("l10n_do_kind", "=", "offcycle"),
                ("l10n_do_payslip_kind", "=", "christmas"),
            ],
            order="id",
            limit=1,
        )
        if structure:
            return structure
        template = self.env.ref(f"{MODULE}.structure_christmas").sudo()
        structure = template.copy({"company_id": self.id, "code": template.code})
        self._l10n_do_payroll_ensure_sequence()
        return structure

    def _l10n_do_payroll_prepare(self):
        res = super()._l10n_do_payroll_prepare()
        for company in self:
            company.l10n_do_payroll_christmas_structure()
        return res

    def _l10n_do_payroll_map_accounts(self):
        """R31: the Christmas pay items debit 61010200 "Regalía Pascual"; an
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
