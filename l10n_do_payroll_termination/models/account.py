# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R70, R76: a termination becomes "paid" when the net pay of its settlement is
reconciled with a payment, whatever made the payment (a bank statement, a
register payment, or a payment batch of another module): the record then
counts the late days after the date used."""

from odoo import api, models


class AccountPartialReconcile(models.Model):
    _inherit = "account.partial.reconcile"

    def _l10n_do_terminations(self):
        moves = (self.debit_move_id | self.credit_move_id).move_id
        payslips = self.env["hr.payslip"]._l10n_do_from_moves(moves)
        return payslips.l10n_do_termination_id

    @api.model_create_multi
    def create(self, vals_list):
        partials = super().create(vals_list)
        partials.sudo()._l10n_do_terminations()._l10n_do_sync_settlement()
        return partials

    def unlink(self):
        terminations = self.sudo()._l10n_do_terminations()
        res = super().unlink()
        terminations.exists()._l10n_do_sync_settlement()
        return res
