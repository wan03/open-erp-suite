# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

CUSTOMER_MAIL_KINDS = ("underpaid", "late", "overpaid", "unconfirmed")


class PaymentBtcpayReview(models.Model):
    """A crypto payment that needs a decision of the staff (R51-R60)."""

    _name = "payment.btcpay.review"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Crypto payment review"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Number", readonly=True, copy=False, default="/")
    transaction_id = fields.Many2one(
        "payment.transaction",
        required=True,
        readonly=True,
        ondelete="restrict",
        index=True,
    )
    provider_id = fields.Many2one(
        related="transaction_id.provider_id", store=True, string="Provider"
    )
    company_id = fields.Many2one(related="transaction_id.company_id", store=True)
    partner_id = fields.Many2one(
        related="transaction_id.partner_id", store=True, string="Customer"
    )
    invoice_ids = fields.Many2many(
        related="transaction_id.invoice_ids", string="Invoices"
    )
    document_names = fields.Char(string="Documents", compute="_compute_document_names")
    kind = fields.Selection(
        selection=[
            ("underpaid", "Incomplete payment"),
            ("late", "Late payment"),
            ("overpaid", "Overpayment"),
            ("marked", "Marked by hand in BTCPay"),
            ("unconfirmed", "Payment not confirmed"),
            ("reversed", "Changed after confirmation"),
            ("document_closed", "Document closed or already paid"),
            ("orphan", "Payment without an open order"),
        ],
        required=True,
        readonly=True,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ("open", "To review"),
            ("credited", "Credited"),
            ("refunding", "Being refunded"),
            ("closed", "Closed"),
        ],
        default="open",
        required=True,
        readonly=True,
        tracking=True,
    )
    btcpay_invoice_id = fields.Char(
        related="transaction_id.btcpay_invoiceId", string="BTCPay invoice"
    )
    btcpay_invoice_url = fields.Char(
        related="transaction_id.btcpay_invoice_url", string="See in BTCPay"
    )
    payment_method_id = fields.Many2one(
        related="transaction_id.payment_method_id", string="Coin"
    )
    currency_id = fields.Many2one(related="transaction_id.currency_id")
    amount_expected = fields.Monetary(string="Expected", readonly=True)
    amount_received = fields.Monetary(string="Received value", readonly=True)
    amount_difference = fields.Monetary(string="Difference", readonly=True)
    crypto_code = fields.Char(string="Crypto", readonly=True)
    crypto_due = fields.Float(string="Crypto due", digits=(16, 12), readonly=True)
    crypto_paid = fields.Float(string="Crypto paid", digits=(16, 12), readonly=True)
    rate = fields.Float(readonly=True)
    decided_by_id = fields.Many2one("res.users", string="Decided by", readonly=True)
    decided_at = fields.Datetime(string="Decided on", readonly=True)
    note = fields.Text()
    credited_transaction_id = fields.Many2one(
        "payment.transaction", string="Credited transaction", readonly=True, copy=False
    )
    customer_message = fields.Text(
        string="Message to the customer", compute="_compute_customer_message"
    )
    is_unregistered_money = fields.Boolean(
        string="Money received but not booked",
        compute="_compute_is_unregistered_money",
        store=True,
    )

    @api.depends("transaction_id")
    def _compute_document_names(self):
        for review in self:
            tx = review.transaction_id
            review.document_names = tx._btcpay_item_description() if tx else False

    @api.depends("kind", "amount_received", "amount_expected", "amount_difference")
    @api.depends_context("lang")
    def _compute_customer_message(self):
        """The R41 text of the review's kind, for the customer's email (R57)."""
        for review in self:
            tx = review.transaction_id
            fmt = (
                (lambda amount, tx=tx: tx._btcpay_format(amount))
                if tx
                else (lambda amount: str(amount))
            )
            if review.kind == "underpaid":
                review.customer_message = self.env._(
                    "We received an incomplete payment (%(received)s of %(total)s). "
                    "Your order was not confirmed. We will contact you to complete the "
                    "payment or return your money.",
                    received=fmt(review.amount_received),
                    total=fmt(review.amount_expected),
                )
            elif review.kind == "late":
                review.customer_message = self.env._(
                    "Your payment arrived after the time to pay. We are reviewing it "
                    "and will contact you."
                )
            elif review.kind == "overpaid":
                review.customer_message = self.env._(
                    "Payment confirmed. We received %(excess)s more than was due; we "
                    "will contact you to return it.",
                    excess=fmt(review.amount_difference),
                )
            elif review.kind == "unconfirmed":
                review.customer_message = self.env._(
                    "The payment could not be confirmed. If you sent money, we will "
                    "contact you."
                )
            else:
                review.customer_message = False

    @api.depends("kind", "state", "credited_transaction_id", "amount_received")
    def _compute_is_unregistered_money(self):
        """R59."""
        for review in self:
            if review.state == "credited" or review.credited_transaction_id:
                review.is_unregistered_money = False
            elif review.kind in ("underpaid", "late", "overpaid", "orphan"):
                review.is_unregistered_money = True
            elif review.kind == "unconfirmed":
                review.is_unregistered_money = review.amount_received > 0
            else:
                review.is_unregistered_money = False

    # === CREATION === #

    def _btcpay_amount_values(self, tx):
        received = tx.btcpay_paid_amount
        return {
            "amount_expected": tx.amount,
            "amount_received": received,
            "amount_difference": abs(received - tx.amount) if received else tx.amount,
            "crypto_code": tx.btcpay_crypto_code,
            "crypto_due": tx.btcpay_crypto_due,
            "crypto_paid": tx.btcpay_crypto_paid,
            "rate": tx.btcpay_rate,
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = (
                    self.env["ir.sequence"].sudo().next_by_code("payment.btcpay.review")
                    or "/"
                )
        return super().create(vals_list)

    @api.model
    def _btcpay_open(self, tx, kind, message=None):
        """Create the review of ``kind`` for ``tx``, or update the open one
        (R56). Staff get a to-do and the customer an email (R57)."""
        values = self._btcpay_amount_values(tx)
        review = self.search(
            [
                ("transaction_id", "=", tx.id),
                ("kind", "=", kind),
                ("state", "=", "open"),
            ],
            limit=1,
        )
        lang = tx._btcpay_staff_lang()
        if review:
            review.write(values)
        else:
            review = self.create({"transaction_id": tx.id, "kind": kind, **values})
            user = tx.provider_id.btcpay_review_user_id
            review.activity_schedule(
                "mail.mail_activity_data_todo",
                summary=self.with_context(lang=user.lang or lang).env._(
                    "Review crypto payment"
                ),
                user_id=(
                    user or self.env.ref("base.user_admin", False) or self.env.user
                ).id,
            )
            if kind in CUSTOMER_MAIL_KINDS:
                review._btcpay_send_customer_mail()
        if message:
            review.message_post(body=message)
        return review

    def _btcpay_send_customer_mail(self):
        """R57: «Estamos revisando su pago» to the customer."""
        self.ensure_one()
        tx = self.transaction_id
        template = self.env.ref(
            "payment_btcpay_coins.mail_template_review_customer",
            raise_if_not_found=False,
        )
        if not template:
            return
        if tx.partner_id.email:
            template.sudo().send_mail(self.id)
        elif tx.partner_email:
            # A visitor's payment, made by the website's public partner.
            template.sudo().send_mail(
                self.id,
                email_values={"email_to": tx.partner_email, "recipient_ids": []},
            )

    # === DECISIONS (R52-R54, R60) === #

    def _btcpay_check_manager(self):
        if self.env.su:
            return
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._(
                    "Only billing administrators can decide crypto payment reviews."
                )
            )

    def _btcpay_check_open(self, kinds=None):
        for review in self:
            if review.state != "open" or (kinds and review.kind not in kinds):
                raise UserError(self.env._("This review cannot take this decision."))

    def _btcpay_decided(self, state):
        self.sudo().write(
            {
                "state": state,
                "decided_by_id": self.env.uid,
                "decided_at": fields.Datetime.now(),
            }
        )

    def action_credit(self):
        """«Acreditar lo recibido» (R52)."""
        self._btcpay_check_manager()
        self._btcpay_check_open(("underpaid", "late"))
        for review in self:
            review.sudo()._btcpay_credit()
        return True

    def _btcpay_credit(self, automatic=False):
        self.ensure_one()
        self._btcpay_check_open(("underpaid", "late"))
        tx = self.transaction_id
        Tx = self.env["payment.transaction"].sudo()
        count = Tx.search_count([("reference", "=like", f"{tx.reference}-C%")])
        values = {
            "provider_id": tx.provider_id.id,
            "payment_method_id": tx.payment_method_id.id,
            "partner_id": tx.partner_id.id,
            "currency_id": tx.currency_id.id,
            "amount": min(self.amount_received, tx.amount),
            "reference": f"{tx.reference}-C{count + 1}",
            "operation": "online_redirect",
            "invoice_ids": [(6, 0, tx.invoice_ids.ids)],
            "btcpay_credited_review_id": self.id,
        }
        if "sale_order_ids" in tx._fields:
            values["sale_order_ids"] = [(6, 0, tx.sale_order_ids.ids)]
        credited = Tx.with_context(btcpay_skip_offer_check=True).create(values)
        credited._set_done()
        credited._btcpay_trigger_post_processing()
        self.credited_transaction_id = credited
        self._btcpay_decided("credited")
        if automatic:
            self.message_post(
                body=self.with_context(lang=tx._btcpay_staff_lang()).env._(
                    "Credited automatically according to the provider's settings."
                )
            )
        return credited

    def action_accept(self):
        """«Aceptar» a settlement marked by hand (R53)."""
        self._btcpay_check_manager()
        self._btcpay_check_open(("marked",))
        for review in self.sudo():
            tx = review.transaction_id
            previous = tx.state
            tx._set_done()
            if tx.state != previous:
                tx._btcpay_trigger_post_processing()
                if previous == "pending":
                    tx._btcpay_send_confirmed_mail()
            review._btcpay_decided("credited")
        return True

    def action_reject(self):
        """«Rechazar» a settlement marked by hand (R53)."""
        self._btcpay_check_manager()
        self._btcpay_check_open(("marked",))
        for review in self.sudo():
            review.transaction_id._set_canceled()
            review.transaction_id._btcpay_trigger_post_processing()
            review._btcpay_decided("closed")
        return True

    def action_close(self):
        """«Cerrar sin acción» (R54): a note is required."""
        self._btcpay_check_manager()
        self._btcpay_check_open()
        if any(not (review.note or "").strip() for review in self):
            raise UserError(self.env._("Write a note before closing the review."))
        self._btcpay_decided("closed")
        return True

    @api.ondelete(at_uninstall=False)
    def _unlink_only_superuser(self):
        """R60: reviews are part of the payment trail."""
        if not self.env.su:
            raise UserError(self.env._("Crypto payment reviews cannot be deleted."))
