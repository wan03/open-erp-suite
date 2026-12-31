# Copyright (C) 2024 Susanna Fort <susannafm@gmail.com>, ndeet
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from . import controllers
from . import models

from odoo.addons.payment import setup_provider, reset_payment_provider


def post_init_hook(env):
    setup_provider(env, "btcpayserver")


def uninstall_hook(env):
    reset_payment_provider(env, "btcpayserver")
