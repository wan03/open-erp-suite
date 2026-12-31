# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Payment charge requests by WhatsApp",
    "summary": "Send a charge's payment link and its reminders by WhatsApp",
    "version": "19.0.1.0.0",
    "category": "Accounting/Payment Providers",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["payment_charge_request", "mail_gateway_whatsapp_document"],
    "data": [
        "views/payment_charge_request_views.xml",
        "views/res_config_settings_views.xml",
        "wizards/payment_charge_request_wizard_views.xml",
    ],
    "demo": ["demo/mail_whatsapp_template_demo.xml"],
    "assets": {
        "web.assets_tests": [
            "payment_charge_request_whatsapp/static/tests/tours/*.esm.js",
        ],
    },
    "auto_install": True,
    "installable": True,
}
