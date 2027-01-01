# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican Payroll Payments by Bank",
    "summary": "Pay Dominican salaries by Banesco payroll file: net pay of "
    "DO_NETO, the payslip's identity document, decision DP1",
    "version": "19.0.1.0.0",
    "category": "Payroll/Localization",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "payroll_payment_batch",
        "l10n_do_payroll",
        "l10n_do_bank_payment_file",
    ],
    "data": [
        "data/decision_dp1.xml",
        "data/salary_rule.xml",
        "views/hr_employee_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll_payment/static/tests/tours/*.esm.js",
        ],
    },
    "auto_install": True,
    "installable": True,
}
