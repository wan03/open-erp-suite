# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Contract payment token",
    "summary": "Charge a contract's saved payment method when its invoices are "
    "issued, with retries, holds and customer emails",
    "version": "19.0.1.0.0",
    "category": "Contract Management",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["contract_termination", "account_payment", "payment_demo"],
    "data": [
        "security/ir.model.access.csv",
        "security/contract_charge_security.xml",
        "data/contract_terminate_reason.xml",
        "data/ir_cron.xml",
        "data/mail_templates.xml",
        "views/contract_charge_attempt_views.xml",
        "views/contract_contract_views.xml",
        "views/account_move_views.xml",
        "views/res_config_settings_views.xml",
        "views/portal_templates.xml",
        "wizards/contract_charge_wizard_views.xml",
    ],
    "installable": True,
}
