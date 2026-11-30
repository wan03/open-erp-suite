from odoo import fields, models

from ..const import ADJUSTMENT_KINDS


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # R77a, R104 (b)
    l10n_do_ecf_adjustment_kind = fields.Selection(
        selection=ADJUSTMENT_KINDS,
        string="e-CF adjustment",
        default="none",
        help="Lines with this product are written in the e-CF as a discount or a "
        "surcharge on the whole document (DescuentosORecargos), not as items.",
    )
