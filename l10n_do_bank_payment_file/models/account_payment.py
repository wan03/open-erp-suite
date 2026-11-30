# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import api, models

from ..const import FILE_METHOD_CODES


class AccountPayment(models.Model):
    _inherit = "account.payment"

    @api.model
    def _get_method_codes_using_bank_account(self):
        """R18: payments of the bank file methods show the recipient's account."""
        res = super()._get_method_codes_using_bank_account()
        return res + [code for code in FILE_METHOD_CODES if code not in res]
