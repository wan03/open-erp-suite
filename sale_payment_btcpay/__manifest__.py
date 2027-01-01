# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "Crypto payments of quotations and orders",
    "summary": "BTCPay coins on online quotations and down payments: no second "
    "payment while one confirms, notice on cancelled orders",
    "version": "19.0.1.0.0",
    "category": "Sales/Sales",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "GPL-3",
    "development_status": "Alpha",
    "depends": ["sale", "payment_btcpay_coins"],
    "data": [
        "views/sale_portal_templates.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "sale_payment_btcpay/static/tests/tours/*.js",
        ],
    },
    "auto_install": True,
    "installable": True,
}
