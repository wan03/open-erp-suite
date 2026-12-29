# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models

from odoo.addons.payment import utils as payment_utils


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    @api.model
    def _website_contract_order(self, sale_order_id=None, **kwargs):
        """The shop order of the payment context whose payment method must be
        saved (R42), or an empty recordset."""
        if not sale_order_id:
            return self.env["sale.order"]
        order = self.env["sale.order"].sudo().browse(int(sale_order_id)).exists()
        if order and order._website_contract_requires_token():
            return order
        return self.env["sale.order"]

    @api.model
    def _is_tokenization_required(self, **kwargs):
        """R42: saving the payment method is compulsory for a cart with a
        contract product whose template charges automatically. Community then
        offers only providers that allow tokenization and hides the "save my
        payment details" choice."""
        if self._website_contract_order(**kwargs):
            return True
        return super()._is_tokenization_required(**kwargs)

    @api.model
    def _get_compatible_providers(self, *args, report=None, **kwargs):
        """R42: a provider that captures payments manually is not offered either,
        since the contract could not charge its tokens (R20)."""
        providers = super()._get_compatible_providers(*args, report=report, **kwargs)
        if self._website_contract_order(**kwargs):
            unfiltered_providers = providers
            providers = providers.filtered(
                lambda provider: not provider.capture_manually
            )
            payment_utils.add_to_report(
                report,
                unfiltered_providers - providers,
                available=False,
                reason=self.env._(
                    "captures payments manually, which a contract's automatic "
                    "charges cannot use"
                ),
            )
        return providers
