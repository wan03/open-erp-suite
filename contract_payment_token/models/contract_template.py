# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ContractTemplate(models.Model):
    _inherit = "contract.template"

    # R19: on the template model that contracts extend, so that OCA's template
    # onchange copies it to the contract.
    charge_automatically = fields.Boolean(
        help="Charge the contract's saved payment method when its scheduled "
        "invoicing issues an invoice.",
    )
