# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class PaymentLinkWizard(models.TransientModel):
    _inherit = "payment.link.wizard"

    def _prepare_query_params(self, related_document):
        """R94: the link of a deposit opens /payment/pay with the deposit and
        its access token."""
        if self.res_model != "rental.deposit":
            return super()._prepare_query_params(related_document)
        return related_document._rental_deposit_payment_query(self.amount)

    def _prepare_access_token(self):
        if self.res_model != "rental.deposit":
            return super()._prepare_access_token()
        return self.env["rental.deposit"].browse(self.res_id)._portal_ensure_token()
