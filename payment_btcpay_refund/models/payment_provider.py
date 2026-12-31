# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import models


class PaymentProvider(models.Model):
    _inherit = "payment.provider"
