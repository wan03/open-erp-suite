# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Contract payment link",
    "summary": "Send a payment link with each contract invoice, with reminders, "
    "for payment methods that cannot be saved",
    "version": "19.0.1.0.0",
    "category": "Contract Management",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["contract_payment_token"],
    "data": [
        "data/mail_templates.xml",
        "views/contract_views.xml",
        "views/contract_charge_attempt_views.xml",
        "views/account_move_views.xml",
        "views/res_config_settings_views.xml",
        "views/portal_templates.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "contract_payment_link/static/tests/tours/*.esm.js",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
}
