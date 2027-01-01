# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models

from .common import PAYROLL_TRANSACTION_TYPE


class AccountPaymentOrder(models.Model):
    _inherit = "account.payment.order"

    def _l10n_do_payroll_payslip(self, lines):
        """R49: the payslip whose identity document identifies a payment: the
        latest by period of the lines it pays."""
        slips = lines.sudo().payroll_payslip_id
        return slips.sorted(lambda slip: (slip.date_to, slip.date_from, slip.id))[-1:]

    def _l10n_do_line_identification(self, line):
        """R49: the identity document stored on the line's payslip
        (l10n_do_payroll R98), not the partner's tax ID."""
        if not self.payroll_order:
            return super()._l10n_do_line_identification(line)
        return self._l10n_do_payroll_payslip(line).l10n_do_id_number or ""

    def _l10n_do_payment_identification(self, payment):
        """R49: for a payment grouping several payslips, the latest one's."""
        if not self.payroll_order:
            return super()._l10n_do_payment_identification(payment)
        slip = self._l10n_do_payroll_payslip(payment.sudo().payment_line_ids)
        return slip.l10n_do_id_number or ""

    def _l10n_do_payment_contact(self, payment):
        """R50: the employee's work email and work mobile when the company
        chose so; otherwise nothing."""
        if not self.payroll_order:
            return super()._l10n_do_payment_contact(payment)
        if self.company_id.l10n_do_payroll_bank_contact != "work":
            return "", ""
        slip = self._l10n_do_payroll_payslip(payment.sudo().payment_line_ids)
        employee = slip.employee_id.sudo()
        return employee.work_email or "", employee.mobile_phone or ""

    def _l10n_do_banesco_transaction_type(self):
        """R48: payroll orders always write PN; supplier orders keep the method
        line's type."""
        if self.payroll_order:
            return PAYROLL_TRANSACTION_TYPE
        return super()._l10n_do_banesco_transaction_type()
