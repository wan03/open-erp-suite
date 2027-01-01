# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican Payroll: Christmas Salary",
    "summary": "The Christmas salary of the Dominican Labour Code: December run, "
    "leavers, the five minimum wages cap, the tax limit and the written statement",
    "version": "19.0.1.0.0",
    "category": "Payroll/Localization",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["l10n_do_payroll"],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/decisions.xml",
        "data/salary_structure.xml",
        "report/report_constancia_navidad.xml",
        "views/christmas_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll_christmas/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
