# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican Payroll: Terminations",
    "summary": "Termination of Dominican employment contracts: the reason a "
    "person chooses, the settlement with notice, severance, assistance, "
    "Christmas salary and vacation, and its documents",
    "version": "19.0.1.0.0",
    "category": "Payroll/Localization",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "l10n_do_payroll",
        "l10n_do_payroll_christmas",
        "l10n_do_payroll_vacation",
        "mail",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/decisions.xml",
        "data/salary_rules.xml",
        "views/termination_views.xml",
        "views/hr_payslip_views.xml",
        "report/report_certificado_trabajo.xml",
        "report/report_liquidacion.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payroll_termination/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
