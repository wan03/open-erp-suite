from odoo import fields, models

from ..const import EXPENSE_TYPES
from .res_partner import check_manager_fields


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # R23
    l10n_do_dgii_expense_type = fields.Selection(
        EXPENSE_TYPES,
        string="DGII expense type",
        help="Default 606 expense type of bill lines with this product.",
    )

    def write(self, vals):
        check_manager_fields(self, vals, ["l10n_do_dgii_expense_type"])
        return super().write(vals)


class ProductCategory(models.Model):
    _inherit = "product.category"

    # R23
    l10n_do_dgii_expense_type = fields.Selection(
        EXPENSE_TYPES,
        string="DGII expense type",
        help="Default 606 expense type of bill lines with products of this category "
        "or of its subcategories.",
    )

    def write(self, vals):
        check_manager_fields(self, vals, ["l10n_do_dgii_expense_type"])
        return super().write(vals)

    def _l10n_do_dgii_expense_type(self):
        """R23: the category's type, else the nearest parent's."""
        self.ensure_one()
        category = self
        while category:
            if category.l10n_do_dgii_expense_type:
                return category.l10n_do_dgii_expense_type
            category = category.parent_id
        return False
