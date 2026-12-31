# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError

POLICIES = [
    ("auto_post", "Invoice and post when the payment arrives"),
    ("auto_draft", "Create the invoice as a draft when the payment arrives"),
    ("manual", "Invoice later (payment on account)"),
]


class PaymentChargePolicyChange(models.Model):
    """R56: who chose the charge invoice policy, and when."""

    _name = "payment.charge.policy.change"
    _description = "Change of the charge invoice policy"
    _order = "change_date desc, id desc"

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True
    )
    old_value = fields.Selection(POLICIES, string="Before", readonly=True)
    new_value = fields.Selection(POLICIES, string="After", readonly=True)
    user_id = fields.Many2one("res.users", string="Chosen by", readonly=True)
    change_date = fields.Datetime(string="Date", readonly=True)

    def write(self, vals):
        if not self.env.su:
            raise AccessError(self.env._("The policy history cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_superuser(self):
        if not self.env.su:
            raise AccessError(self.env._("The policy history cannot be deleted."))
