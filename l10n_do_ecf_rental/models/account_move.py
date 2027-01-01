# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

from .rental_deposit import SETTLEMENT


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.model_create_multi
    def create(self, vals_list):
        # EXTENDS account (R97, R120, R123 here): the credit note of a lower
        # required deposit credits the deposit invoice, so that its e-CF 34
        # references it, as a reversal would.
        for vals in vals_list:
            if (
                vals.get("rental_deposit_role") == "decrease"
                and vals.get("rental_deposit_id")
                and not vals.get("reversed_entry_id")
            ):
                deposit = self.env["rental.deposit"].browse(vals["rental_deposit_id"])
                invoice = deposit.sudo()._l10n_do_ecf_rental_settled_invoice()
                if invoice and invoice.company_id._l10n_do_ecf_is_active():
                    vals["reversed_entry_id"] = invoice.id
        return super().create(vals_list)

    def _reverse_moves(self, default_values_list=None, cancel=False):
        # EXTENDS l10n_do_ecf (R103.1, R123 here): the settlement credit note
        # does not copy the invoice's document type; l10n_do_ecf gives it the
        # credit note's (34), as Community's reversal wizard does.
        if self.env.context.get(SETTLEMENT):
            default_values_list = [
                dict(values, l10n_latam_document_type_id=False)
                for values in (default_values_list or [{} for _move in self])
            ]
        return super()._reverse_moves(default_values_list, cancel=cancel)

    def _l10n_do_ecf_prepare_late_credit_note(self):
        # EXTENDS l10n_do_ecf (its R124): while a deposit settlement reverses
        # the deposit invoice, the ITBIS stays until the credit note's total
        # is the amount held; the settlement then calls this again (R124
        # here, rental_deposit R103.1).
        if self.env.context.get(SETTLEMENT):
            return None
        return super()._l10n_do_ecf_prepare_late_credit_note()
