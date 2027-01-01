# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class RentalDepositSettleWizard(models.TransientModel):
    _inherit = "rental.deposit.settle.wizard"

    l10n_do_ecf_late_message = fields.Char(
        string="Deposit invoice older than 30 days",
        compute="_compute_l10n_do_ecf_late_message",
    )

    @api.depends("deposit_id", "date")
    def _compute_l10n_do_ecf_late_message(self):
        """R124: shown before confirming a settlement more than 30 days after
        a deposit invoice that carries ITBIS."""
        for wizard in self:
            wizard.l10n_do_ecf_late_message = (
                wizard.deposit_id._l10n_do_ecf_rental_late_message(wizard.date)
                if wizard.deposit_id and wizard.date
                else False
            )
