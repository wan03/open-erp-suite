# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican Payroll: Overtime and Hours Sheets",
    "summary": "Weekly hours sheets from attendance: overtime tiers, night, "
    "holiday and weekly-rest work on Dominican payslips",
    "version": "19.0.1.0.0",
    "category": "Payroll/Localization",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "l10n_do_payroll",
        "hr_attendance",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/decisions.xml",
        "data/figures.xml",
        "data/salary_rules.xml",
        "views/hours_sheet_views.xml",
        "views/setup_views.xml",
        "report/dgt2_report.xml",
        "views/dgt2_views.xml",
    ],
    "external_dependencies": {"python": ["openpyxl"]},
    "assets": {
        "web.assets_backend": [
            "l10n_do_payroll_overtime/static/src/**/*",
        ],
        "web.assets_tests": [
            "l10n_do_payroll_overtime/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
