# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R68, R69 of specs/l10n_do_payroll_filings.md: each company's structure
«Pago de participación RD», and the accounts of the profit sharing items in
its chart."""

from odoo import models

BONUS_TEMPLATE = "l10n_do_payroll_profit_sharing.structure_bonus"
# R69: xml id of the rule -> (debit code, credit code) of the l10n_do chart.
ACCOUNTS = {
    "rule_do_bonif": ("61010800", None),
    "rule_do_infotep_bonif": (None, "21030404"),
}


class ResCompany(models.Model):
    _inherit = "res.company"

    def l10n_do_payroll_structure(self, kind="monthly"):
        """R68: the company's structure «Pago de participación RD», a copy of
        the shipped one made when missing, as the payroll does for its own
        structures (H3 R6)."""
        if kind != "bonus":
            return super().l10n_do_payroll_structure(kind)
        self.ensure_one()
        Structure = self.env["hr.payroll.structure"].sudo()
        structure = Structure.search(
            [("company_id", "=", self.id), ("l10n_do_kind", "=", kind)],
            order="id",
            limit=1,
        )
        if structure:
            return structure
        template = self.env.ref(BONUS_TEMPLATE).sudo()
        structure = template.copy({"company_id": self.id, "code": template.code})
        self._l10n_do_payroll_ensure_sequence()
        return structure

    def _l10n_do_payroll_prepare(self):
        res = super()._l10n_do_payroll_prepare()
        for company in self:
            company.l10n_do_payroll_structure("bonus")
        return res

    def _l10n_do_payroll_map_accounts(self):
        """R69: the accounts of DO_BONIF and DO_INFOTEP_BONIF, found by their
        code in the company's chart; an account the company chose stays."""
        missing = super()._l10n_do_payroll_map_accounts()
        for xmlid, codes in ACCOUNTS.items():
            rule = self.env.ref(
                f"l10n_do_payroll_profit_sharing.{xmlid}", raise_if_not_found=False
            )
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
