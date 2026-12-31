# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Crypto asset ledger",
    "summary": "Coins held by place, lots, cost, remeasurement, gains and their "
    "journal entries, under accounting and tax policies chosen by the business",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["account"],
    "data": [
        "security/account_crypto_ledger_security.xml",
        "security/ir.model.access.csv",
        "data/account_crypto_coin_data.xml",
        "data/ir_sequence_data.xml",
        "views/account_crypto_coin_views.xml",
        "views/account_crypto_place_views.xml",
        "views/account_crypto_price_views.xml",
        "views/account_crypto_lot_views.xml",
        "views/account_crypto_movement_views.xml",
        "views/account_crypto_allocation_views.xml",
        "views/account_crypto_policy_views.xml",
        "views/account_crypto_log_views.xml",
        "views/account_move_views.xml",
        "wizards/account_crypto_operation_views.xml",
        "wizards/account_crypto_pay_views.xml",
        "wizards/account_crypto_remeasure_views.xml",
        "wizards/account_crypto_check_views.xml",
        "wizards/account_crypto_holding_views.xml",
        "wizards/account_crypto_tax_summary_views.xml",
        "wizards/account_crypto_export_views.xml",
        "report/account_crypto_tax_summary_report.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "account_crypto_ledger/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
