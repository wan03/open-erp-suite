# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican Payroll",
    "summary": "Dominican monthly payroll on OCA payroll: TSS, INFOTEP and ISR from "
    "dated legal figures, with the legal readings each company decides",
    "version": "19.0.1.0.0",
    "category": "Payroll/Localization",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "payroll",
        "payroll_account",
        "payroll_worked_days_fix",
        "payroll_rule_time_parameter",
        "l10n_do",
        "hr_holidays",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/figures.xml",
        "data/decisions.xml",
        "data/statutory.xml",
        "data/calendar.xml",
        "data/holidays.xml",
        "data/leave_types.xml",
        "data/salary_structure.xml",
        "data/cron.xml",
        "report/report_volante_pago.xml",
        "data/mail_template.xml",
        "views/figure_views.xml",
        "views/decision_views.xml",
        "views/payroll_views.xml",
        "views/setup_views.xml",
        "views/hr_employee_views.xml",
        "views/payslip_control_views.xml",
        "views/salary_history_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
