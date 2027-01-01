# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R66-R68 of specs/l10n_do_payroll_filings.md: the pay item of profit
sharing and its INFOTEP withholding on every Dominican payslip, and the
payslips of the structure kind "bonus", which pay it to people who no longer
work for the company."""

import calendar

from odoo import fields, models
from odoo.exceptions import UserError

from .bonus import BonusWithholding

BONUS = "DO_BONIF"
BONUS_KIND = ("bonus", "Profit sharing payment")
ITEMS = (
    "l10n_do_payroll_profit_sharing.rule_do_bonif",
    "l10n_do_payroll_profit_sharing.rule_do_infotep_bonif",
)


class HrPayrollStructure(models.Model):
    _inherit = "hr.payroll.structure"

    l10n_do_kind = fields.Selection(
        selection_add=[BONUS_KIND], ondelete={"bonus": "set null"}
    )


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    l10n_do_structure_kind = fields.Selection(selection_add=[BONUS_KIND])
    l10n_do_profit_sharing_line_ids = fields.One2many(
        "l10n_do.payroll.profit.sharing.line",
        "payslip_id",
        string="Profit sharing paid",
        readonly=True,
    )

    def _l10n_do_bonus(self):
        """Whether the payslip pays profit sharing to someone who left (R68)."""
        self.ensure_one()
        return bool(self.struct_id) and self.struct_id._l10n_do_kind() == "bonus"

    def _l10n_do_set_profit_sharing(self, amount):
        """R66: the share as the payslip's input ``DO_BONIF``."""
        self.ensure_one()
        line = self.input_line_ids.filtered(lambda i: i.code == BONUS)[:1]
        if line:
            line.amount = amount
            return
        rule = self.env.ref("l10n_do_payroll_profit_sharing.rule_do_bonif")
        self.input_line_ids.create(
            {
                "payslip_id": self.id,
                "code": BONUS,
                "name": rule.with_context(lang=self.employee_id.lang).name,
                "contract_id": self.contract_id.id,
                "amount": amount,
            }
        )

    def _get_salary_rules(self):
        """R67: every Dominican payslip computes ``DO_BONIF`` and
        ``DO_INFOTEP_BONIF``; each has a line only when there is something to
        pay or withhold. They are added here rather than to the payroll's
        structures, so that their rules stay those of the payroll (H3 R54)
        and the structures companies already copied compute them too."""
        rules = super()._get_salary_rules()
        if not rules or not self._l10n_do_applies():
            return rules
        items = self.env["hr.salary.rule"]
        for xmlid in ITEMS:
            items |= self.env.ref(xmlid, raise_if_not_found=False) or items
        missing = items.sudo() - rules
        if not missing:
            return rules
        return (rules | missing).sorted("sequence")

    def _get_baselocaldict(self, contracts):
        localdict = super()._get_baselocaldict(contracts)
        computation = localdict.get("do")
        if computation is not None:
            localdict["do_bonif"] = BonusWithholding(computation)
        return localdict

    def _get_employee_contracts(self):
        """R66, R68: a profit sharing payment to someone who left is computed
        on their last indefinite version, the payslip's."""
        contracts = self.env["hr.version"]
        for payslip in self:
            if payslip._l10n_do_applies() and payslip._l10n_do_bonus():
                if payslip.contract_id:
                    contracts |= payslip.contract_id
                continue
            contracts |= super(HrPayslip, payslip)._get_employee_contracts()
        return contracts

    def _l10n_do_check_period(self):
        """R68: a payment of profit sharing covers one calendar month."""
        self.ensure_one()
        if not self._l10n_do_bonus():
            return super()._l10n_do_check_period()
        start, end = self.date_from, self.date_to
        last = calendar.monthrange(start.year, start.month)[1]
        if start.day != 1 or end != start.replace(day=last):
            raise UserError(
                self.env._(
                    "A payment of profit sharing covers one calendar month, from "
                    "its first day to its last."
                )
            )

    def action_payslip_done(self):
        """R66: a run is paid once every payslip it made is confirmed."""
        res = super().action_payslip_done()
        self.sudo().l10n_do_profit_sharing_line_ids.run_id._l10n_do_check_paid()
        return res
