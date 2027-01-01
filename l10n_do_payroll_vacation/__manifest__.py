# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican Payroll: Vacation",
    "summary": "Yearly vacation on each anniversary, vacation pay before the leave, "
    "pending vacations and the yearly vacation plan",
    "version": "19.0.1.0.0",
    "category": "Payroll/Localization",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "l10n_do_payroll",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/decisions.xml",
        "data/leave_type.xml",
        "data/salary_rules.xml",
        "data/cron.xml",
        "report/vacation_plan.xml",
        "views/hr_leave_views.xml",
        "views/hr_leave_allocation_views.xml",
        "views/hr_payslip_views.xml",
        "wizards/pay_vacation_views.xml",
        "wizards/opening_balance_views.xml",
        "wizards/vacation_plan_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll_vacation/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
