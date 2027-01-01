# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Invoice Document Folders",
    "summary": "A tab with the invoice's folder of the document management system, "
    "on customer and vendor invoices, credit notes and receipts",
    "version": "19.0.1.0.0",
    "category": "Accounting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["account", "dms_field"],
    "data": ["views/account_move_views.xml"],
    "assets": {
        "web.assets_tests": [
            "account_dms_field/static/tests/tours/*",
        ],
    },
    "installable": True,
}
