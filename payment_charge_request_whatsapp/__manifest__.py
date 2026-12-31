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
    "data": [],
    "assets": {
        "web.assets_tests": [
            "payment_charge_request_whatsapp/static/tests/tours/*.esm.js",
        ],
    },
    "auto_install": True,
    "installable": True,
}
