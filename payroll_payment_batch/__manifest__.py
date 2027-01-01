# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Payroll Payments by Bank",
    "summary": "Pay the net pay of confirmed payslips through OCA payment orders, "
    "never twice, with approval of changed accounts and payroll confidentiality",
    "version": "19.0.1.0.0",
    "category": "Payroll",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "payroll_account",
        "account_payment_batch_oca",
    ],
    "data": [
        "security/groups.xml",
        "security/ir.model.access.csv",
        "security/security.xml",
        "wizards/payroll_pay_bank_views.xml",
        "wizards/payroll_order_views.xml",
        "views/payroll_views.xml",
        "views/payment_order_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "payroll_payment_batch/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
