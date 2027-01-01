# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican payroll: TSS files",
    "summary": "TSS self-declarations (AM, AR), changes (NV) and ISR corrections "
    "(RT) from confirmed Dominican payslips, kept as filed documents",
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
        "views/menus.xml",
        "views/filing_views.xml",
        "views/tss_payroll_views.xml",
        "views/setup_views.xml",
        "views/hr_employee_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll_tss/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
