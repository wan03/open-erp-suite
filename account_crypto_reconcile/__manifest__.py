# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Crypto asset reconciliation with sources",
    "summary": "Statements from BTCPay, Binance Pay, exchanges or files, matched "
    "against crypto movements, with differences and balance checks",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["account_crypto_ledger"],
    "data": [
        "security/account_crypto_reconcile_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "views/account_crypto_statement_views.xml",
        "views/account_crypto_movement_views.xml",
        "wizards/account_crypto_reconcile_wizard_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "account_crypto_reconcile/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
