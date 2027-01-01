# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models

from .common import DP1, INDIVIDUAL


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    def _l10n_do_payroll_payment_applies(self):
        """Section G applies to the Dominican payslips of a Dominican company."""
        self.ensure_one()
        return bool(
            self._l10n_do_applies() and self.company_id._l10n_do_payroll_is_dominican()
        )

    def _l10n_do_dp1_option(self, date):
        """R46: the option of DP1 the company chose, in force on ``date``."""
        self.ensure_one()
        decision = (
            self.env["l10n_do.payroll.decision"]
            .sudo()
            .search([("code", "=", DP1)], limit=1)
        )
        if not decision:
            return False
        return decision._answer_in_force(date, self.company_id).option_id.code

    def _l10n_do_skip_text(self, text):
        """A skip reason after "number (employee): ", as payroll_payment_batch
        writes its own."""
        self.ensure_one()
        return f"{self.number or self.name} ({self.employee_id.name}): {text}"

    def _payroll_account_reason(self, account):
        """R51, DO-S2: a salary account without a Dominican account type."""
        reason = super()._payroll_account_reason(account)
        if reason or not self._l10n_do_payroll_payment_applies():
            return reason
        if not account.l10n_do_account_type:
            return "DO-S2", self._l10n_do_skip_text(
                self.env._(
                    "account %(account)s has no Dominican account type (savings or "
                    "current).",
                    account=account.acc_number,
                )
            )
        return None

    def _payroll_plan(self, journal, date):
        """R47, DO-S1: with DP1 answered “each employee accepts”, an employee
        paid by bank needs an acceptance dated on or before the execution
        date."""
        code, result = super()._payroll_plan(journal, date)
        if code or not self._l10n_do_payroll_payment_applies():
            return code, result
        if self._l10n_do_dp1_option(date) == INDIVIDUAL:
            accepted = self.employee_id.sudo().l10n_do_transfer_accepted_date
            if not accepted or accepted > date:
                return "DO-S1", self._l10n_do_skip_text(
                    self.env._(
                        "there is no record that the employee accepted being paid "
                        "by transfer (decision DP1)."
                    )
                )
        return code, result

    def _l10n_do_link_run_net_pay(self):
        """R8 with l10n_do_payroll's one entry per pay run (its R86): the entry
        keeps one net-pay line per employee; link it to the employee's payslip.
        When the entry holds two payslips of the same employee, or the line's
        amount is not the payslip's net pay, nothing is linked and the payslips
        are skipped with P-S9, never matched by amount."""
        for move in self.sudo().move_id:
            slips = self.sudo().filtered(lambda slip, move=move: slip.move_id == move)
            for slip in slips:
                rule_lines = slip._net_pay_rule_lines()
                contact = slip.employee_id.work_contact_id
                same_employee = slips.filtered(
                    lambda other, contact=contact: other.employee_id.work_contact_id
                    == contact
                )
                if len(rule_lines) != 1 or not contact or len(same_employee) != 1:
                    continue
                account = rule_lines.salary_rule_id.with_company(
                    slip.company_id
                ).account_credit
                items = move.line_ids.filtered(
                    lambda line, account=account, contact=contact: (
                        line.account_id == account
                        and line.partner_id == contact
                        and not line.payroll_payslip_id
                    )
                )
                currency = slip.company_id.currency_id
                if (
                    len(items) == 1
                    and not currency.compare_amounts(
                        items.credit - items.debit, rule_lines.total
                    )
                ):
                    items.payroll_payslip_id = slip
