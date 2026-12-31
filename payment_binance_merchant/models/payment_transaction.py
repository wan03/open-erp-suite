# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.payment import utils as payment_utils
from odoo.addons.payment.logging import get_payment_logger

from .. import const, utils

_logger = get_payment_logger(__name__, sensitive_keys=const.SENSITIVE_KEYS)

AMOUNT_DIGITS = (30, 8)
RETURN_QUERY_DELAY = timedelta(seconds=10)  # R40
CRON_MIN_AGE = timedelta(minutes=2)  # R65
CRON_REQUERY_DELAY = timedelta(minutes=5)
CRON_LONG_EXPIRED = timedelta(hours=25)
CRON_LONG_EXPIRED_DELAY = timedelta(days=1)
CRON_GIVE_UP = timedelta(days=7)
CRON_BATCH = 100


class BinanceNoRate(Exception):
    """R22: the suite has no rate for a currency of the conversion."""


def _ms_to_datetime(value):
    """Binance times are Unix milliseconds; Odoo keeps naive UTC datetimes."""
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).replace(
            tzinfo=None
        )
    except (TypeError, ValueError, OverflowError):
        return False


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    binance_trade_no = fields.Char(
        string="Binance Order Number", size=32, readonly=True, copy=False
    )
    binance_order_currency = fields.Char(readonly=True, copy=False)
    binance_order_amount = fields.Float(digits=AMOUNT_DIGITS, readonly=True, copy=False)
    binance_fiat_currency = fields.Char(
        string="Fiat Currency", readonly=True, copy=False
    )
    binance_fiat_amount = fields.Float(
        string="Fiat Amount", digits=AMOUNT_DIGITS, readonly=True, copy=False
    )
    binance_checkout_url = fields.Char(
        string="Checkout Link", readonly=True, copy=False
    )
    binance_qr_content = fields.Char(string="QR Content", readonly=True, copy=False)
    binance_qr_link = fields.Char(string="QR Image Link", readonly=True, copy=False)
    binance_deeplink = fields.Char(string="App Link", readonly=True, copy=False)
    binance_universal_url = fields.Char(
        string="Universal Link", readonly=True, copy=False
    )
    binance_expire_at = fields.Datetime(string="Expires On", readonly=True, copy=False)
    binance_status = fields.Char(readonly=True, copy=False)
    binance_last_query_at = fields.Datetime(
        string="Last Query", readonly=True, copy=False
    )
    binance_last_query_result = fields.Char(
        string="Query Result", readonly=True, copy=False
    )
    binance_transaction_id = fields.Char(
        string="Binance Transaction Id", readonly=True, copy=False
    )
    binance_transact_time = fields.Datetime(
        string="Paid On (Binance)", readonly=True, copy=False
    )
    binance_commission = fields.Float(digits=AMOUNT_DIGITS, readonly=True, copy=False)
    binance_pay_method = fields.Char(
        string="Binance Payment Means", readonly=True, copy=False
    )
    binance_paid_with = fields.Json(string="Paid With", readonly=True, copy=False)
    binance_paid_with_text = fields.Char(
        string="Paid With (coins)", compute="_compute_binance_paid_with_text"
    )
    binance_implied_rate = fields.Float(
        string="Implied Rate", digits=AMOUNT_DIGITS, readonly=True, copy=False
    )

    _binance_trade_no_uniq = models.Constraint(
        "unique(provider_id, binance_trade_no)",
        "The Binance order number must be unique per provider.",
    )

    def _compute_binance_paid_with_text(self):
        for tx in self:
            tx.binance_paid_with_text = ", ".join(
                f"{line.get('coin')} {line.get('amount')} @ {line.get('price')}"
                for line in (tx.binance_paid_with or [])
            )

    # === CREATION (R30) === #

    @api.model_create_multi
    def create(self, vals_list):
        txs = super().create(vals_list)
        for tx in txs:
            if tx.provider_code == const.PROVIDER_CODE and tx.operation != "refund":
                tx.binance_trade_no = utils.trade_number(
                    tx.provider_id.sudo().binance_trade_prefix or "",
                    tx.reference,
                    tx.id,
                )
        return txs

    # === MESSAGES === #

    def _binance_msg_waiting(self):
        # M5
        return self.env._("Waiting for the payment in Binance.")

    def _binance_msg_mismatch(self, expected, received):
        # M14
        return self.env._(
            "The amount or currency confirmed by Binance does not match: expected "
            "%(expected)s, received %(received)s.",
            expected=expected,
            received=received,
        )

    # === CREATING THE BINANCE ORDER (R31-R35) === #

    def _get_specific_rendering_values(self, processing_values):
        res = super()._get_specific_rendering_values(processing_values)
        if self.provider_code != const.PROVIDER_CODE:
            return res
        if not self.provider_reference and self.state == "draft":
            self._binance_create_order()
        if self.state == "error" or not self.binance_checkout_url:
            return res
        return {**res, **self._binance_redirect_values()}

    def _binance_redirect_values(self):
        """R34: the form action without its query string, and the query
        parameters as hidden inputs."""
        parts = urlsplit(self.binance_checkout_url)
        action = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
        params = parse_qsl(parts.query, keep_blank_values=True)
        return {"binance_action_url": action, "binance_params": params}

    def _binance_create_order(self):
        """R31-R33, R35: send Create Order and move to pending or error."""
        self.ensure_one()
        provider = self.provider_id.sudo()
        if not self._binance_close_previous_orders():
            # M8
            self._set_error(
                self.env._(
                    "A Binance payment for this document is already under way. Wait "
                    "a few minutes and check the document again."
                )
            )
            return
        try:
            payload = self._binance_order_payload()
        except BinanceNoRate as error:
            self._set_error(
                # M10
                self.env._(
                    "No rate is available to convert %(from_code)s to %(to_code)s.",
                    from_code=error.args[0],
                    to_code=error.args[1],
                )
            )
            return
        try:
            answer = provider._binance_post(
                const.ENDPOINT_CREATE_ORDER, payload, reference=self.reference
            )
        except utils.BinanceUnreachable:
            self._set_error(provider._binance_unreachable_message())
            return
        data = answer.data if isinstance(answer.data, dict) else {}
        if not answer.ok or not data.get("prepayId") or not data.get("checkoutUrl"):
            self._set_error(provider._binance_error_message(answer))
            return
        order_amount = utils.to_decimal(data.get("totalFee"))
        fiat_amount = utils.to_decimal(data.get("fiatAmount"))
        self.write(
            {
                "provider_reference": str(data["prepayId"]),
                "binance_checkout_url": data.get("checkoutUrl"),
                "binance_qr_content": data.get("qrContent"),
                "binance_qr_link": data.get("qrcodeLink"),
                "binance_deeplink": data.get("deeplink"),
                "binance_universal_url": data.get("universalUrl"),
                "binance_expire_at": _ms_to_datetime(data.get("expireTime")),
                "binance_order_currency": data.get("currency"),
                "binance_order_amount": float(utils.round8(order_amount))
                if order_amount is not None
                else 0.0,
                "binance_fiat_currency": data.get("fiatCurrency") or False,
                "binance_fiat_amount": float(fiat_amount)
                if fiat_amount is not None
                else 0.0,
            }
        )
        self._set_pending(state_message=self._binance_msg_waiting())

    def _binance_order_payload(self):
        """R31: the Create Order body, in Binance's field order."""
        self.ensure_one()
        provider = self.provider_id.sudo()
        base_url = provider.get_base_url().rstrip("/")
        return_url = f"{base_url}{const.RETURN_ROUTE}?ref={self.binance_trade_no}"
        payload = {
            "env": {"terminalType": "WEB"},
            "merchantTradeNo": self.binance_trade_no,
        }
        payload.update(self._binance_price_fields())
        goods_name = (
            "Pedido %s" if self._binance_has_sale_order() else "Pago %s"
        ) % self.reference
        payload["description"] = utils.clean_text(
            f"{self.company_id.name}: {self.reference}", 256
        )
        payload["goodsDetails"] = [
            {
                "goodsType": provider.binance_goods_type or "01",
                "goodsCategory": provider.binance_goods_category or "Z000",
                "referenceGoodsId": utils.clean_text(self.reference, 256),
                "goodsName": utils.clean_text(goods_name, 256),
            }
        ]
        if provider.binance_pay_codes:
            payload["supportPayCurrency"] = provider.binance_pay_codes
        payload["returnUrl"] = return_url
        payload["cancelUrl"] = return_url
        payload["passThroughInfo"] = (self.reference or "")[:512]
        payload["webhookUrl"] = f"{base_url}{const.WEBHOOK_ROUTE}"
        return payload

    def _binance_price_fields(self):
        """R22, R23: fiat-priced unless the document is in a crypto order
        currency or the business converts with its own rate."""
        provider = self.provider_id.sudo()
        document_currency = self.currency_id
        amount = utils.to_decimal(self.amount)
        crypto_codes = provider._binance_split(provider.binance_crypto_codes)
        if document_currency.name in crypto_codes:
            return {
                "orderAmount": utils.round8(amount),
                "currency": document_currency.name,
            }
        if provider.binance_pricing_mode == "local_rate":
            target = provider.binance_order_currency_id
            rate = self._binance_local_rate(target)
            return {
                "orderAmount": utils.round8(amount * rate),
                "currency": target.name,
            }
        places = Decimal(1).scaleb(-document_currency.decimal_places)
        return {
            "fiatAmount": amount.quantize(places),
            "fiatCurrency": document_currency.name,
        }

    def _binance_local_rate(self, target):
        """R22: the suite's own rate from the document currency to ``target``
        on the transaction date. Both currencies need a rate unless they are the
        company currency."""
        company = self.company_id
        when = fields.Date.context_today(self)
        source = self.currency_id
        for currency in (source, target):
            if currency == company.currency_id:
                continue
            has_rate = (
                self.env["res.currency.rate"]
                .sudo()
                .search_count(
                    [
                        ("currency_id", "=", currency.id),
                        ("name", "<=", when),
                        ("company_id", "in", (False, company.root_id.id)),
                    ],
                    limit=1,
                )
            )
            if not has_rate:
                raise BinanceNoRate(source.name, target.name)
        rate = self.env["res.currency"]._get_conversion_rate(
            source, target, company, when
        )
        try:
            return Decimal(repr(rate))
        except InvalidOperation as error:
            raise BinanceNoRate(source.name, target.name) from error

    def _binance_has_sale_order(self):
        """R31: whether a sale order is linked (the goods name says "Pedido")."""
        return "sale_order_ids" in self._fields and bool(self.sale_order_ids)

    def _binance_same_document_domain(self):
        """R35: the domain of transactions paying the same documents, or None
        when no document is linked."""
        parts = []
        for field_name in ("sale_order_ids", "invoice_ids"):
            if field_name in self._fields and self[field_name]:
                parts.append(Domain(field_name, "in", self[field_name].ids))
        if "pos_order_id" in self._fields and self.pos_order_id:
            parts.append(Domain("pos_order_id", "=", self.pos_order_id.id))
        return Domain.OR(parts) if parts else None

    def _binance_close_previous_orders(self):
        """R35: close the earlier open orders of the same documents. Return False
        when a payment is already under way."""
        document_domain = self._binance_same_document_domain()
        if document_domain is None:
            return True
        earlier = self.sudo().search(
            Domain.AND(
                [
                    [
                        ("provider_id", "=", self.provider_id.id),
                        ("state", "=", "pending"),
                        ("provider_reference", "!=", False),
                        ("operation", "!=", "refund"),
                        ("id", "!=", self.id),
                    ],
                    document_domain,
                ]
            )
        )
        provider = self.provider_id.sudo()
        for tx in earlier:
            try:
                answer = provider._binance_post(
                    const.ENDPOINT_CLOSE_ORDER,
                    {"merchantTradeNo": tx.binance_trade_no},
                    reference=tx.reference,
                )
            except utils.BinanceUnreachable:
                _logger.warning(
                    "Could not close Binance order %s.", tx.binance_trade_no
                )
                continue
            if answer.ok:
                continue
            if answer.code == "400204":
                return False
            _logger.warning(
                "Binance did not close order %(trade_no)s (code %(code)s).",
                {"trade_no": tx.binance_trade_no, "code": answer.code},
            )
        return True

    # === PROCESSING (R56, R57, R60-R64) === #

    @api.model
    def _binance_find_by_trade_no(self, trade_no):
        if not trade_no:
            return self.browse()
        return self.sudo().search(
            [
                ("binance_trade_no", "=", str(trade_no)),
                ("provider_id.code", "=", const.PROVIDER_CODE),
            ],
            limit=1,
        )

    @api.model
    def _binance_parse_member(self, value):
        """R56: a member that may be a JSON string or an object."""
        if isinstance(value, str):
            value = utils.loads(value)
        return value if isinstance(value, dict) else {}

    @api.model
    def _binance_payment_facts(self, data):
        """Normalise the order facts of a webhook ``data`` or a query answer."""
        info = self._binance_parse_member(data.get("paymentInfo"))
        amount = data.get("totalFee") if "totalFee" in data else data.get("orderAmount")
        instructions = []
        for line in info.get("paymentInstructions") or []:
            if isinstance(line, dict):
                instructions.append(
                    {
                        "coin": line.get("currency"),
                        "amount": str(line.get("amount")),
                        "price": str(line.get("price")),
                    }
                )
        return {
            "trade_no": data.get("merchantTradeNo"),
            "amount": utils.to_decimal(amount),
            "currency": data.get("currency"),
            "transaction_id": data.get("transactionId"),
            "transact_time": data.get("transactTime"),
            "commission": utils.to_decimal(data.get("commission")),
            "pay_method": info.get("payMethod"),
            "instructions": instructions,
        }

    @api.model
    def _binance_handle_notification(self, payload):
        """R56, R57: handle a webhook whose signature has been checked."""
        biz_type = payload.get("bizType")
        status = payload.get("bizStatus")
        prepay_id = payload.get("bizIdStr")
        if not prepay_id and payload.get("bizId") is not None:
            prepay_id = str(payload.get("bizId"))
        data = self._binance_parse_member(payload.get("data"))
        if biz_type == "PAY":
            tx = self._binance_find_by_trade_no(data.get("merchantTradeNo"))
            if not tx:
                _logger.warning(
                    "Binance notification for unknown order %s.",
                    data.get("merchantTradeNo"),
                )
                return
            tx._process(
                const.PROVIDER_CODE,
                {
                    "source": "webhook",
                    "status": status,
                    "prepay_id": prepay_id,
                    **self._binance_payment_facts(data),
                },
            )
        elif biz_type == "PAY_REFUND":
            self._binance_handle_refund_notification(status, prepay_id, data)
        else:
            _logger.warning("Binance notification of unknown type %s.", biz_type)

    @api.model
    def _binance_handle_refund_notification(self, status, prepay_id, data):
        _logger.info("Binance refund notification %s ignored.", status)

    def _extract_amount_data(self, payment_data):
        """R61: the amount is checked against the order currency in
        `_apply_updates`, not against the document currency."""
        if self.provider_code != const.PROVIDER_CODE:
            return super()._extract_amount_data(payment_data)
        return None

    def _apply_updates(self, payment_data):
        """R60: every source of status goes through here."""
        if self.provider_code != const.PROVIDER_CODE:
            return super()._apply_updates(payment_data)
        status = payment_data.get("status")
        prepay_id = payment_data.get("prepay_id")
        if prepay_id and str(prepay_id) != (self.provider_reference or ""):
            _logger.warning(
                "Binance order %(trade_no)s: prepay id %(got)s is not the stored "
                "%(stored)s; nothing changed.",
                {
                    "trade_no": self.binance_trade_no,
                    "got": prepay_id,
                    "stored": self.provider_reference,
                },
            )
            return
        if status:
            self.binance_status = status
        if status in const.STATUS_PAID:
            self._binance_apply_paid(payment_data)
        elif status in const.STATUS_CLOSED | const.STATUS_EXPIRED:
            if self.state == "done":
                _logger.info(
                    "Binance says %(status)s for done transaction %(ref)s; kept done.",
                    {"status": status, "ref": self.reference},
                )
                return
            if status in const.STATUS_CLOSED:
                # M11
                message = self.env._("The order was closed in Binance.")
            else:
                # M12
                message = self.env._("The order expired in Binance without being paid.")
            self._set_canceled(state_message=message)
        elif status in const.STATUS_ERROR:
            # M13
            self._set_error(self.env._("Binance reported an error on this order."))
        elif status in const.STATUS_WAITING:
            if self.state == "draft":
                self._set_pending(state_message=self._binance_msg_waiting())
        else:
            _logger.warning(
                "Binance status %(status)s for %(ref)s is not known; nothing changed.",
                {"status": status, "ref": self.reference},
            )

    def _binance_apply_paid(self, payment_data):
        """R61, R63, R64."""
        if self.state == "done":
            return
        if self.state == "cancel":
            if payment_data.get("source") == "webhook":
                confirmed, _throttled = self._binance_query_order()
                if not confirmed or confirmed.get("status") not in const.STATUS_PAID:
                    _logger.warning(
                        "Binance payment for cancelled %s not confirmed by a query.",
                        self.reference,
                    )
                    return
                payment_data = confirmed
            if not self._binance_amount_matches(payment_data):
                _logger.warning(
                    "Binance payment for cancelled %s does not match; kept cancelled.",
                    self.reference,
                )
                return
            self._binance_store_payment_facts(payment_data)
            # M15
            message = self.env._(
                "Binance confirmed a payment for an order that had been closed. "
                "Check whether the customer paid twice."
            )
            self._set_done(state_message=message, extra_allowed_states=("cancel",))
            self._log_message_on_linked_documents(message)
            return
        if not self._binance_amount_matches(payment_data):
            expected = utils.format8(
                self.binance_order_amount, self.binance_order_currency
            )
            if self.currency_id.name == self.binance_order_currency:
                # R23: a crypto-priced document must get its own amount.
                expected = utils.format8(self.amount, self.currency_id.name)
            received = utils.format8(
                payment_data.get("amount"), payment_data.get("currency")
            )
            self._set_error(self._binance_msg_mismatch(expected, received))
            return
        self._binance_store_payment_facts(payment_data)
        self._set_done()

    def _binance_amount_matches(self, payment_data):
        """R61: amount and currency equal the stored order amount and currency,
        to 8 places; for a crypto-priced document, also the document amount."""
        received = payment_data.get("amount")
        expected = utils.to_decimal(self.binance_order_amount)
        if received is None or expected is None or not self.binance_order_currency:
            return False
        if payment_data.get("currency") != self.binance_order_currency:
            return False
        if utils.round8(received) != utils.round8(expected):
            return False
        if self.currency_id.name == self.binance_order_currency:
            return utils.round8(utils.to_decimal(self.amount)) == utils.round8(received)
        return True

    def _binance_store_payment_facts(self, payment_data):
        """R61: what Binance says about the payment."""
        values = {
            "binance_transaction_id": payment_data.get("transaction_id") or False,
            "binance_pay_method": payment_data.get("pay_method") or False,
            "binance_paid_with": payment_data.get("instructions") or False,
            "binance_transact_time": _ms_to_datetime(payment_data.get("transact_time")),
        }
        commission = payment_data.get("commission")
        if commission is not None:
            values["binance_commission"] = float(commission)
        order_amount = utils.to_decimal(self.binance_order_amount)
        if self.binance_fiat_currency and order_amount:
            values["binance_implied_rate"] = float(
                utils.round8(utils.to_decimal(self.amount) / order_amount)
            )
        self.write(values)

    # === QUERIES (R40, R62, R65, R66) === #

    def _binance_note_query(self, result):
        self.write(
            {
                "binance_last_query_at": fields.Datetime.now(),
                "binance_last_query_result": (result or "")[:256],
            }
        )

    def _binance_query_order(self):
        """R62: Query Order v2. Return ``(facts, throttled)``; ``facts`` is None
        when the query failed."""
        self.ensure_one()
        provider = self.provider_id.sudo()
        try:
            answer = provider._binance_post(
                const.ENDPOINT_QUERY_ORDER,
                {"merchantTradeNo": self.binance_trade_no},
                reference=self.reference,
            )
        except utils.BinanceUnreachable:
            self._binance_note_query(provider._binance_unreachable_message())
            return None, False
        data = answer.data if isinstance(answer.data, dict) else None
        if not answer.ok or data is None:
            self._binance_note_query(provider._binance_error_message(answer))
            return None, answer.throttled
        facts = {
            "source": "query",
            "status": data.get("status"),
            "prepay_id": str(data["prepayId"]) if data.get("prepayId") else None,
            **self._binance_payment_facts(data),
        }
        self._binance_note_query(facts["status"])
        return facts, False

    def _binance_query(self):
        """R62: query the order now and process the answer."""
        self.ensure_one()
        facts, _throttled = self._binance_query_order()
        if facts:
            self._process(const.PROVIDER_CODE, facts)
        return facts

    def _binance_should_query_on_return(self):
        """R40: pending, and not queried in the last 10 seconds."""
        self.ensure_one()
        return (
            self.state == "pending"
            and self.operation != "refund"
            and self.provider_reference
            and (
                not self.binance_last_query_at
                or fields.Datetime.now() - self.binance_last_query_at
                >= RETURN_QUERY_DELAY
            )
        )

    def action_binance_query(self):
        """R66: "Query Binance"."""
        payment_utils.check_rights_on_recordset(self)
        for tx in self.sudo().filtered(
            lambda t: t.provider_code == const.PROVIDER_CODE
            and t.operation != "refund"
            and t.binance_trade_no
        ):
            tx._binance_query()
        return True

    def action_binance_close(self):
        """R66: "Close in Binance" sends Close Order and shows the answer."""
        self.ensure_one()
        payment_utils.check_rights_on_recordset(self)
        tx = self.sudo()
        provider = tx.provider_id
        try:
            answer = provider._binance_post(
                const.ENDPOINT_CLOSE_ORDER,
                {"merchantTradeNo": tx.binance_trade_no},
                reference=tx.reference,
            )
        except utils.BinanceUnreachable:
            return provider._binance_notify(
                provider._binance_unreachable_message(), "danger"
            )
        if answer.ok:
            return provider._binance_notify(
                self.env._(
                    "Binance accepted to close the order. The final state comes "
                    "with Binance's notification or the next query."
                ),
                "success",
            )
        return provider._binance_notify(
            provider._binance_error_message(answer), "danger"
        )

    @api.model
    def _binance_cron_domain(self):
        """R65: the transactions due for a query."""
        now = fields.Datetime.now()
        return [
            ("provider_id.code", "=", const.PROVIDER_CODE),
            ("state", "=", "pending"),
            ("create_date", "<", now - CRON_MIN_AGE),
            "|",
            ("binance_last_query_at", "=", False),
            ("binance_last_query_at", "<", now - CRON_REQUERY_DELAY),
            "|",
            "|",
            "|",
            ("binance_expire_at", "=", False),
            ("binance_expire_at", ">=", now - CRON_LONG_EXPIRED),
            ("binance_last_query_at", "=", False),
            ("binance_last_query_at", "<", now - CRON_LONG_EXPIRED_DELAY),
            *self._binance_cron_operation_domain(),
        ]

    @api.model
    def _binance_cron_operation_domain(self):
        return [("operation", "!=", "refund"), ("provider_reference", "!=", False)]

    @api.model
    def _cron_binance_query_pending(self):
        """R65: query pending orders, oldest first, at most 100 a run."""
        txs = self.sudo().search(
            self._binance_cron_domain(),
            order="create_date asc, id asc",
            limit=CRON_BATCH,
        )
        for tx in txs:
            if tx._binance_cron_query_one():
                _logger.info("Binance is busy; the query run stops here.")
                break
            if self.env["ir.cron"]._commit_progress(processed=1) <= 0:
                break

    def _binance_cron_query_one(self):
        """Query one transaction; return True when Binance asked to slow down."""
        self.ensure_one()
        facts, throttled = self._binance_query_order()
        if throttled:
            return True
        if facts:
            self._process(const.PROVIDER_CODE, facts)
        if (
            self.state == "pending"
            and self.binance_expire_at
            and fields.Datetime.now() - self.binance_expire_at > CRON_GIVE_UP
        ):
            # M16
            self._set_error(
                self.env._(
                    "Binance has not confirmed the final status of this order. Check "
                    "it in Binance."
                )
            )
        return False
