from odoo import models
from odoo.exceptions import UserError

GOODS_PRODUCT_XMLID = "l10n_do_ecf_receiver.product_goods_received"


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def write(self, vals):
        # R66: the goods product of received e-CF is kept active.
        if "active" in vals and not vals["active"]:
            goods = self.env.ref(GOODS_PRODUCT_XMLID, raise_if_not_found=False)
            if goods and goods.product_tmpl_id in self:
                raise UserError(
                    self.env._(
                        "%s is used on the goods lines of received e-CF and stays "
                        "active.",
                        goods.display_name,
                    )
                )
        return super().write(vals)
