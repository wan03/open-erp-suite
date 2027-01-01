# Copyright (C) 2024 Susanna Fort <susannafm@gmail.com>, ndeet
# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "Payment Provider: BTCPay Server",
    "summary": "Accept payments in cryptocurrencies through a BTCPay Server store",
    "author": "BTCPay Server team and contributors, open-erp-suite contributors",
    "website": "https://github.com/wan03/open-erp-suite",
    "category": "Accounting/Payment Providers",
    "version": "19.0.1.1.0",
    "license": "GPL-3",
    "development_status": "Beta",
    "application": False,
    "installable": True,
    "depends": ["account_payment"],
    "data": [
        "views/payment_btcpayserver_templates.xml",
        "views/payment_provider_views.xml",
        "views/payment_transaction_views.xml",
        "data/payment_provider_data.xml",
    ],
    "images": ["static/description/BTCPay-Odoo-17-featured.png"],
    "assets": {
        "web.assets_backend": [
            "payment_btcpayserver/static/src/scss/provider_form.scss",
        ],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
}
