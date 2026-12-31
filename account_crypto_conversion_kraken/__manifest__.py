# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Crypto asset conversions on Kraken",
    "summary": "Kraken connector for crypto asset conversions: markets, prices, "
    "limit orders that sell, their fills and the account's ledger",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["account_crypto_conversion"],
    "data": [
        "security/ir.model.access.csv",
        "security/account_crypto_conversion_kraken_security.xml",
        "views/account_crypto_exchange_account_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "account_crypto_conversion_kraken/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
