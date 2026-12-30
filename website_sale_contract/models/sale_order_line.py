# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    def _website_contract_recurrence_lines(self):
        """R39: the recurrence text under the product name in the cart and on the
        checkout summary."""
        self.ensure_one()
        if not self.product_id.is_contract:
            return []
        return (
            self.product_id.product_tmpl_id.with_company(self.order_id.company_id)
            .sudo()
            .with_context(lang=self.env.lang)
            ._website_contract_recurrence_lines()
        )
