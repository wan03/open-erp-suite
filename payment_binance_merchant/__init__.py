# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.addons.payment import reset_payment_provider, setup_provider

from . import controllers
from . import models
from . import wizards


def post_init_hook(env):
    setup_provider(env, "binance_merchant")


def uninstall_hook(env):
    reset_payment_provider(env, "binance_merchant")
