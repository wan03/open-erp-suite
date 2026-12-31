# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""R49 (and A.3 item 2): each BTCPay payment method maps to one crypto asset
and one network of the ledger, from the method's ``currency`` and
``paymentMethodId``, for every coin that ``payment_btcpay_coins`` ships: BTC
on-chain and Lightning, USDT on each of its networks, and Monero."""

import os
from xml.etree import ElementTree

from odoo.tests import tagged
from odoo.tools.misc import file_path

from odoo.addons.account_crypto_ledger.models.account_crypto_place import NETWORKS

from .common import INVOICE_17, RECEIVED, BTCPayReceiptCommon

# The payment methods of payment_btcpay_coins (its data file
# payment_method_data.xml): BTCPay method ids, crypto code, and the name of the
# network that module shows; with the ledger's network each must map to.
SHIPPED = [
    ("BTC-CHAIN", "BTC", "Bitcoin", "bitcoin"),
    ("BTC-LN", "BTC", "Lightning", "lightning"),
    ("BTC-LNURL", "BTC", "Lightning", "lightning"),
    ("USDT-TRON", "USDT", "Tron", "tron"),
    ("USDT-ETHEREUM", "USDT", "Ethereum", "ethereum"),
    ("USDT-POLYGON", "USDT", "Polygon", "polygon"),
    ("USDT-BSC", "USDT", "BNB Smart Chain", "bsc"),
    ("USDT-CHAIN", "USDT", "Liquid", "liquid"),
    ("XMR-CHAIN", "XMR", "Monero", "monero"),
]
COINS_DATA = "payment_btcpay_coins/data/payment_method_data.xml"


def btcpay_network(coin, method_id):
    """The module's mapping (imported here, so that each test reports its own
    result)."""
    from odoo.addons.payment_btcpayserver_crypto_receipt.models import (  # noqa: PLC0415
        btcpay_networks,
    )

    return btcpay_networks.btcpay_network(coin, method_id)


def shipped_by_coins_module():
    """(method id, crypto code, network name) of each coin in the data file
    of payment_btcpay_coins, read from the addons path whether or not that
    module is installed; empty when the file is not there."""
    try:
        path = file_path(COINS_DATA)
    except FileNotFoundError:
        return []
    if not os.path.isfile(path):
        return []
    result = []
    for record in ElementTree.parse(path).getroot().iter("record"):
        values = {f.get("name"): (f.text or "").strip() for f in record.iter("field")}
        if not values.get("btcpay_method_codes"):
            continue
        for method_id in values["btcpay_method_codes"].split(","):
            result.append(
                (
                    method_id.strip(),
                    values["btcpay_crypto_code"],
                    values["btcpay_network"],
                )
            )
    return result


@tagged("post_install", "-at_install")
class TestNetworks(BTCPayReceiptCommon):
    def test_49_network_of_each_method(self):
        """R49: BTC with ``-LN`` or ``-LNURL`` is lightning, other BTC methods
        bitcoin; XMR is monero; USDT takes the network of its method; the
        BTCPay name of each network is the ledger's label for it."""
        labels = dict(NETWORKS)
        for method_id, coin, name, network in SHIPPED:
            with self.subTest(method_id=method_id):
                self.assertEqual(btcpay_network(coin, method_id), network)
                self.assertEqual(labels[network], name)
        self.assertEqual(btcpay_network("BTC", "BTC"), "bitcoin")
        self.assertEqual(btcpay_network("btc", "btc-ln"), "lightning")
        self.assertEqual(btcpay_network("XMR", "XMR"), "monero")
        self.assertIsNone(btcpay_network("DOGE", "DOGE-CHAIN"))
        self.assertIsNone(btcpay_network("USDT", "USDT-UNKNOWNCHAIN"))

    def test_49_every_coin_of_the_coins_module(self):
        """The issue: every coin payment_btcpay_coins ships maps to a network
        of the ledger whose label is the network name that module shows (its
        data file, read from the addons path)."""
        shipped = shipped_by_coins_module()
        expected = {(m, c, n) for m, c, n, __ in SHIPPED}
        if shipped:
            self.assertEqual(set(shipped), expected)
        labels = dict(NETWORKS)
        for method_id, coin, name in shipped or sorted(expected):
            with self.subTest(method_id=method_id):
                network = btcpay_network(coin, method_id)
                self.assertIn(network, labels)
                self.assertEqual(labels[network], name)

    def test_49_receipt_at_the_place_of_each_network(self):
        """R41, R49: a settled payment in each coin and network the coins
        module ships becomes a receipt at the place mapped for that
        "<coin>:<network>" key: USDT on Tron, Ethereum, Polygon, BNB Smart
        Chain and Liquid, Monero, BTC on-chain and Lightning."""
        Place = self.env["account.crypto.place"]
        places = {
            "BTC:bitcoin": self.p_btc_w,
            "BTC:lightning": self.p_btc_ln,
            "XMR:monero": self.p_xmr_w,
        }
        rates = {"BTC": "50000.00", "USDT": "1.00", "XMR": "125.00"}
        quantities = {"BTC": "0.00200000", "USDT": "100.000000", "XMR": "0.800000000000"}
        for method_id, coin, __, network in SHIPPED:
            key = f"{coin}:{network}"
            if key in places:
                continue
            places[key] = Place.create(
                {
                    "name": f"BTCPay – {coin} {network}",
                    "coin_id": self.usdt.id,
                    "kind": "own_wallet",
                    "network": network,
                    "account_id": self.acc_usdt.id,
                }
            )
            self.map_place(self.btcpay, self.usdt, network, places[key])
        server = self.server
        for index, (method_id, coin, __, network) in enumerate(SHIPPED, start=1):
            with self.subTest(method_id=method_id):
                invoice_id = f"{INVOICE_17}-{index:02d}"
                payment_id = f"{index:064x}-0"
                server.add_invoice(
                    invoice_id,
                    "100.00",
                    [
                        server.method(
                            method_id,
                            coin if coin != "USDT" or network != "liquid" else "USDt",
                            rates[coin],
                            [server.payment(payment_id, quantities[coin])],
                        )
                    ],
                )
                document = self.w1_invoice()
                tx = self.pay(invoice_id, document)
                self.assertFalse(tx.crypto_pending, tx.crypto_error)
                movement = tx.crypto_movement_ids
                self.assertEqual(movement.place_id, places[f"{coin}:{network}"])
                self.assertEqual(movement.coin_id.code, coin)
                self.assertEqual(movement.cost, 6100.00)
                self.assertEqual(document.payment_state, "paid")
        self.assertEqual(RECEIVED, 1800021600)
