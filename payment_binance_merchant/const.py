# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.addons.payment.const import SENSITIVE_KEYS as PAYMENT_SENSITIVE_KEYS

PROVIDER_CODE = "binance_merchant"

# R2: values that must never reach the logs. The two headers carry the API key and
# the request signature.
SENSITIVE_KEYS = {
    "binance_api_key",
    "binance_secret_key",
    "BinancePay-Signature",
    "BinancePay-Certificate-SN",
}
PAYMENT_SENSITIVE_KEYS.update(SENSITIVE_KEYS)

DEFAULT_API_URL = "https://bpay.binanceapi.com"

ENDPOINT_CREATE_ORDER = "/binancepay/openapi/v3/order"
ENDPOINT_QUERY_ORDER = "/binancepay/openapi/v2/order/query"
ENDPOINT_CLOSE_ORDER = "/binancepay/openapi/order/close"
ENDPOINT_REFUND = "/binancepay/openapi/order/refund"
ENDPOINT_QUERY_REFUND = "/binancepay/openapi/order/refund/query"
ENDPOINT_CERTIFICATES_NEW = "/binancepay/openapi/certificates-new"
ENDPOINT_CERTIFICATES_OLD = "/binancepay/openapi/certificates"

RETURN_ROUTE = "/payment/binance_merchant/return"
WEBHOOK_ROUTE = "/payment/binance_merchant/webhook"
PAY_ROUTE = "/payment/binance_merchant/pay"  # R80 (S3)
STATE_ROUTE = "/payment/binance_merchant/state"  # R80 (S3)
QR_SIZE = 240  # pixels

REQUEST_TIMEOUT = 10  # seconds

# R20, Appendix A.9: snapshot of Binance's public list of fiat currencies accepted
# as `fiatCurrency`, taken on 31 December 2026. Later additions go in the provider
# field "Extra fiat currencies".
FIAT_CODES = frozenset(
    """
    AED AFN ALL AOA ARS AUD AZN BAM BDT BHD BIF BND BOB BRL BSD BWP BZD CAD CDF CHF
    CLP CNY COP CRC CVE DJF DOP DZD EGP ERN EUR GBP GHS GMD GNF GTQ HKD HNL HTG IDR
    INR IQD JMD JOD JPY KES KGS KHR KMF KWD KYD KZT LAK LBP LKR LRD LYD MAD MDL MGA
    MKD MMK MNT MRU MWK MXN MZN NAD NIO NPR NZD OMR PAB PEN PGK PHP PKR PYG QAR RSD
    RUB RWF SAR SDG SGD SOS THB TJS TMT TND TRY TTD TWD TZS UAH UGX USD UZS VES VND
    XAF XOF YER ZAR ZMW
    """.split()
)

DEFAULT_CRYPTO_CODES = "USDT,USDC,BNB,BTC"

# R31, Appendix A.3: the goods categories Binance defines.
GOODS_CATEGORIES = [
    ("0000", "Electronics and computers"),
    ("1000", "Books, music and films"),
    ("2000", "Home, garden and tools"),
    ("3000", "Clothes, shoes and bags"),
    ("4000", "Toys, children and babies"),
    ("5000", "Cars and car accessories"),
    ("6000", "Games and top-ups"),
    ("7000", "Entertainment and collectibles"),
    ("8000", "Jewellery"),
    ("9000", "Home services"),
    ("A000", "Beauty"),
    ("B000", "Pharmacy"),
    ("C000", "Sport and outdoors"),
    ("D000", "Food, groceries and health"),
    ("E000", "Pets"),
    ("F000", "Industry and science"),
    ("Z000", "Other"),
]

# Payment transaction states after which the payment page has nothing to show.
FINAL_STATES = {"authorized", "done", "cancel", "error"}

# R60: Binance statuses, by the transaction state they lead to.
STATUS_PAID = {"PAY_SUCCESS", "PAID", "REFUNDING", "REFUNDED", "FULL_REFUNDED"}
STATUS_CLOSED = {"PAY_CLOSED", "CANCELED"}
STATUS_EXPIRED = {"EXPIRED"}
STATUS_ERROR = {"ERROR", "PAY_FAIL"}
STATUS_WAITING = {"INITIAL", "PENDING"}

# R72, R75, R76: refund statuses.
REFUND_DONE = {"REFUNDED", "REFUND_SUCCESS"}
REFUND_WAITING = {"INITIAL", "PENDING", "REFUND_PENDING"}
REFUND_FAILED = {"CANCELLED", "REFUND_FAIL", "REFUND_REJECTED"}

# R10: the countries of Binance's list of prohibited countries (5 January 2026)
# that exist as res.country records.
PROHIBITED_COUNTRY_XMLIDS = (
    "base.us",
    "base.ca",
    "base.nl",
    "base.cu",
    "base.kp",
    "base.ir",
)
PROHIBITED_LIST_URL = "https://www.binance.com/en/legal/list-of-prohibited-countries"
MERCHANT_API_DOCS_URL = (
    "https://developers.binance.com/en/docs/products/binance-pay-merchant/introduction"
)
