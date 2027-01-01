# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Which network of the crypto ledger a BTCPay payment method uses (spec
R49): from the method's ``currency`` and ``paymentMethodId``.

BTCPay names a payment method ``<CRYPTO>-<KIND>``: ``BTC-CHAIN``, ``BTC-LN``,
``BTC-LNURL``, ``XMR-CHAIN``, and for tokens the chain that carries them
(``USDT-TRON``, ``USDT-ETHEREUM``…). ``payment_btcpay_coins`` ships USDT on
Liquid as ``USDT-CHAIN``: Liquid is the chain of the Liquid plugin's assets.
"""

LIGHTNING_KINDS = {"LN", "LNURL", "LNURLPAY", "LIGHTNING", "LIGHTNINGLIKE"}
# "<CRYPTO>-CHAIN": the coin's own chain (a Liquid asset's is Liquid)
OWN_CHAIN = {
    "BTC": "bitcoin",
    "XMR": "monero",
    "USDT": "liquid",
    "LBTC": "liquid",
}
# the chain named in the payment method id of a token
NAMED_CHAINS = {
    "TRON": "tron",
    "TRC20": "tron",
    "ETHEREUM": "ethereum",
    "ETH": "ethereum",
    "ERC20": "ethereum",
    "POLYGON": "polygon",
    "MATIC": "polygon",
    "BSC": "bsc",
    "BEP20": "bsc",
    "BNB": "bsc",
    "SOLANA": "solana",
    "SOL": "solana",
    "LIQUID": "liquid",
}


def btcpay_network(currency, payment_method_id):
    """The ledger's network code of a BTCPay payment method, or ``None``
    when it is not known (nothing is guessed)."""
    coin = (currency or "").strip().upper()
    method = (payment_method_id or "").strip().upper().replace("_", "-")
    __, sep, kind = method.rpartition("-")
    if not sep:
        kind = ""
    lightning = kind in LIGHTNING_KINDS
    if coin == "XMR":
        return "monero"
    if coin == "BTC":
        # R49: "-LN" or "-LNURL" is Lightning, any other BTC method on-chain
        return "lightning" if lightning else "bitcoin"
    if lightning:
        return None
    if kind in ("", "CHAIN", "ONCHAIN"):
        return OWN_CHAIN.get(coin)
    return NAMED_CHAINS.get(kind)
