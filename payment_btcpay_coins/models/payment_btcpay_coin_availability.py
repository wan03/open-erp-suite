# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models

COUNTER_PLACES = ("pos", "self_order")
AUDITED_ROW_FIELDS = ("place_ids", "minimum_amount", "maximum_amount", "sequence")


class PaymentBtcpayCoinAvailability(models.Model):
    """One row per BTCPay provider and coin: where the coin is offered and for
    which amounts (R3, R11, R12, R6, R18)."""

    _name = "payment.btcpay.coin.availability"
    _description = "Crypto coin availability"
    _order = "sequence, payment_method_sequence, id"

    provider_id = fields.Many2one(
        "payment.provider",
        string="Provider",
        required=True,
        ondelete="cascade",
        index=True,
    )
    payment_method_id = fields.Many2one(
        "payment.method",
        string="Coin",
        required=True,
        ondelete="cascade",
        domain=[("is_btcpay_coin", "=", True)],
    )
    payment_method_sequence = fields.Integer(
        related="payment_method_id.sequence", store=True, string="Coin sequence"
    )
    company_id = fields.Many2one(related="provider_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id", string="Currency")
    place_ids = fields.Many2many("payment.btcpay.place", string="Places")
    minimum_amount = fields.Monetary(
        string="Minimum", help="In the company currency. Empty means no minimum."
    )
    maximum_amount = fields.Monetary(
        string="Maximum", help="In the company currency. Empty means no maximum."
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    is_active_in_store = fields.Boolean(
        string="Active in BTCPay", compute="_compute_is_active_in_store"
    )
    rate = fields.Float(string="Exchange rate", compute="_compute_rate", digits=(16, 8))
    refund_route = fields.Selection(related="payment_method_id.btcpay_refund_route")

    _provider_coin_unique = models.Constraint(
        "UNIQUE(provider_id, payment_method_id)",
        "A coin has one availability row per provider.",
    )

    @api.depends("payment_method_id", "provider_id.btcpay_store_method_codes")
    def _compute_is_active_in_store(self):
        for row in self:
            codes = row.provider_id._btcpay_snapshot_codes()
            row.is_active_in_store = bool(
                set(row.payment_method_id._btcpay_method_code_list()) & codes
            )

    def _compute_rate(self):
        for row in self:
            info = None
            if row.provider_id and row.payment_method_id.btcpay_crypto_code:
                info = row.provider_id.sudo()._btcpay_rate_info(
                    row.payment_method_id.btcpay_crypto_code,
                    row.provider_id.company_id.currency_id.name,
                )
            row.rate = (info or {}).get("rate") or 0.0

    @api.model
    def _btcpay_default_places(self, coin):
        """R12: every place, except the counter for slow coins."""
        domain = [] if coin.btcpay_at_counter else [("code", "not in", COUNTER_PLACES)]
        return self.env["payment.btcpay.place"].search(domain)

    def _btcpay_audit_value(self, fname):
        self.ensure_one()
        value = self[fname]
        if fname == "place_ids":
            return ", ".join(value.mapped("name"))
        return str(value)

    def write(self, vals):
        audited = [f for f in AUDITED_ROW_FIELDS if f in vals]
        before = {
            row.id: {f: row._btcpay_audit_value(f) for f in audited} for row in self
        }
        res = super().write(vals)
        Audit = self.env["payment.btcpay.audit"].sudo()
        for row in self:
            for fname in audited:
                new = row._btcpay_audit_value(fname)
                if new != before[row.id][fname]:
                    Audit._log(
                        row.provider_id,
                        self._name,
                        fname,
                        before[row.id][fname],
                        new,
                        coin=row.payment_method_id,
                    )
        return res
