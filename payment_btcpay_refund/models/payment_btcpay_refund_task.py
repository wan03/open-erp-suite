# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models

BASES = [
    ("document_amount", "The document amount at the day's rate"),
    ("crypto_amount", "The same crypto amount the customer paid"),
]
OPEN_STATES = ("waiting_address", "ready")


class PaymentBtcpayRefundTask(models.Model):
    """A crypto refund that a person sends by hand from the business's own
    wallet (R84)."""

    _name = "payment.btcpay.refund.task"
    _inherit = ["portal.mixin", "mail.thread", "mail.activity.mixin"]
    _description = "Crypto refund sent by hand"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Number", readonly=True, copy=False, default="/")
    company_id = fields.Many2one("res.company", required=True, readonly=True)
    payment_method_id = fields.Many2one(
        "payment.method", string="Coin", required=True, readonly=True
    )
    network = fields.Char(related="payment_method_id.btcpay_network")
    address_rule = fields.Selection(related="payment_method_id.btcpay_address_rule")
    crypto_code = fields.Char(
        related="payment_method_id.btcpay_crypto_code", string="Crypto"
    )
    partner_id = fields.Many2one("res.partner", string="Customer", readonly=True)
    partner_email = fields.Char(string="Customer email", readonly=True)
    source_transaction_id = fields.Many2one(
        "payment.transaction",
        string="Refunded payment",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    refund_transaction_id = fields.Many2one(
        "payment.transaction",
        string="Refund transaction",
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    review_id = fields.Many2one(
        "payment.btcpay.review",
        string="Review",
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    provider_id = fields.Many2one(
        related="source_transaction_id.provider_id", string="Provider"
    )
    currency_id = fields.Many2one("res.currency", required=True, readonly=True)
    amount = fields.Monetary(string="Amount", readonly=True)
    basis = fields.Selection(BASES, readonly=True)
    crypto_amount_fixed = fields.Float(
        string="Crypto amount to return",
        digits=(16, 12),
        readonly=True,
        help="The crypto received, or the excess, for money that was not "
        "accepted. It cannot be changed.",
    )
    suggested_crypto_amount = fields.Float(
        string="Suggested crypto amount",
        digits=(16, 12),
        compute="_compute_suggestion",
    )
    suggested_rate = fields.Float(
        string="Rate used", digits=(16, 8), compute="_compute_suggestion"
    )
    suggested_rate_time = fields.Datetime(
        string="Rate read on", compute="_compute_suggestion"
    )
    address = fields.Char(tracking=True, copy=False)
    address_user_id = fields.Many2one(
        "res.users", string="Address entered by", readonly=True, copy=False
    )
    address_date = fields.Datetime(
        string="Address entered on", readonly=True, copy=False
    )
    masked_address = fields.Char(
        string="Address (masked)", compute="_compute_masked_address"
    )
    address_unchecked = fields.Boolean(
        string="Address cannot be checked", compute="_compute_address_unchecked"
    )
    is_monero = fields.Boolean(compute="_compute_is_monero")
    crypto_amount_sent = fields.Float(
        string="Crypto amount sent", digits=(16, 12), readonly=True, copy=False
    )
    network_txid = fields.Char(
        string="Network transaction id", readonly=True, copy=False
    )
    monero_tx_key = fields.Char(
        string="Transaction key",
        readonly=True,
        copy=False,
        help="If your wallet shows it, the transaction key lets the customer check "
        "the transfer.",
    )
    proof = fields.Binary(string="Proof", attachment=True, readonly=True, copy=False)
    proof_filename = fields.Char(string="Proof file name", readonly=True, copy=False)
    crypto_amount_sent_display = fields.Char(
        string="Crypto sent", compute="_compute_crypto_amount_sent_display"
    )
    btcpay_portal_link = fields.Char(
        string="Address page", compute="_compute_btcpay_portal_link"
    )
    sent_by_id = fields.Many2one(
        "res.users", string="Sent by", readonly=True, copy=False
    )
    sent_date = fields.Datetime(string="Sent on", readonly=True, copy=False)
    state = fields.Selection(
        selection=[
            ("waiting_address", "Waiting for the address"),
            ("ready", "Ready to send"),
            ("done", "Sent"),
            ("cancelled", "Cancelled"),
        ],
        default="waiting_address",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )
    note = fields.Text()
    waiting_since = fields.Datetime(readonly=True, copy=False)
    reminders_sent = fields.Integer(readonly=True, copy=False)
    overdue_activity_done = fields.Boolean(readonly=True, copy=False)

    _one_task_per_refund = models.UniqueIndex(
        "(refund_transaction_id) WHERE refund_transaction_id IS NOT NULL",
        "A refund transaction has one refund task only.",
    )
    _one_open_task_per_review = models.UniqueIndex(
        "(review_id) WHERE review_id IS NOT NULL "
        "AND state IN ('waiting_address', 'ready')",
        "A review has one open refund task only.",
    )
    _one_open_task_per_payment = models.UniqueIndex(
        "(source_transaction_id) WHERE state IN ('waiting_address', 'ready')",
        "There is already a refund in progress for this payment.",
    )
    _txid_once_per_coin = models.UniqueIndex(
        "(payment_method_id, network_txid) WHERE network_txid IS NOT NULL",
        "This network transaction was already recorded for this coin.",
    )

    # === COMPUTE === #

    def _compute_access_url(self):
        super()._compute_access_url()
        for task in self:
            task.access_url = f"/my/crypto-refund/{task.id}"

    @api.depends("crypto_amount_sent", "crypto_code")
    def _compute_crypto_amount_sent_display(self):
        for task in self:
            task.crypto_amount_sent_display = False

    @api.depends("access_token")
    def _compute_btcpay_portal_link(self):
        for task in self:
            task.btcpay_portal_link = False

    def _compute_suggestion(self):
        for task in self:
            task.suggested_crypto_amount = 0.0
            task.suggested_rate = 0.0
            task.suggested_rate_time = False

    @api.depends("address")
    def _compute_masked_address(self):
        for task in self:
            task.masked_address = task.address

    @api.depends("address_rule")
    def _compute_address_unchecked(self):
        for task in self:
            task.address_unchecked = False

    @api.depends("crypto_code")
    def _compute_is_monero(self):
        for task in self:
            task.is_monero = task.crypto_code == "XMR"

    # === ACTIONS (stubs) === #

    def action_cancel(self):
        return True

    def action_open_record_send(self):
        return True

    def _btcpay_record_send(self, amount, txid, tx_key=None, proof=None, filename=None):
        return True

    def _btcpay_set_address(self, address, from_portal=False):
        return True
