# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Binance Pay receipts in the crypto sub-ledger",
    "summary": "Reads what Binance Pay reports for each paid order (crypto asset, "
    "amount, commission) to book crypto receipts, and gives Binance Pay rows to "
    "the reconciliation of crypto places",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "payment_binance_merchant",
        "payment_crypto_receipt",
        "account_crypto_reconcile",
    ],
    "data": [],
    "assets": {
        "web.assets_tests": [
            "payment_binance_merchant_crypto_receipt/static/src/js/tours/*.esm.js",
        ],
    },
    "auto_install": ["payment_binance_merchant", "payment_crypto_receipt"],
    "installable": True,
}
