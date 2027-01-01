# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ContractTemplate(models.Model):
    _inherit = "contract.template"

    # R120: on the template model that contracts extend, as
    # contract_payment_token does for charge_automatically.
    charge_by_link = fields.Boolean(
        string="Send a payment link with each invoice",
        help="Email the customer a link to pay each invoice online, instead of "
        "charging a saved payment method. For payment methods that cannot be "
        "saved.",
    )

    @api.constrains("charge_by_link", "charge_automatically")
    def _check_charge_by_link(self):
        for record in self:
            if record.charge_by_link and record.charge_automatically:
                raise ValidationError(
                    self.env._(
                        "Choose either charging the saved payment method or "
                        "sending a payment link, not both."
                    )
                )
