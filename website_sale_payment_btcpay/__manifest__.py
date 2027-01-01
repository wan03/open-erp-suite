# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "Crypto payments in the web shop",
    "summary": "BTCPay coins of the place «Tienda en línea» at the shop's checkout, "
    "and the crypto payment's status on the order confirmation page",
    "version": "19.0.1.0.0",
    "category": "Website/Website",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "GPL-3",
    "development_status": "Alpha",
    "depends": ["website_sale", "sale_payment_btcpay"],
    "data": [
        "views/website_sale_templates.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "website_sale_payment_btcpay/static/tests/tours/*.js",
        ],
    },
    "auto_install": True,
    "installable": True,
}
