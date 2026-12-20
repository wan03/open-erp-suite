# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    shop_item_condition = fields.Selection(
        related="website_id.shop_item_condition", readonly=False
    )
    shop_images_loaded_first = fields.Integer(
        related="website_id.shop_images_loaded_first", readonly=False
    )
