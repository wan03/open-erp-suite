# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican Republic - e-CF for rental charges and deposits",
    "summary": "Dominican rules for rental charge invoices and security deposits: "
    "e-CF, credit notes of deposit invoices after 30 days, settings help",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations/EDI",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["l10n_do_ecf", "rental_late_fee", "rental_deposit"],
    "data": [
        "wizards/rental_deposit_settle_wizard_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_ecf_rental/static/tests/tours/*.esm.js",
        ],
    },
    "auto_install": True,
    "installable": True,
}
