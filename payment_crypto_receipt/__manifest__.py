# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Crypto receipts from payment providers",
    "summary": "Turns a customer payment received in crypto assets through a payment "
    "provider into receipts of the crypto sub-ledger, with their journal entry",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["account_payment", "account_crypto_ledger"],
    "data": [
        "security/ir.model.access.csv",
        "security/payment_crypto_receipt_security.xml",
        "data/payment_crypto_receipt_data.xml",
        "views/payment_provider_views.xml",
        "views/payment_transaction_views.xml",
        "views/account_payment_views.xml",
        "views/account_crypto_movement_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "payment_crypto_receipt/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
