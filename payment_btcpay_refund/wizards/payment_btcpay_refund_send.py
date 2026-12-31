# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import fields, models


class PaymentBtcpayRefundSend(models.TransientModel):
    """«Registrar envío» of a crypto refund sent by hand (R86)."""

    _name = "payment.btcpay.refund.send"
    _description = "Record a crypto refund sent by hand"

    task_id = fields.Many2one(
        "payment.btcpay.refund.task", required=True, ondelete="cascade"
    )
    is_monero = fields.Boolean(related="task_id.is_monero")
    crypto_code = fields.Char(related="task_id.crypto_code")
    crypto_amount_sent = fields.Float(
        string="Crypto amount sent", digits=(16, 12), required=True
    )
    network_txid = fields.Char(string="Network transaction id", required=True)
    monero_tx_key = fields.Char(
        string="Transaction key",
        help="If your wallet shows it, the transaction key lets the customer check "
        "the transfer.",
    )
    proof = fields.Binary()
    proof_filename = fields.Char(string="Proof file name")

    def action_record(self):
        return True
