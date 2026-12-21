# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
{
    "name": "Dominican Republic - Bank Payment Files",
    "summary": "Dominican bank directory (ACH routing, LBTR codes) and the Banesco "
    "payment file for OCA payment orders",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "countries": ["do"],
    "depends": [
        "account_payment_batch_oca",
    ],
    "data": [
        "data/account_payment_method.xml",
        "data/res_bank_data.xml",
        "views/res_bank_views.xml",
        "views/res_partner_bank_views.xml",
        "views/account_payment_method_line_views.xml",
        "views/account_payment_order_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_bank_payment_file/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
