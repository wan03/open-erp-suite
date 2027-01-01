# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import api, fields, models

from ..const import FILE_METHOD_CODES


class AccountPayment(models.Model):
    _inherit = "account.payment"

    # Odoo's point_of_sale looks a module up in this compute, which only
    # administrators may read: without this, an accountant could not open an order
    # with payments when the point of sale is installed.
    available_payment_method_line_ids = fields.Many2many(compute_sudo=True)

    @api.model
    def _get_method_codes_using_bank_account(self):
        """R18: payments of the bank file methods show the recipient's account."""
        res = super()._get_method_codes_using_bank_account()
        return res + [code for code in FILE_METHOD_CODES if code not in res]
