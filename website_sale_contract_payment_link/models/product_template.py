# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def _website_contract_charges_by_link(self):
        """Whether the contract of this product, in the current company, is
        paid by a link sent with each invoice (R120)."""
        self.ensure_one()
        return bool(
            self.is_contract
            and self.sudo()._website_contract_template().charge_by_link
        )

    def _website_contract_recurrence_lines(self):
        """R134: the product page, the cart line and the checkout summary of a
        link-paid contract product say how later periods are paid."""
        lines = super()._website_contract_recurrence_lines()
        if lines and self._website_contract_charges_by_link():
            lines.append(
                self.env._(
                    "You will pay each period with a link that we will email to you."
                )
            )
        return lines
