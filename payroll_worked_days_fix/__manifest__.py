# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Payroll Worked Days Fix",
    "summary": "Worked days with public holidays and employment dates, payslip "
    "emails that reach the employee and refunds in their payslip's company, until "
    "OCA payroll releases the fixes",
    "version": "19.0.1.0.1",
    "category": "Payroll",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "payroll",
        # The public holiday crash (OCA/payroll issue #344) happens when leave types
        # have a work entry type, which this Community bridge adds.
        "hr_work_entry_holidays",
    ],
    "post_init_hook": "post_init_hook",
    "assets": {
        "web.assets_tests": [
            "payroll_worked_days_fix/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
