# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican payroll: profit sharing",
    "summary": "Yearly profit sharing of Dominican employers: pool, caps, split, "
    "payment and INFOTEP withholding",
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
        "data/figures.xml",
        "data/decisions.xml",
        "data/salary_rules.xml",
        "report/profit_sharing_report.xml",
        "views/profit_sharing_views.xml",
        "views/hr_contract_type_views.xml",
        "views/filing_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll_profit_sharing/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
