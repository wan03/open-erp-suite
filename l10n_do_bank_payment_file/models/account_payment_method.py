# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import api, models

from ..const import FILE_METHOD_CODES


class AccountPaymentMethod(models.Model):
    _inherit = "account.payment.method"

    @api.model
    def _get_payment_method_information(self):
        """R16: the bank file methods can be added to any bank journal."""
        res = super()._get_payment_method_information()
        for code in FILE_METHOD_CODES:
            res[code] = {"mode": "multi", "type": ("bank",)}
        return res
