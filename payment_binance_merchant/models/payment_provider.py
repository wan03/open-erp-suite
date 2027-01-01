# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import re
import time
from datetime import timedelta

import requests

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.misc import format_date

from odoo.addons.payment.logging import get_payment_logger

from .. import const, utils

_logger = get_payment_logger(__name__, sensitive_keys=const.SENSITIVE_KEYS)

PREFIX_RE = re.compile(r"^[A-Za-z0-9]{1,6}$")
COIN_LIST_RE = re.compile(r"^[A-Z0-9]+(,[A-Z0-9]+)*$")
FIAT_LIST_RE = re.compile(r"^[A-Z]{3}(,[A-Z]{3})*$")
UNKNOWN_SERIAL_REFRESH_DELAY = timedelta(seconds=60)  # R53


class BinanceAnswer:
    """What Binance answered to one call: the HTTP status and the parsed body
    (an empty dict if it is not a JSON object)."""

    def __init__(self, http_status, content):
        self.http_status = http_status
        self.content = content if isinstance(content, dict) else {}

    @property
    def ok(self):
        """Appendix A.1: HTTP 200, status SUCCESS and code 000000."""
        return (
            self.http_status == 200
            and self.content.get("status") == "SUCCESS"
            and str(self.content.get("code", "000000")) == "000000"
        )

    @property
    def code(self):
        code = self.content.get("code")
        return str(code) if code is not None else None

    @property
    def data(self):
        return self.content.get("data")

    @property
    def throttled(self):
        """R65: HTTP 429 or 5xx."""
        return self.http_status == 429 or self.http_status >= 500


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    code = fields.Selection(
        selection_add=[(const.PROVIDER_CODE, "Binance Pay")],
        ondelete={const.PROVIDER_CODE: "set default"},
    )
    # R2: credentials.
    binance_api_key = fields.Char(
        string="Binance API Key",
        help="Sent to Binance as the certificate serial header of every request.",
        required_if_provider=const.PROVIDER_CODE,
        copy=False,
        groups="base.group_system",
    )
    binance_secret_key = fields.Char(
        string="Secret Key",
        help="Signs every request sent to Binance.",
        required_if_provider=const.PROVIDER_CODE,
        copy=False,
        groups="base.group_system",
    )
    # R3, R4.
    binance_trade_prefix = fields.Char(
        string="Order Prefix",
        default=lambda self: self._default_binance_trade_prefix(),
        help="Starts every order number sent to Binance, so that two databases "
        "sharing one merchant account never send the same number.",
    )
    binance_api_url = fields.Char(
        string="API URL",
        default=const.DEFAULT_API_URL,
    )
    # R20-R24: currencies and coins.
    binance_pricing_mode = fields.Selection(
        string="Binance Order Price",
        selection=[
            ("binance", "Binance converts the document currency"),
            ("local_rate", "Convert here to a crypto currency"),
        ],
        default="binance",
        required=True,
    )
    binance_order_currency_id = fields.Many2one(
        string="Order Crypto Currency",
        comodel_name="res.currency",
        context={"active_test": False},
        help="The crypto currency the document amount is converted to, with this "
        "database's own rate.",
    )
    binance_crypto_codes = fields.Char(
        string="Order Crypto Currencies",
        default=const.DEFAULT_CRYPTO_CODES,
        help="Crypto currencies a Binance order may be priced in, as upper-case codes "
        "separated by commas.",
    )
    binance_extra_fiat_codes = fields.Char(
        string="Extra Fiat Currencies",
        help="Fiat currencies Binance added after this module's list was taken, as "
        "upper-case ISO codes separated by commas.",
    )
    binance_pay_codes = fields.Char(
        string="Allowed Payment Coins",
        help="Coins the customer may pay with, as upper-case codes separated by "
        "commas. Leave empty to allow every coin Binance supports.",
    )
    binance_goods_type = fields.Selection(
        string="Goods Type",
        selection=[("01", "Physical goods"), ("02", "Digital goods or services")],
        default="01",
    )
    binance_goods_category = fields.Selection(
        string="Goods Category",
        selection=const.GOODS_CATEGORIES,
        default="Z000",
    )
    # R80 (S3): where the customer pays.
    binance_checkout_page = fields.Selection(
        string="Payment Screen",
        selection=[
            ("binance", "Binance's page"),
            ("own", "Own page with QR code"),
        ],
        default="binance",
        required=True,
        help="Binance's page sends the customer to Binance's checkout. The own page "
        "stays on this website and shows a QR code, a button to open the Binance app "
        "and a link to Binance's web checkout.",
    )
    # R53: certificate store.
    binance_cert_new = fields.Json(
        string="New Certificates", copy=False, groups="base.group_system"
    )
    binance_cert_old = fields.Json(
        string="Old Certificates", copy=False, groups="base.group_system"
    )
    binance_cert_refreshed_at = fields.Datetime(
        string="Certificates Refreshed On", copy=False, readonly=True
    )
    # R10: eligibility notice data.
    binance_prohibited_country_ids = fields.Many2many(
        string="Countries Prohibited by Binance",
        comodel_name="res.country",
        relation="payment_provider_binance_prohibited_country_rel",
        column1="provider_id",
        column2="country_id",
    )
    binance_prohibited_regions = fields.Char(
        string="Prohibited Regions", translate=True
    )
    binance_prohibited_list_date = fields.Date(string="Binance List Date")
    binance_prohibited_checked_on = fields.Date(string="List Checked On")
    binance_prohibited_list_url = fields.Char(string="Link to the List")
    binance_prohibited_pdf_url = fields.Char(string="List Document")
    binance_eligibility_note = fields.Html(
        string="Binance Requirements", translate=True, sanitize=True
    )
    # R15: setup decisions.
    binance_decision_ids = fields.One2many(
        string="Decisions",
        comodel_name="payment.provider.decision",
        inverse_name="provider_id",
        readonly=True,
    )
    binance_country_warning = fields.Char(
        string="Country Warning", compute="_compute_binance_warnings"
    )
    binance_list_changed_warning = fields.Char(
        string="List Change Warning", compute="_compute_binance_warnings"
    )
    binance_eligibility_confirmed = fields.Boolean(
        string="Requirements Confirmed", compute="_compute_binance_warnings"
    )

    # === DEFAULTS AND COMPUTES === #

    @api.model
    def _default_binance_trade_prefix(self):
        """R3: the first 4 characters of the database uuid, in upper case."""
        uuid = self.env["ir.config_parameter"].sudo().get_param("database.uuid") or ""
        return re.sub(r"[^A-Za-z0-9]", "", uuid)[:4].upper() or "OES"

    @api.depends(
        "code",
        "state",
        "company_id.country_id",
        "binance_prohibited_country_ids",
        "binance_prohibited_list_date",
        "binance_decision_ids",
    )
    def _compute_binance_warnings(self):
        for provider in self:
            country_warning = list_warning = False
            confirmed = False
            if provider.code == const.PROVIDER_CODE:
                country = provider.company_id.country_id
                if country and country in provider.binance_prohibited_country_ids:
                    # M2
                    country_warning = self.env._(
                        "Your company's country (%(country)s) is on Binance's list "
                        "of prohibited countries dated %(date)s. Check with Binance "
                        "before you use this provider.",
                        country=country.name,
                        date=format_date(
                            self.env, provider.binance_prohibited_list_date
                        ),
                    )
                acknowledgement = provider._binance_eligibility_decision()
                confirmed = bool(
                    acknowledgement
                    and acknowledgement.list_date
                    == provider.binance_prohibited_list_date
                )
                if acknowledgement and not confirmed and provider.state == "enabled":
                    # M3
                    list_warning = self.env._(
                        "Binance's list of prohibited countries has changed. "
                        "Confirm Binance's requirements again."
                    )
            provider.binance_country_warning = country_warning
            provider.binance_list_changed_warning = list_warning
            provider.binance_eligibility_confirmed = confirmed

    def _binance_eligibility_decision(self):
        """R12: the acknowledgement in force, if any."""
        self.ensure_one()
        if not self.id:
            return self.env["payment.provider.decision"]
        return (
            self.env["payment.provider.decision"]
            .sudo()
            .search(
                [
                    ("provider_id", "=", self.id),
                    ("topic", "=", "binance_eligibility"),
                    ("option", "=", "confirmed"),
                    ("superseded_by_id", "=", False),
                ],
                limit=1,
            )
        )

    def _compute_feature_support_fields(self):
        """R6: no tokens, no manual capture, no express checkout. R70: full and
        partial refunds."""
        res = super()._compute_feature_support_fields()
        self.filtered(lambda p: p.code == const.PROVIDER_CODE).update(
            {
                "support_tokenization": False,
                "support_manual_capture": False,
                "support_express_checkout": False,
                "support_refund": "partial",
            }
        )
        return res

    @api.depends("code", "binance_extra_fiat_codes", "binance_crypto_codes")
    def _compute_available_currency_ids(self):
        """R20: recompute the available currencies when the code lists change."""
        return super()._compute_available_currency_ids()

    def _get_supported_currencies(self):
        """R20: Binance's fiat list, the extra fiat codes and the crypto codes."""
        supported = super()._get_supported_currencies()
        if self.code != const.PROVIDER_CODE:
            return supported
        codes = self._binance_supported_codes()
        return supported.filtered(lambda currency: currency.name in codes)

    def _binance_supported_codes(self):
        self.ensure_one()
        return (
            set(const.FIAT_CODES)
            | self._binance_split(self.binance_extra_fiat_codes)
            | self._binance_split(self.binance_crypto_codes)
        )

    @staticmethod
    def _binance_split(codes):
        return {code for code in (codes or "").split(",") if code}

    def _get_default_payment_method_codes(self):
        """R7"""
        self.ensure_one()
        if self.code != const.PROVIDER_CODE:
            return super()._get_default_payment_method_codes()
        return {const.PROVIDER_CODE}

    # === CONSTRAINTS === #

    @api.constrains("code", "binance_trade_prefix")
    def _check_binance_trade_prefix(self):
        for provider in self.filtered(lambda p: p.code == const.PROVIDER_CODE):
            if not PREFIX_RE.match(provider.binance_trade_prefix or ""):
                # M1
                raise ValidationError(
                    self.env._("The order prefix must have 1 to 6 letters or digits.")
                )

    @api.constrains("code", "binance_api_url")
    def _check_binance_api_url(self):
        for provider in self.filtered(lambda p: p.code == const.PROVIDER_CODE):
            if not (provider.binance_api_url or "").startswith("https://"):
                raise ValidationError(
                    self.env._("The Binance API URL must start with https://.")
                )

    @api.constrains("code", "binance_pay_codes", "binance_crypto_codes")
    def _check_binance_coin_lists(self):
        for provider in self.filtered(lambda p: p.code == const.PROVIDER_CODE):
            for codes in (provider.binance_pay_codes, provider.binance_crypto_codes):
                if codes and (not COIN_LIST_RE.match(codes) or len(codes) > 1024):
                    # M4
                    raise ValidationError(
                        self.env._(
                            "List the coins as upper-case codes separated by commas, "
                            "for example USDT,BTC."
                        )
                    )

    @api.constrains("code", "binance_extra_fiat_codes")
    def _check_binance_fiat_codes(self):
        for provider in self.filtered(lambda p: p.code == const.PROVIDER_CODE):
            codes = provider.binance_extra_fiat_codes
            if codes and not FIAT_LIST_RE.match(codes):
                raise ValidationError(
                    self.env._(
                        "List the extra fiat currencies as upper-case ISO codes "
                        "separated by commas, for example ISK,NOK."
                    )
                )

    @api.constrains(
        "code",
        "binance_pricing_mode",
        "binance_order_currency_id",
        "binance_crypto_codes",
    )
    def _check_binance_local_rate(self):
        for provider in self.filtered(
            lambda p: p.code == const.PROVIDER_CODE
            and p.binance_pricing_mode == "local_rate"
        ):
            currency = provider.binance_order_currency_id
            if not currency or currency.name not in self._binance_split(
                provider.binance_crypto_codes
            ):
                raise ValidationError(
                    self.env._(
                        "To convert here, choose an order crypto currency that is in "
                        "the list of order crypto currencies."
                    )
                )

    # === CRUD === #

    @api.model_create_multi
    def create(self, vals_list):
        providers = super().create(vals_list)
        providers.filtered(lambda p: p.state == "enabled")._binance_check_can_enable()
        return providers

    def write(self, vals):
        if vals.get("state") == "enabled":
            self.filtered(lambda p: p.state != "enabled")._binance_check_can_enable(
                code=vals.get("code")
            )
        return super().write(vals)

    def _binance_check_can_enable(self, code=None):
        """R12: no move to enabled without the eligibility acknowledgement for
        the current list date."""
        for provider in self:
            if (code or provider.code) != const.PROVIDER_CODE:
                continue
            decision = provider._binance_eligibility_decision()
            if (
                not decision
                or decision.list_date != provider.binance_prohibited_list_date
            ):
                raise UserError(
                    self.env._(
                        "Confirm Binance's requirements (the eligibility tab) before "
                        "you enable Binance Pay."
                    )
                )

    # === SETUP DECISIONS (R15, R16) === #

    def _get_decision_topics(self):
        """Return the setup decision topics of this provider.

        A topic is ``{key: {"title": str, "options": [(key, label, sources)]}}``.
        Other modules add their own topics by extending this method.
        """
        self.ensure_one()
        topics = {}
        if self.code == const.PROVIDER_CODE:
            sources = "\n".join(
                filter(
                    None,
                    (
                        self.binance_prohibited_list_url,
                        self.binance_prohibited_pdf_url,
                        const.MERCHANT_API_DOCS_URL,
                    ),
                )
            )
            topics["binance_eligibility"] = {
                "title": self.env._("Binance's requirements"),
                "options": [
                    (
                        "confirmed",
                        self.env._(
                            "We hold an approved Binance merchant account and have "
                            "read the notice"
                        ),
                        sources,
                    )
                ],
            }
            topics["binance_country_filter"] = {
                "title": self.env._("Countries on Binance's list"),
                "options": [
                    (
                        "applied",
                        self.env._("Listed countries left out of the countries"),
                        self.binance_prohibited_list_url or "",
                    )
                ],
            }
        return topics

    def action_open_decision_form(self):
        """R16: open the form of the topic given in the context."""
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(self.env._("Only administrators make setup decisions."))
        topic_key = self.env.context.get("decision_topic")
        topic = self._get_decision_topics().get(topic_key)
        if not topic:
            raise UserError(self.env._("This setup decision is not known."))
        wizard = self.env["payment.provider.decision.wizard"].create(
            {
                "provider_id": self.id,
                "topic": topic_key,
                "topic_title": topic["title"],
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "sequence": sequence,
                            "option": key,
                            "label": label,
                            "sources": sources,
                        },
                    )
                    for sequence, (key, label, sources) in enumerate(topic["options"])
                ],
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": topic["title"],
            "res_model": wizard._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_binance_exclude_countries(self):
        """R13: every country except the listed ones; recorded as a decision."""
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(self.env._("Only administrators make setup decisions."))
        countries = self.env["res.country"].search(
            [("id", "not in", self.binance_prohibited_country_ids.ids)]
        )
        self.available_country_ids = countries
        self.env["payment.provider.decision"]._record(
            self, "binance_country_filter", "applied"
        )
        return True

    # === BINANCE API === #

    def _binance_post(self, endpoint, payload, reference=None):
        """Send one signed call (R32) and return a :class:`BinanceAnswer`.

        :raise utils.BinanceUnreachable: on a network error or a timeout.
        """
        self.ensure_one()
        provider = self.sudo()
        body = utils.dumps(payload).encode()
        timestamp = str(int(time.time() * 1000))
        nonce = utils.make_nonce()
        headers = {
            "Content-Type": "application/json",
            "BinancePay-Timestamp": timestamp,
            "BinancePay-Nonce": nonce,
            "BinancePay-Certificate-SN": provider.binance_api_key or "",
            "BinancePay-Signature": utils.sign_request(
                provider.binance_secret_key or "", timestamp, nonce, body
            ),
        }
        url = (provider.binance_api_url or const.DEFAULT_API_URL).rstrip("/") + endpoint
        log_values = {"url": url, "ref": reference or f"provider {self.id}"}
        _logger.info(
            "Sending Binance request to %(url)s for %(ref)s.\n%(payload)s\n%(headers)s",
            dict(log_values, payload=payload, headers=headers),
        )
        try:
            response = requests.post(
                url, data=body, headers=headers, timeout=const.REQUEST_TIMEOUT
            )
        except requests.exceptions.RequestException as error:
            _logger.warning(
                "Binance could not be reached at %(url)s for %(ref)s: %(error)s",
                dict(log_values, error=type(error).__name__),
            )
            raise utils.BinanceUnreachable() from error
        try:
            content = utils.loads(response.text)
        except ValueError:
            content = None
        _logger.info(
            "Binance answered HTTP %(status)s from %(url)s for %(ref)s.\n%(content)s",
            dict(
                log_values,
                status=response.status_code,
                content=content if content is not None else response.text[:500],
            ),
        )
        return BinanceAnswer(response.status_code, content)

    def _binance_error_texts(self):
        """Appendix A.6: our messages for Binance's result codes, by code. 400003
        takes the server's UTC time as %s."""
        return {
            "400000": self.env._("Binance had an unknown error. Try again later."),
            "400001": self.env._("Binance did not accept the format of the request."),
            "400002": self.env._("The signature is not valid: check the secret key."),
            "400003": self.env._(
                "The server clock is not in step with Binance (server UTC time: %s)."
            ),
            "400004": self.env._(
                "The API key is not valid, or its IP restriction does not include this "
                "server."
            ),
            "400005": self.env._("The API key has a format that is not valid."),
            "400006": self.env._("Binance did not accept the HTTP method."),
            "400007": self.env._("Binance did not accept the content type."),
            "400008": self.env._("Binance did not accept the body of the request."),
            "400100": self.env._("A required value is missing or badly formed."),
            "400101": self.env._("A value has a length or format that is not valid."),
            "400102": self.env._(
                "A value is out of the allowed range (for example, a currency that "
                "Binance does not accept)."
            ),
            "400103": self.env._("A value contains characters that are not allowed."),
            "400104": self.env._("The request is too large."),
            "400201": self.env._("The order number is not valid or was already used."),
            "400202": self.env._("Binance cannot find the order."),
            "400203": self.env._(
                "The merchant account does not allow this operation; check its status "
                "in Binance."
            ),
            "400204": self.env._(
                "The order cannot be closed because it is already paid or a payment is "
                "under way."
            ),
            "400206": self.env._(
                "The sub-merchant does not exist or is not available."
            ),
            "400601": self.env._("Binance cannot find the account."),
            "400602": self.env._("Binance cannot find the payment."),
            "400603": self.env._("The payment has already expired."),
            "400604": self.env._("The transaction does not exist or is not valid."),
            "400605": self.env._("The refund amount has too many decimals."),
            "400606": self.env._(
                "The API key is not allowed to make refunds. Turn the permission on in "
                "Binance's merchant portal."
            ),
            "400607": self.env._(
                "This order has already had the most refunds allowed."
            ),
            "400608": self.env._("The refund amount is not valid."),
            "400609": self.env._("The amount of the last refund is not valid."),
            "400610": self.env._(
                "The refund is over your limit; an administrator must approve it in "
                "Binance."
            ),
            "400611": self.env._(
                "There is not enough balance in Binance for the refund."
            ),
            "400612": self.env._(
                "The payment is still being processed; try again later."
            ),
        }

    def _binance_error_message(self, answer):
        """R33: the message for a failed answer: Appendix A.6, else M6."""
        code = answer.code
        texts = self._binance_error_texts()
        if code in texts:
            message = texts[code]
            if code == "400003":
                return message % fields.Datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            return message
        return self.env._(
            "Binance rejected the order (code %(code)s): %(message)s",
            code=code or answer.http_status,
            message=answer.content.get("errorMessage")
            or answer.content.get("errorData")
            or "",
        )

    def _binance_unreachable_message(self):
        # M7
        return self.env._("Binance could not be reached. Try again in a few minutes.")

    # === CONNECTION TEST (R5) === #

    def action_binance_test_connection(self):
        self.ensure_one()
        try:
            answer = self._binance_post(const.ENDPOINT_CERTIFICATES_NEW, {})
        except utils.BinanceUnreachable:
            return self._binance_notify(self._binance_unreachable_message(), "danger")
        if not answer.ok:
            return self._binance_notify(self._binance_error_message(answer), "danger")
        certificates = self._binance_parse_certificates(answer.data)
        self._binance_store_certificates(new=certificates)
        if certificates:
            message = self.env._(
                "Connected to Binance: %(count)s certificate(s) received. Binance "
                "has turned the new certificate on.",
                count=len(certificates),
            )
        else:
            message = self.env._(
                "Connected to Binance: %(count)s certificate(s) received. Binance "
                "has not turned the new certificate on yet.",
                count=0,
            )
        return self._binance_notify(message, "success")

    def _binance_notify(self, message, kind):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"message": message, "type": kind, "sticky": kind != "success"},
        }

    # === CERTIFICATE STORE (R52, R53) === #

    @staticmethod
    def _binance_parse_certificates(data):
        """R53: a map serial -> PEM; a single object counts as a list of one."""
        if isinstance(data, dict):
            data = [data]
        result = {}
        for item in data or []:
            if not isinstance(item, dict):
                continue
            serial, pem = item.get("certSerial"), item.get("certPublic")
            if serial and pem:
                result[str(serial)] = str(pem)
        return result

    def _binance_store_certificates(self, new=None, old=None):
        values = {"binance_cert_refreshed_at": fields.Datetime.now()}
        if new is not None:
            values["binance_cert_new"] = new
        if old is not None:
            values["binance_cert_old"] = old
        self.sudo().write(values)

    def _binance_refresh_certificates(self, kinds=("new", "old")):
        """Fetch the platform certificates; return True if every call worked."""
        self.ensure_one()
        endpoints = {
            "new": const.ENDPOINT_CERTIFICATES_NEW,
            "old": const.ENDPOINT_CERTIFICATES_OLD,
        }
        values = {}
        success = True
        for kind in kinds:
            try:
                answer = self._binance_post(endpoints[kind], {})
            except utils.BinanceUnreachable:
                success = False
                continue
            if answer.ok:
                values[kind] = self._binance_parse_certificates(answer.data)
            else:
                success = False
                _logger.warning(
                    "Binance refused the %(kind)s certificate query (code %(code)s).",
                    {"kind": kind, "code": answer.code},
                )
        # The refresh time counts even after a failure, so that an unknown serial
        # never makes more than one call a minute.
        self._binance_store_certificates(**values)
        return success

    @api.model
    def _binance_store_providers(self):
        """R53: every enabled or test Binance provider, by sequence."""
        return (
            self.sudo()
            .search(
                [
                    ("code", "=", const.PROVIDER_CODE),
                    ("state", "in", ("enabled", "test")),
                ]
            )
            .sorted(lambda p: (p.sequence, p.id))
        )

    @api.model
    def _binance_known_certificates(self, kind):
        field = "binance_cert_new" if kind == "new" else "binance_cert_old"
        known = {}
        for provider in self._binance_store_providers():
            known.update(provider[field] or {})
        return known

    @api.model
    def _binance_find_public_key(self, serial, kind):
        """R53: find the key of ``serial``; refresh at most once a minute, and
        at most once for this call. Serials are never matched by position."""
        if not serial:
            return None
        known = self._binance_known_certificates(kind)
        if serial in known:
            return known[serial]
        providers = self._binance_store_providers()
        if not providers:
            return None
        refreshed = [
            p.binance_cert_refreshed_at
            for p in providers
            if p.binance_cert_refreshed_at
        ]
        if (
            refreshed
            and fields.Datetime.now() - max(refreshed) < UNKNOWN_SERIAL_REFRESH_DELAY
        ):
            _logger.warning(
                "Binance webhook with unknown certificate serial %s; the store was "
                "refreshed less than a minute ago.",
                serial,
            )
            return None
        providers[0]._binance_refresh_certificates(kinds=(kind,))
        return self._binance_known_certificates(kind).get(serial)

    @api.model
    def _binance_new_certificates_on(self):
        """R52: Binance has turned the new certificates on for this merchant."""
        return bool(self._binance_known_certificates("new"))

    @api.model
    def _cron_binance_refresh_certificates(self):
        """R53: refresh every store daily."""
        for provider in self._binance_store_providers():
            provider._binance_refresh_certificates()
