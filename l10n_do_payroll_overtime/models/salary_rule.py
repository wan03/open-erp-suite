# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The accounts of the pay items of the hours sheets (R12 and Appendix B of
specs/l10n_do_payroll_statutory_pay.md), and the company's shift gap (R39,
R44)."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError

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


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_do_shift_gap_hours = fields.Float(
        string="Longest break within a shift (hours)",
        default=2.0,
        digits=(16, 2),
        help="Two worked intervals of the same day separated by less than this "
        "are one shift for the night increase. This is the company's own rule, "
        "not a number of the law.",
    )

    @api.constrains("l10n_do_shift_gap_hours")
    def _check_l10n_do_shift_gap_hours(self):
        for company in self:
            if company.l10n_do_shift_gap_hours < 0:
                raise ValidationError(
                    self.env._("The longest break within a shift cannot be negative.")
                )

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
