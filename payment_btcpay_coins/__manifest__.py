# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "BTCPay coins and places",
    "summary": "Bitcoin, Lightning, USDT and Monero as payment methods of a BTCPay "
    "provider, per place, with payment states, reviews and webhook hardening",
    "version": "19.0.1.0.0",
    "category": "Accounting/Payment Providers",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "GPL-3",
    "development_status": "Alpha",
    "depends": ["payment_btcpayserver", "account_payment"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/payment_btcpay_place_data.xml",
        "data/payment_method_data.xml",
        "data/ir_sequence_data.xml",
        "data/ir_cron_data.xml",
        "data/mail_template_data.xml",
        "views/payment_form_templates.xml",
        "views/payment_provider_views.xml",
        "views/payment_transaction_views.xml",
        "views/payment_btcpay_review_views.xml",
        "views/payment_btcpay_log_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "payment_btcpay_coins/static/src/interactions/post_processing.esm.js",
        ],
        "web.assets_tests": [
            "payment_btcpay_coins/static/tests/tours/*.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "uninstall_hook": "uninstall_hook",
    "installable": True,
}
