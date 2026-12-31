# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of the Kraken tests (spec, "Kraken connector (M4)", tests
39 to 47) and a fake Kraken that follows the published Spot REST protocol
(R89): JSON ``{"error": [...], "result": {...}}``, public calls by GET,
private calls by POST with ``API-Key``, ``API-Sign`` and an increasing
``nonce``. Every name, key and amount is fictional; the secret is the
example Kraken publishes for its signature (R69)."""

import base64
import copy
import hashlib
import hmac
import json
from urllib.parse import parse_qsl, urlsplit

from odoo import Command

from odoo.addons.account_crypto_conversion.tests.common import CryptoConversionCommon

SECRET = (
    "kQH5HW/8p1uGOVjbgWA7FunAmGO8lsSUXNsu3eow76sz84Q18fWxnyRzBHCd3pd5nE9qa99HAZtuZuj6"
    "F1huXg=="
)
KEY = "clave-ejemplo"
# 1800021600000 ms (test 40): 2027-01-15 14:00:00 UTC, 10:00 in Santo Domingo
KRAKEN_NOW = "2027-01-15 14:00:00"
NOW_MS = 1800021600000
ORDER = "OQCLML-BW3P3-BUCMWZ"
TRADE = "TCCCTY-WE2O6-P3NB37"

ASSETS = {
    "XXBT": {
        "aclass": "currency",
        "altname": "XBT",
        "decimals": 10,
        "display_decimals": 5,
        "status": "enabled",
    },
    "ZUSD": {
        "aclass": "currency",
        "altname": "USD",
        "decimals": 4,
        "display_decimals": 2,
        "status": "enabled",
    },
}
PAIRS = {
    "XXBTZUSD": {
        "altname": "XBTUSD",
        "wsname": "XBT/USD",
        "aclass_base": "currency",
        "base": "XXBT",
        "aclass_quote": "currency",
        "quote": "ZUSD",
        "pair_decimals": 1,
        "cost_decimals": 5,
        "lot_decimals": 8,
        "lot_multiplier": 1,
        "ordermin": "0.00005",
        "costmin": "0.5",
        "tick_size": "0.1",
        "status": "online",
    }
}
PERMISSIONS = [
    "query-funds",
    "query-open-trades",
    "query-closed-trades",
    "modify-trades",
    "query-ledger",
]


class FakeResponse:
    def __init__(self, payload=None, status_code=200, text=None):
        self.status_code = status_code
        self.text = text if text is not None else json.dumps(payload)

    def json(self):
        return json.loads(self.text)


def expected_sign(path, nonce, body, secret=SECRET):
    """Kraken's signature, written here apart from the module so that the
    fake checks it the way the exchange does."""
    digest = hashlib.sha256((str(nonce) + body).encode()).digest()
    mac = hmac.new(base64.b64decode(secret), path.encode() + digest, hashlib.sha512)
    return base64.b64encode(mac.digest()).decode()


def order(status, vol="0.00200000", vol_exec="0.00200000", **extra):
    """An order as QueryOrders, OpenOrders and ClosedOrders show it."""
    values = {
        "refid": None,
        "userref": 0,
        "status": status,
        "opentm": 1800021600.1,
        "starttm": 0,
        "expiretm": 0,
        "descr": {
            "pair": "XBTUSD",
            "type": "sell",
            "ordertype": "limit",
            "price": "49500.0",
            "price2": "0",
            "leverage": "none",
            "order": "sell 0.00200000 XBTUSD @ limit 49500.0",
            "close": "",
        },
        "vol": vol,
        "vol_exec": vol_exec,
        "cost": "100.00000",
        "fee": "0.40000",
        "price": "50000.0",
        "stopprice": "0.00000",
        "limitprice": "0.00000",
        "misc": "",
        "oflags": "fciq",
        "trades": [TRADE],
    }
    if status in ("closed", "canceled", "expired"):
        values["closetm"] = 1800021660.0
    values.update(extra)
    return values


def trade(ref=TRADE, order_ref=ORDER, vol="0.00200000", fee="0.40000"):
    return {
        ref: {
            "ordertxid": order_ref,
            "postxid": "TKH2SE-M7IF5-CFI7LT",
            "pair": "XXBTZUSD",
            "time": 1800021660.0,
            "type": "sell",
            "ordertype": "limit",
            "price": "50000.0",
            "cost": "100.00000",
            "fee": fee,
            "vol": vol,
            "margin": "0.00000",
            "misc": "",
        }
    }


class FakeKraken:
    """Answers like Kraken's Spot REST API and records every request.

    ``answers[name]`` is the ``result`` of an endpoint, a callable taking
    the request and returning a result, a ``FakeResponse``, a list of Kraken
    error strings wrapped in ``Errors``, or an exception to raise."""

    def __init__(self):
        self.requests = []
        self.answers = {}
        self.last_nonce = 0
        self.assets = copy.deepcopy(ASSETS)
        self.pairs = copy.deepcopy(PAIRS)
        self.permissions = list(PERMISSIONS)
        self.ip_allowlist = ["203.0.113.10"]

    # ------------------------------------------------------------------
    def __call__(self, account, method, url, params=None, data=None, **kwargs):
        parts = urlsplit(url)
        body = data if isinstance(data, str) else (data or b"").decode()
        request = {
            "method": method,
            "url": url,
            "base": f"{parts.scheme}://{parts.netloc}",
            "path": parts.path,
            "name": parts.path.rsplit("/", 1)[-1],
            "params": dict(params or {}),
            "body": body,
            "fields": dict(parse_qsl(body)) if body else {},
            "headers": dict(kwargs.get("headers") or {}),
            "timeout": kwargs.get("timeout"),
        }
        self.requests.append(request)
        if parts.path.startswith("/0/private/"):
            if method != "POST":
                return self.errors("EGeneral:Invalid arguments")
            refused = self.authenticate(request)
            if refused:
                return self.errors(refused)
        elif method != "GET":
            return self.errors("EGeneral:Invalid arguments")
        answer = self.answers.get(request["name"])
        if answer is None:
            answer = getattr(self, "default_" + request["name"], None)
            if answer is None:
                return self.errors("EGeneral:Unknown method")
        if callable(answer) and not isinstance(answer, type):
            answer = answer(request)
        if isinstance(answer, BaseException) or (
            isinstance(answer, type) and issubclass(answer, BaseException)
        ):
            raise answer
        if isinstance(answer, FakeResponse):
            return answer
        if isinstance(answer, Errors):
            return self.errors(*answer)
        return FakeResponse({"error": [], "result": answer})

    @staticmethod
    def errors(*errors):
        return FakeResponse({"error": list(errors)})

    def authenticate(self, request):
        headers = request["headers"]
        if headers.get("API-Key") != KEY:
            return "EAPI:Invalid key"
        body = request["body"]
        if not body.startswith("nonce="):
            return "EAPI:Invalid nonce"
        nonce = request["fields"]["nonce"]
        if headers.get("API-Sign") != expected_sign(request["path"], nonce, body):
            return "EAPI:Invalid signature"
        if int(nonce) <= self.last_nonce:
            return "EAPI:Invalid nonce"
        self.last_nonce = int(nonce)
        return None

    def calls(self, name):
        return [request for request in self.requests if request["name"] == name]

    def paths(self):
        return {request["path"] for request in self.requests}

    # ------------------------------------------------------------------
    # default answers, shaped as Kraken's published examples
    def default_Assets(self, request):
        wanted = request["params"].get("asset")
        if not wanted:
            return copy.deepcopy(self.assets)
        names = wanted.split(",")
        return {
            key: value
            for key, value in self.assets.items()
            if key in names or value["altname"] in names
        }

    def default_AssetPairs(self, request):
        wanted = request["params"].get("pair")
        if not wanted:
            return copy.deepcopy(self.pairs)
        result = {}
        for name in wanted.split(","):
            found = {
                key: value
                for key, value in self.pairs.items()
                if name in (key, value["altname"])
            }
            if not found:
                return Errors("EQuery:Unknown asset pair")
            result.update(copy.deepcopy(found))
        return result

    def default_Ticker(self, request):
        return {
            "XXBTZUSD": {
                "a": ["50010.0", "1", "1.000"],
                "b": ["50000.0", "1", "1.000"],
                "c": ["50005.0", "0.00100000"],
                "v": ["10.0", "20.0"],
                "p": ["50002.0", "50001.0"],
                "t": [100, 200],
                "l": ["49000.0", "48000.0"],
                "h": ["51000.0", "52000.0"],
                "o": "50001.0",
            }
        }

    def default_GetApiKeyInfo(self, request):
        return {
            "name": "clave-ejemplo",
            "permissions": list(self.permissions),
            "ip_allowlist": list(self.ip_allowlist),
            "nonce_window": 0,
        }

    def default_TradeVolume(self, request):
        return {
            "currency": "ZUSD",
            "volume": "0.0000",
            "fees": {
                "XXBTZUSD": {
                    "fee": "0.4000",
                    "minfee": "0.1000",
                    "maxfee": "0.4000",
                    "nextfee": "0.3500",
                    "tiervolume": "0.0000",
                    "nextvolume": "10000.0000",
                }
            },
            "fees_maker": {
                "XXBTZUSD": {
                    "fee": "0.2500",
                    "minfee": "0.0000",
                    "maxfee": "0.2500",
                    "nextfee": "0.2000",
                    "tiervolume": "0.0000",
                    "nextvolume": "10000.0000",
                }
            },
        }

    def default_AddOrder(self, request):
        fields = request["fields"]
        result = {
            "descr": {
                "order": f"{fields.get('type')} {fields.get('volume')} "
                f"{fields.get('pair')} @ limit {fields.get('price')}"
            }
        }
        if fields.get("validate") != "true":
            result["txid"] = [ORDER]
        return result

    def default_QueryOrders(self, request):
        return {ORDER: order("closed")}

    def default_OpenOrders(self, request):
        return {"open": {}}

    def default_ClosedOrders(self, request):
        return {"closed": {}, "count": 0}

    def default_QueryTrades(self, request):
        return trade()

    def default_CancelOrder(self, request):
        return {"count": 1}

    def default_Balance(self, request):
        return {"XBT": "0.0020000000", "USD": "99.6000", "USDT": "0.00000000"}

    def default_Ledgers(self, request):
        return {"ledger": {}, "count": 0}


class Errors(tuple):
    """Kraken error strings the fake answers with."""

    def __new__(cls, *errors):
        return super().__new__(cls, errors)


class KrakenCommon(CryptoConversionCommon):
    """Exchange account "Kraken Ejemplo" with the place "Kraken – BTC"
    (P-BTC-X) and the money journal "Kraken – USD"; the conversion rule of
    BTC now sells through it (spec, common data for tests 39-47)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["account_crypto_conversion_kraken"], ["es_DO"], overwrite=True
        )
        cls.kraken_usd.name = "Kraken – USD"
        cls.kraken = cls.env["account.crypto.exchange.account"].create(
            {
                "name": "Kraken Ejemplo",
                "connector": "kraken",
                "api_key": KEY,
                "api_secret": SECRET,
                "place_ids": [Command.link(cls.p_btc_x.id)],
                "journal_ids": [Command.link(cls.kraken_usd.id)],
                "limit_max_conversion": 50000.00,
                "limit_max_day": 80000.00,
                "limit_min_conversion": 100.00,
                "max_deviation_pct": 1.00,
                "quote_validity": 30,
                "max_attempts": 3,
            }
        )
        cls.rule.exchange_account_id = cls.kraken
        cls.Account = type(cls.kraken)

    def setUp(self):
        super().setUp()
        if self.freeze_clock:
            self.tick(KRAKEN_NOW)
        self.fake = FakeKraken()
        fake = self.fake

        def send(account, method, url, **kwargs):
            return fake(account, method, url, **kwargs)

        self.patch(self.Account, "_crypto_http_send", send)
        self.kraken._crypto_kraken_clear_pause()

    # ------------------------------------------------------------------
    def receipt_kraken(self, quantity="0.00200000", when="2027-01-15 13:00:00"):
        """A receipt at "Kraken – BTC" at 50,000.00 USD per BTC and rate
        61.00 (an exchange deposit standing in for a payment)."""
        self.price(self.btc, "50000.00", when)
        atomic = self.btc._crypto_parse(quantity)
        cost = round(atomic / 10**8 * 3050000.00, 2)
        return self.receipt(self.p_btc_x, quantity, cost, when)

    def go_live_kraken(self):
        self.company.crypto_live_conversions = True
        self.kraken.enabled = True
        self.kraken.action_check_access()
        self.kraken.dry_run = False

    def run_kraken(self):
        self.env["account.crypto.conversion.rule"]._cron_run_conversions()
        self.env.invalidate_all()
