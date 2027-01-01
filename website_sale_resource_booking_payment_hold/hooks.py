# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    """R105: on install, providers that already exist get the hold of their
    code: 24 hours for BTCPay, 0 for the others."""
    env["payment.provider"]._booking_hold_set_defaults()
