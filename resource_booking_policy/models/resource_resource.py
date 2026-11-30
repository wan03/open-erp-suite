# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models


class ResourceResource(models.Model):
    _inherit = "resource.resource"

    booking_lock_seq = fields.Integer(default=0, copy=False, readonly=True)
