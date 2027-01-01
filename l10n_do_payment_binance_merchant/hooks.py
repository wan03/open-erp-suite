# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).


def post_init_hook(env):
    """R112: the Binance providers that existed before this module (copies made
    for other companies) get the Dominican notice too."""
    env["payment.provider"].search(
        [("code", "=", "binance_merchant")]
    )._l10n_do_binance_fill_notice()
