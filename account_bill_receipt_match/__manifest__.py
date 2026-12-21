# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Vendor Bills: Hold Bills That Exceed Receipts",
    "summary": "Hold vendor bills that charge more than was received until goods "
    "arrive, a credit is posted or a manager releases them",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": [
        "account",
        "purchase_stock",
        "purchase_reception_status",
    ],
    "data": [
        "security/account_bill_receipt_match_security.xml",
        "security/ir.model.access.csv",
        "data/mail_activity_type_data.xml",
        "data/ir_actions_server_data.xml",
        "views/account_move_views.xml",
        "views/res_config_settings_views.xml",
        "wizard/account_bill_receipt_release_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "account_bill_receipt_match/static/tests/tours/*.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
}
