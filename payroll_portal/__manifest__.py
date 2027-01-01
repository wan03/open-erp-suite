# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Payslips in the Portal",
    "summary": "Employees see and download their own confirmed payslips in the "
    "portal; each business decides how long former employees keep that access",
    "version": "19.0.1.0.1",
    "category": "Payroll",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "payroll",
        # A refund belongs to its payslip's company, so that its page follows
        # that company's rules (issue #340).
        "payroll_worked_days_fix",
        "portal",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/mail_template.xml",
        "data/former_options.xml",
        "views/hr_payslip_views.xml",
        "views/former_policy_views.xml",
        "views/portal_settings_views.xml",
        "views/portal_templates.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "payroll_portal/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
