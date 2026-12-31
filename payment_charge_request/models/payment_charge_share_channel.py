# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class PaymentChargeShareChannel(models.Model):
    """R52: the channels a charge was shared by (link, email, WhatsApp)."""

    _name = "payment.charge.share.channel"
    _description = "Charge sharing channel"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)

    _code_unique = models.Constraint("UNIQUE(code)", "The channel code must be unique.")
