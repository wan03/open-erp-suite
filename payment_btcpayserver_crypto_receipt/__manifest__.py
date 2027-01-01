# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "BTCPay receipts in the crypto sub-ledger",
    "summary": "Reads what BTCPay Server reports for each payment (crypto asset, "
    "network, rate, payments) to book crypto receipts, and gives BTCPay rows to "
    "the reconciliation of crypto places",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "GPL-3",
    "development_status": "Alpha",
    "depends": [
        "payment_btcpayserver",
        "payment_crypto_receipt",
        "account_crypto_reconcile",
    ],
    "data": [
        "views/payment_provider_views.xml",
        "views/account_crypto_movement_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "payment_btcpayserver_crypto_receipt/static/src/js/tours/*.esm.js",
        ],
    },
    "auto_install": ["payment_btcpayserver", "payment_crypto_receipt"],
    "installable": True,
}
