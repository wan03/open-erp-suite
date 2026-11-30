# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Vendor Bills: Keep Bills That Exceed Receipts Out of Payment Orders",
    "summary": "Bills on receipt hold cannot be added to or paid by OCA payment orders",
    "version": "19.0.1.0.0",
    "category": "Accounting/Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": [
        "account_bill_receipt_match",
        "account_payment_batch_oca",
    ],
    "data": [
        "views/account_move_views.xml",
    ],
    "auto_install": True,
    "installable": True,
}
