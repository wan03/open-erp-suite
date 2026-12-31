# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models

SECRET_FIELDS = ("btcpay_api_key", "btcpay_webhook_secret")


class PaymentBtcpayAudit(models.Model):
    """Change log of the BTCPay providers (R68). Rows are written by the
    system only; nobody but the superuser edits or deletes them."""

    _name = "payment.btcpay.audit"
    _description = "BTCPay change log"
    _order = "changed_at desc, id desc"

    provider_id = fields.Many2one(
        "payment.provider",
        string="Provider",
        required=True,
        ondelete="cascade",
        index=True,
    )
    user_id = fields.Many2one("res.users", string="User", required=True)
    changed_at = fields.Datetime(string="Changed on", required=True)
    field_id = fields.Many2one("ir.model.fields", string="Field", ondelete="set null")
    field_label = fields.Char(related="field_id.field_description", string="Setting")
    coin_id = fields.Many2one("payment.method", string="Coin")
    is_secret = fields.Boolean(string="Secret")
    stored_old_value = fields.Char(string="Old value (stored)")
    stored_new_value = fields.Char(string="New value (stored)")
    old_value = fields.Char(string="Old value", compute="_compute_values")
    new_value = fields.Char(string="New value", compute="_compute_values")

    @api.depends("is_secret", "stored_old_value", "stored_new_value")
    def _compute_values(self):
        for row in self:
            if row.is_secret:
                row.old_value = row.new_value = self.env._("(changed)")
            else:
                row.old_value = row.stored_old_value or ""
                row.new_value = row.stored_new_value or ""

    @api.model
    def _log(self, provider, model, fname, old, new, coin=None):
        secret = fname in SECRET_FIELDS
        return self.sudo().create(
            {
                "provider_id": provider.id,
                "user_id": self.env.uid,
                "changed_at": fields.Datetime.now(),
                "field_id": self.env["ir.model.fields"]._get(model, fname).id,
                "coin_id": coin.id if coin else False,
                "is_secret": secret,
                "stored_old_value": False if secret else old,
                "stored_new_value": False if secret else new,
            }
        )
