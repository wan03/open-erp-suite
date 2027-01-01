# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "Crypto payments at the point of sale (BTCPay)",
    "summary": "BTCPay coins on point of sale and self-order online payments: waiting "
    "screens while the network confirms, payments without an open order, coins fit "
    "for a counter",
    "version": "19.0.1.0.0",
    "category": "Sales/Point of Sale",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "GPL-3",
    "development_status": "Alpha",
    "depends": ["pos_online_payment", "payment_btcpay_coins"],
    "data": [
        "views/pos_pay_templates.xml",
        "views/payment_provider_views.xml",
    ],
    "assets": {
        "point_of_sale.assets_prod": [
            "pos_online_payment_btcpay/static/src/app/**/*",
        ],
        "web.assets_tests": [
            "pos_online_payment_btcpay/static/tests/tours/*.esm.js",
        ],
    },
    "auto_install": True,
    "installable": True,
}
