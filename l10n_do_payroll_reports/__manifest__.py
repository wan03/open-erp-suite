# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican payroll: reports",
    "summary": "Payroll register, year to date, employer cost, headcount and ISR "
    "checks for Dominican payroll",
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
        "report/payroll_report.xml",
        "views/report_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll_reports/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
