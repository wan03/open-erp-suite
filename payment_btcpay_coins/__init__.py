# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from . import controllers
from . import models

DEFAULT_COINS = ("btcpay_btc", "btcpay_btc_ln")


def post_init_hook(env):
    """R7: move every BTCPay provider from the base's generic method to the two
    Bitcoin coins, with their availability rows."""
    generic = env.ref(
        "payment_btcpayserver.payment_method_btcpayserver", raise_if_not_found=False
    )
    coins = (
        env["payment.method"]
        .with_context(active_test=False)
        .search([("code", "in", DEFAULT_COINS)])
    )
    providers = env["payment.provider"].search([("code", "=", "btcpayserver")])
    for provider in providers:
        methods = provider.with_context(active_test=False).payment_method_ids
        if generic:
            methods -= generic
        provider.payment_method_ids = methods | coins
        if provider.state != "disabled":
            coins.active = True
    if generic and generic.active and not generic.provider_ids:
        generic.active = False


def uninstall_hook(env):
    """R7: link the base's generic method back to every BTCPay provider."""
    generic = env.ref(
        "payment_btcpayserver.payment_method_btcpayserver", raise_if_not_found=False
    )
    if not generic:
        return
    providers = env["payment.provider"].search([("code", "=", "btcpayserver")])
    for provider in providers:
        provider.payment_method_ids = [(4, generic.id)]
    if providers.filtered(lambda p: p.state != "disabled"):
        generic.active = True
