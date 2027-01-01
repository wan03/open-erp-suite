# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican payroll: Ministry of Labour forms",
    "summary": "Staff lists DGT-3, DGT-4 and DGT-5 for the Dominican Ministry of "
    "Labour",
    "version": "19.0.1.0.0",
    "category": "Payroll/Localization",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "l10n_do_payroll_tss",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "views/setup_views.xml",
        "views/filing_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll_labour_forms/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
