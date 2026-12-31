# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from datetime import datetime, timedelta, timezone

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.tools import float_repr, format_amount, urls

from odoo.addons.payment.logging import get_payment_logger

from .payment_method import GENERIC_CODE

_logger = get_payment_logger(
    __name__,
    sensitive_keys=[
        "apiKey",
        "secret",
        "btcpay_api_key",
        "btcpay_webhook_secret",
        "Authorization",
    ],
)

STATUSES = [
    ("New", "New"),
    ("Processing", "Paid, confirming"),
    ("Settled", "Settled"),
    ("Expired", "Expired"),
    ("Invalid", "Invalid"),
]
ADDITIONAL_STATUSES = [
    ("None", "None"),
    ("PaidPartial", "Incomplete payment"),
    ("PaidOver", "Overpayment"),
    ("PaidLate", "Late payment"),
    ("Marked", "Marked by hand"),
    ("Invalid", "Invalid"),
]
STALE_CHECKOUT = timedelta(hours=24)
# Community's donation route (website_payment) creates the transaction first and
# flags it as a donation afterwards.
DONATION_ROUTE = "/donation/transaction/"
STUCK_PENDING = timedelta(days=1)


def _to_float(value):
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _to_datetime(timestamp):
    try:
        return datetime.fromtimestamp(int(timestamp), tz=timezone.utc).replace(
            tzinfo=None
        )
    except (TypeError, ValueError, OverflowError):
        return False


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    btcpay_place_id = fields.Many2one(
        "payment.btcpay.place", string="Place", readonly=True, copy=False
    )
    btcpay_invoice_status = fields.Selection(
        STATUSES, string="BTCPay status", readonly=True, copy=False
    )
    btcpay_additional_status = fields.Selection(
        ADDITIONAL_STATUSES,
        string="BTCPay additional status",
        readonly=True,
        copy=False,
    )
    btcpay_paid_amount = fields.Monetary(
        string="Received value", readonly=True, copy=False
    )
    btcpay_expiration_time = fields.Datetime(
        string="Payment window ends", readonly=True, copy=False
    )
    btcpay_monitoring_expiration = fields.Datetime(
        string="Monitoring ends", readonly=True, copy=False
    )
    btcpay_method_code = fields.Char(string="BTCPay method", readonly=True, copy=False)
    btcpay_crypto_code = fields.Char(string="Crypto", readonly=True, copy=False)
    btcpay_rate = fields.Float(string="Rate", readonly=True, copy=False)
    btcpay_crypto_due = fields.Float(
        string="Crypto due", digits=(16, 12), readonly=True, copy=False
    )
    btcpay_crypto_paid = fields.Float(
        string="Crypto paid", digits=(16, 12), readonly=True, copy=False
    )
    btcpay_network_fee = fields.Float(
        string="Network fee", digits=(16, 12), readonly=True, copy=False
    )
    btcpay_payments = fields.Json(string="Payments", readonly=True, copy=False)
    btcpay_other_methods = fields.Char(
        string="Other methods paid", readonly=True, copy=False
    )
    btcpay_sent_method_codes = fields.Char(
        string="Methods offered by the BTCPay invoice", readonly=True, copy=False
    )
    btcpay_refund_route = fields.Selection(
        selection=[
            ("btcpay", "BTCPay (the customer claims with a link)"),
            ("manual", "By hand from the business's wallet"),
        ],
        string="Refund route",
        compute="_compute_btcpay_refund_route",
    )
    btcpay_invoice_url = fields.Char(
        string="See in BTCPay", compute="_compute_btcpay_invoice_url"
    )
    btcpay_document_names = fields.Char(
        string="Documents paid", compute="_compute_btcpay_document_names"
    )
    btcpay_portal_url = fields.Char(
        string="Document in the portal", compute="_compute_btcpay_document_names"
    )
    btcpay_credited_review_id = fields.Many2one(
        "payment.btcpay.review",
        string="Credited from review",
        readonly=True,
        copy=False,
    )
    btcpay_review_ids = fields.One2many(
        "payment.btcpay.review", "transaction_id", string="Crypto payment reviews"
    )

    # === COMPUTE === #

    @api.depends("payment_method_id", "btcpay_method_code", "btcpay_other_methods")
    def _compute_btcpay_refund_route(self):
        Method = self.env["payment.method"]
        for tx in self:
            if tx.provider_code != "btcpayserver":
                tx.btcpay_refund_route = False
                continue
            coin = tx.payment_method_id
            if coin.code == GENERIC_CODE and tx.btcpay_method_code:
                coin = Method._btcpay_coin_of_method_code(tx.btcpay_method_code)
            if tx.btcpay_other_methods or not coin.is_btcpay_coin:
                tx.btcpay_refund_route = "manual"
            else:
                tx.btcpay_refund_route = coin.btcpay_refund_route

    @api.depends("btcpay_invoiceId", "provider_id.btcpay_location")
    def _compute_btcpay_invoice_url(self):
        for tx in self:
            location = tx.provider_id.btcpay_location
            tx.btcpay_invoice_url = (
                f"{location.rstrip('/')}/invoices/{tx.btcpay_invoiceId}"
                if location and tx.btcpay_invoiceId
                else False
            )

    @api.depends("invoice_ids")
    @api.depends_context("lang")
    def _compute_btcpay_document_names(self):
        for tx in self:
            tx.btcpay_document_names = tx._btcpay_item_description()
            document = tx.invoice_ids[:1]
            if "sale_order_ids" in tx._fields and tx.sale_order_ids:
                document = tx.sale_order_ids[:1]
            tx.btcpay_portal_url = (
                document.sudo().get_portal_url() if document else False
            )

    # === PLACES (R14-R16) === #

    @api.model
    def _btcpay_place_for(
        self, invoices=None, sale_orders=None, pos_orders=None, is_donation=False
    ):
        """R16: the place of a payment for these documents, first match wins.

        Modules of the places (POS, sale, shop) extend it.
        """
        if pos_orders:
            return "pos"
        if sale_orders:
            return "quotation"
        if invoices:
            lines = invoices.sudo().invoice_line_ids
            if "contract_line_id" in lines._fields and lines.filtered(
                "contract_line_id"
            ):
                return "contract"
            return "invoice"
        return "donation" if is_donation else "link"

    def _btcpay_documents(self):
        """The documents of this transaction, as keyword arguments of
        :meth:`_btcpay_place_for`."""
        self.ensure_one()
        return {
            "invoices": self.invoice_ids,
            "sale_orders": self.sale_order_ids
            if "sale_order_ids" in self._fields
            else None,
            "pos_orders": self.pos_order_id if "pos_order_id" in self._fields else None,
            "is_donation": (
                self.is_donation if "is_donation" in self._fields else False
            )
            or self.env.context.get("btcpay_donation", False),
        }

    def _btcpay_compute_place(self):
        self.ensure_one()
        return self._btcpay_place_for(**self._btcpay_documents())

    @api.model
    def _btcpay_place_from_page(self, kwargs):
        """R14, R15: the place of a payment page, from what the server knows
        of its documents: the context set by our controllers, else the
        documents named in the page's parameters, else ``link``."""
        place = self.env.context.get("btcpay_place")
        if place:
            return place
        invoice_id = kwargs.get("invoice_id")
        if invoice_id:
            invoice = self.env["account.move"].sudo().browse(int(invoice_id)).exists()
            return self._btcpay_place_for(invoices=invoice)
        if kwargs.get("sale_order_id") and "sale.order" in self.env:
            order = self.env["sale.order"].sudo().browse(int(kwargs["sale_order_id"]))
            return self._btcpay_place_for(sale_orders=order.exists())
        return self._btcpay_place_for(is_donation=bool(kwargs.get("is_donation")))

    def _btcpay_place_record(self, code):
        return (
            self.env["payment.btcpay.place"]
            .sudo()
            .search([("code", "=", code)], limit=1)
        )

    def _btcpay_is_offered(self):
        """R17, R9: whether the coin is still offered for this transaction."""
        self.ensure_one()
        offered = self.provider_id._btcpay_offered_coins(
            self._btcpay_compute_place(), self.currency_id, self.amount
        )
        return self.payment_method_id in offered

    def _btcpay_needs_offer_check(self):
        self.ensure_one()
        return (
            self.provider_code == "btcpayserver"
            and self.operation not in ("refund", "validation")
            and not self.source_transaction_id
            and not self.btcpay_credited_review_id
            and not self.env.context.get("btcpay_skip_offer_check")
        )

    @api.model
    def _btcpay_on_donation_route(self):
        """Whether the server is answering Community's donation route, which
        flags its transaction as a donation only after creating it (R16)."""
        return bool(
            request
            and getattr(request, "httprequest", None)
            and request.httprequest.path.startswith(DONATION_ROUTE)
        )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        txs = records
        if self._btcpay_on_donation_route():
            txs = records.with_context(btcpay_donation=True)
        for tx in txs.filtered(lambda t: t.provider_code == "btcpayserver"):
            if tx.operation in ("refund", "validation"):
                continue
            tx.btcpay_place_id = tx._btcpay_place_record(tx._btcpay_compute_place())
            if tx._btcpay_needs_offer_check() and not tx._btcpay_is_offered():
                raise ValidationError(
                    tx.env._("This coin is not available for this payment.")
                )
        return records

    def write(self, vals):
        res = super().write(vals)
        if vals.get("is_donation"):
            # R16: a transaction flagged as a donation after its creation.
            for tx in self.filtered(lambda t: t.provider_code == "btcpayserver"):
                if tx.operation not in ("refund", "validation"):
                    place = tx._btcpay_compute_place()
                    tx.btcpay_place_id = tx._btcpay_place_record(place)
        return res

    # === LANGUAGES === #

    def _btcpay_customer_env(self):
        """The environment in the customer's language, for state messages."""
        self.ensure_one()
        lang = self.partner_lang or self.partner_id.lang
        return self.with_context(lang=lang) if lang else self

    def _btcpay_staff_lang(self):
        self.ensure_one()
        return (
            self.provider_id.btcpay_review_user_id.lang
            or self.company_id.partner_id.lang
            or self.env.lang
        )

    def _btcpay_format(self, amount, lang=None):
        self.ensure_one()
        return format_amount(
            self.env, amount, self.currency_id, lang_code=lang or self.env.lang
        )

    # === CHECKOUT (hook A3; R8, R25-R30) === #

    def _btcpay_codes_to_send(self):
        self.ensure_one()
        return self.provider_id._btcpay_method_codes_for(
            self.payment_method_id,
            self._btcpay_compute_place(),
            self.currency_id,
            self.amount,
        )

    def _btcpay_item_description(self):
        self.ensure_one()
        docs = self._btcpay_documents()
        names = []
        for key in ("pos_orders", "sale_orders", "invoices"):
            if docs.get(key):
                names += [n for n in docs[key].mapped("name") if n]
        return ", ".join(names) or self.env._("Payment")

    def _btcpay_invoice_request_values(self):
        values = super()._btcpay_invoice_request_values()
        if self.provider_code != "btcpayserver":
            return values
        provider = self.provider_id
        codes = self._btcpay_codes_to_send()
        metadata = {
            "orderId": self.reference,
            "itemDesc": self._btcpay_item_description(),
        }
        if provider.btcpay_send_buyer_data:
            if self.partner_name:
                metadata["buyerName"] = self.partner_name
            if self.partner_email:
                metadata["buyerEmail"] = self.partner_email
        checkout = {
            "paymentMethods": codes,
            "defaultPaymentMethod": codes[0] if codes else None,
            "expirationMinutes": provider.btcpay_payment_window,
            "monitoringMinutes": provider.btcpay_monitoring_hours * 60,
            "speedPolicy": provider.btcpay_speed_policy or "MediumSpeed",
            "paymentTolerance": 0,
            "redirectURL": urls.urljoin(
                provider.get_base_url(), "/payment/btcpay/return"
            ),
            "redirectAutomatically": True,
        }
        checkout.update(
            {
                k: v
                for k, v in (values.get("checkout") or {}).items()
                if k in ("redirectURL", "redirectAutomatically")
            }
        )
        if not codes:
            checkout.pop("defaultPaymentMethod")
        self.btcpay_sent_method_codes = ",".join(codes)
        values.update(
            {
                "amount": float_repr(self.amount, self.currency_id.decimal_places),
                "currency": self.currency_id.name,
                "metadata": metadata,
                "checkout": checkout,
            }
        )
        return values

    def _btcpay_invoice_reusable(self, invoice):
        """R30: a stored invoice is reused only if it offers the same methods
        as a new one would."""
        res = super()._btcpay_invoice_reusable(invoice)
        if not res or self.provider_code != "btcpayserver":
            return res
        sent = (invoice.get("checkout") or {}).get("paymentMethods") or []
        return sorted(sent) == sorted(self._btcpay_codes_to_send())

    def _btcpay_checkout_refusal(self):
        """R70, R9: the message refusing the checkout, or None."""
        self.ensure_one()
        if (
            self.create_date
            and fields.Datetime.now() - self.create_date > STALE_CHECKOUT
        ):
            return "stale"
        if self._btcpay_needs_offer_check() and not self._btcpay_is_offered():
            return "unavailable"
        return None

    def _btcpay_refusal_message(self, kind):
        if kind == "stale":
            return self.env._(
                "This payment attempt has expired. Go back to the payment page."
            )
        return self.env._(
            "This coin is no longer available for this payment. Go back and choose "
            "another way of paying."
        )

    # === NOTIFICATIONS (R31-R39, R45, R50) === #

    def _btcpay_read_facts(self, invoice):
        """R45, R47: the facts of the fetched invoice and of its payment
        methods. Reads BTCPay before anything changes."""
        self.ensure_one()
        client = self.provider_id._btcpay_client()
        methods = client._request(
            "GET", client._store_path(f"/invoices/{invoice.get('id')}/payment-methods")
        )
        methods = [m for m in methods or [] if isinstance(m, dict)]
        paid = [m for m in methods if _to_float(m.get("paymentMethodPaid")) > 0]
        main = max(
            paid,
            key=lambda m: (
                _to_float(m.get("paymentMethodPaid")) * _to_float(m.get("rate"))
            ),
            default=None,
        )
        status = invoice.get("status")
        additional = invoice.get("additionalStatus") or "None"
        facts = {
            "btcpay_invoice_status": status if status in dict(STATUSES) else False,
            "btcpay_additional_status": additional
            if additional in dict(ADDITIONAL_STATUSES)
            else False,
            "btcpay_paid_amount": _to_float(invoice.get("paidAmount")),
            "btcpay_expiration_time": _to_datetime(invoice.get("expirationTime")),
            "btcpay_monitoring_expiration": _to_datetime(
                invoice.get("monitoringExpiration")
            ),
        }
        if main:
            facts.update(
                {
                    "btcpay_method_code": main.get("paymentMethodId"),
                    "btcpay_crypto_code": main.get("currency"),
                    "btcpay_rate": _to_float(main.get("rate")),
                    "btcpay_crypto_due": _to_float(main.get("amount")),
                    "btcpay_crypto_paid": _to_float(main.get("paymentMethodPaid")),
                    "btcpay_network_fee": _to_float(main.get("paymentMethodFee")),
                    "btcpay_payments": main.get("payments") or [],
                    "btcpay_other_methods": ", ".join(
                        f"{m.get('paymentMethodId')}: {m.get('paymentMethodPaid')}"
                        for m in paid
                        if m is not main
                    )
                    or False,
                }
            )
        return facts, [m.get("paymentMethodId") for m in paid]

    def _btcpay_coin_label(self):
        self.ensure_one()
        coin = self.payment_method_id
        if self.btcpay_method_code and (not coin.is_btcpay_coin):
            coin = (
                self.env["payment.method"]._btcpay_coin_of_method_code(
                    self.btcpay_method_code
                )
                or coin
            )
        return coin.with_context(lang=self.env.lang).name

    def _apply_updates(self, payment_data):
        """R31: replaces the base's mapping (A5) for BTCPay transactions."""
        if self.provider_code != "btcpayserver" or not isinstance(
            payment_data.get("invoice"), dict
        ):
            return super()._apply_updates(payment_data)
        if not payment_data.get("reference"):
            raise ValidationError(
                self.env._("BTCPay: Received payment data with missing reference.")
            )
        if not self._btcpay_amount_matches(payment_data):
            _logger.warning(
                "BTCPay: ignored the status of invoice %s for transaction %s: its "
                "amount or currency does not match the transaction",
                payment_data.get("invoiceID"),
                self.reference,
            )
            self._btcpay_log_delivery()
            return
        invoice = payment_data["invoice"]
        facts, paid_methods = self._btcpay_read_facts(invoice)
        status = (invoice.get("status") or "").strip()
        additional = (invoice.get("additionalStatus") or "None").strip() or "None"
        facts["btcpay_status"] = (
            status if additional == "None" else f"{status}/{additional}"
        )
        if payment_data.get("txid"):
            facts["btcpay_txid"] = payment_data["txid"]
        self.write(facts)
        previous = self.state
        tx = self._btcpay_customer_env()
        tx._btcpay_apply_invoice(status, additional, paid_methods)
        if self.state != previous:
            self._btcpay_trigger_post_processing()
            if previous == "pending" and self.state == "done":
                self._btcpay_send_confirmed_mail()
        if self.state == "done":
            self._btcpay_sync_order_payment_method()
        self._btcpay_log_delivery()

    def _btcpay_log_delivery(self):
        """R62: log the webhook delivery processed here, in the same database
        transaction. A delivery the base refuses never gets here (#295)."""
        delivery = self.env.context.get("btcpay_delivery")
        if delivery:
            self.env["payment.btcpay.delivery"]._btcpay_log(delivery)

    def _btcpay_apply_invoice(self, status, additional, paid_methods):
        """Move the transaction for the BTCPay status (R31-R39). ``self`` is in
        the customer's language."""
        if self.state == "done":
            self._btcpay_apply_after_done(status)
            return
        if status == "New":
            return
        if status == "Processing":
            self._set_pending(
                state_message=self.env._(
                    "Payment received in %(coin)s. Waiting for network confirmations.",
                    coin=self._btcpay_coin_label(),
                )
            )
        elif status == "Settled" and additional == "Marked":
            if self.state == "draft":
                self._set_pending(
                    state_message=self.env._(
                        "Marked as settled by hand in BTCPay; waiting for a review."
                    )
                )
            self._btcpay_open_review("marked")
        elif status == "Settled":
            if self._btcpay_check_before_done(paid_methods):
                self._set_done()
                if additional == "PaidOver":
                    self._btcpay_open_review("overpaid")
                self._btcpay_check_documents_open()
        elif status == "Expired":
            self._btcpay_apply_expired(additional)
        elif status == "Invalid":
            if self.state in ("draft", "pending"):
                self._set_error(
                    self.env._("The payment was not confirmed on the network.")
                )
            if self.currency_id.compare_amounts(self.btcpay_paid_amount, 0.0) > 0:
                self._btcpay_open_review("unconfirmed")
        else:
            self._set_error(
                self.env._("Unknown BTCPay status: %(status)s.", status=status)
            )

    def _btcpay_apply_after_done(self, status):
        """R39: a done transaction stays done; a change opens a review."""
        if status == "Settled":
            return
        staff = self.with_context(lang=self._btcpay_staff_lang())
        label = dict(
            self._fields["btcpay_invoice_status"]._description_selection(staff.env)
        ).get(status, status)
        self._btcpay_open_review(
            "reversed",
            message=staff.env._(
                "BTCPay changed this invoice to %(status)s after the payment "
                "was confirmed.",
                status=label,
            ),
        )

    def _btcpay_apply_expired(self, additional):
        """R34, R35: an expired invoice, with or without money."""
        if additional == "PaidPartial":
            self._set_canceled(
                state_message=self.env._(
                    "Incomplete payment: received %(received)s of %(total)s.",
                    received=self._btcpay_format(self.btcpay_paid_amount),
                    total=self._btcpay_format(self.amount),
                )
            )
            self._btcpay_open_review("underpaid")
        elif additional == "PaidLate":
            if self.state in ("draft", "pending"):
                self._set_canceled(
                    state_message=self.env._(
                        "The payment arrived after the time to pay."
                    )
                )
            review = self._btcpay_open_review("late")
            if review and self.provider_id.btcpay_late_payment == "credit":
                review.sudo()._btcpay_credit(automatic=True)
        else:
            self._set_canceled()

    def _btcpay_check_before_done(self, paid_methods):
        """R50: currency, amount, paid amount and paid methods. Opens a review
        and returns False when one fails."""
        lang = self._btcpay_staff_lang()
        env = self.with_context(lang=lang).env
        if self.currency_id.compare_amounts(self.btcpay_paid_amount, self.amount) < 0:
            self._btcpay_open_review(
                "underpaid",
                message=env._(
                    "BTCPay settled the invoice, but only %(paid)s was paid of "
                    "%(total)s.",
                    paid=self._btcpay_format(self.btcpay_paid_amount, lang),
                    total=self._btcpay_format(self.amount, lang),
                ),
            )
            return False
        sent = {c for c in (self.btcpay_sent_method_codes or "").split(",") if c}
        wrong = [m for m in paid_methods if m not in sent]
        if wrong:
            self._btcpay_open_review(
                "marked",
                message=env._(
                    "Money arrived through %(methods)s, which this payment did not "
                    "offer.",
                    methods=", ".join(wrong),
                ),
            )
            return False
        return True

    def _btcpay_check_documents_open(self):
        """R58: a done payment whose documents can no longer take it."""
        docs = self._btcpay_documents()
        invoices = docs.get("invoices")
        orders = docs.get("sale_orders")
        closed = False
        if orders:
            closed = all(o.state == "cancel" for o in orders.sudo())
        elif invoices:
            closed = all(
                i.state == "cancel"
                or i.payment_state in ("paid", "in_payment", "reversed")
                for i in invoices.sudo()
            )
        if closed:
            self._btcpay_open_review("document_closed")

    def _btcpay_open_review(self, kind, message=None):
        """R56: one open review per transaction and kind."""
        self.ensure_one()
        return (
            self.env["payment.btcpay.review"].sudo()._btcpay_open(self, kind, message)
        )

    def _btcpay_trigger_post_processing(self):
        """R42: post-process at once instead of at the next cron run."""
        cron = self.env.ref(
            "payment.cron_post_process_payment_tx", raise_if_not_found=False
        )
        if cron:
            cron.sudo()._trigger()

    def _btcpay_send_confirmed_mail(self):
        """R43: «Pago confirmado» when a pending payment is confirmed."""
        template = self.env.ref(
            "payment_btcpay_coins.mail_template_payment_confirmed",
            raise_if_not_found=False,
        )
        if not template:
            return
        for tx in self:
            if tx.partner_id.email:
                template.sudo().send_mail(tx.id)
            elif tx.partner_email:
                # A visitor's payment (a donation, for example) is made by the
                # website's public partner: write to the address they gave.
                template.sudo().send_mail(
                    tx.id,
                    email_values={"email_to": tx.partner_email, "recipient_ids": []},
                )

    # === CUSTOMER MESSAGES (R41) === #

    def _btcpay_customer_message(self):
        self.ensure_one()
        reviews = self.sudo().btcpay_review_ids
        if self.state == "pending":
            coin = self.payment_method_id
            if coin.code == GENERIC_CODE and self.btcpay_method_code:
                coin = (
                    self.env["payment.method"]._btcpay_coin_of_method_code(
                        self.btcpay_method_code
                    )
                    or coin
                )
            wait = (
                coin._btcpay_wait_text()
                if coin.is_btcpay_coin
                else self.env._("up to an hour")
            )
            return self.env._(
                "We received your payment in %(coin)s. The network is confirming it; "
                "this can take %(wait)s. We will send you an email when it is "
                "confirmed.",
                coin=self._btcpay_coin_label(),
                wait=wait,
            )
        if self.state == "done":
            overpaid = reviews.filtered(lambda r: r.kind == "overpaid")[:1]
            if overpaid:
                return self.env._(
                    "Payment confirmed. We received %(excess)s more than was due; we "
                    "will contact you to return it.",
                    excess=self._btcpay_format(overpaid.amount_difference),
                )
            return self.env._("Payment confirmed. Thank you!")
        if self.state == "cancel":
            if reviews.filtered(lambda r: r.kind == "underpaid"):
                return self.env._(
                    "We received an incomplete payment (%(received)s of %(total)s). "
                    "Your order was not confirmed. We will contact you to complete the "
                    "payment or return your money.",
                    received=self._btcpay_format(self.btcpay_paid_amount),
                    total=self._btcpay_format(self.amount),
                )
            if reviews.filtered(lambda r: r.kind == "late"):
                return self.env._(
                    "Your payment arrived after the time to pay. We are reviewing it "
                    "and will contact you."
                )
            return self.env._(
                "The time to pay ended and we received no payment. You can try again."
            )
        if self.state == "error":
            return self.env._(
                "The payment could not be confirmed. If you sent money, we will "
                "contact you."
            )
        return ""

    # === CRON (R55) === #

    @api.model
    def _cron_btcpay_stuck_pending(self):
        limit = fields.Datetime.now() - STUCK_PENDING
        txs = self.sudo().search(
            [
                ("provider_code", "=", "btcpayserver"),
                ("state", "=", "pending"),
                ("btcpay_monitoring_expiration", "!=", False),
                ("btcpay_monitoring_expiration", "<", limit),
            ]
        )
        for tx in txs:
            tx._btcpay_open_review("unconfirmed")
            tx._btcpay_customer_env()._set_error(
                tx._btcpay_customer_env().env._(
                    "The payment was not confirmed on the network."
                )
            )
        if txs:
            txs._btcpay_trigger_post_processing()
