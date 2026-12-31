# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Crypto asset conversions",
    "summary": "Hold or convert received crypto assets: exchange accounts, rules, "
    "limits, dry run, two-person approval and a full log, with a simulator",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["account_crypto_ledger"],
    "external_dependencies": {"python": ["cryptography"]},
    "data": [
        "security/account_crypto_conversion_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/ir_cron_data.xml",
        "views/account_crypto_exchange_account_views.xml",
        "views/account_crypto_conversion_rule_views.xml",
        "views/account_crypto_conversion_views.xml",
        "views/account_crypto_change_request_views.xml",
        "views/account_crypto_ledger_views.xml",
        "wizards/account_crypto_conversion_settings_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "account_crypto_conversion/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
