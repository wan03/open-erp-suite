# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "WhatsApp on leads, quotations and invoices",
    "summary": "WhatsApp buttons on leads, sales orders and invoices, contacts "
    "created from leads, and leads from new WhatsApp conversations",
    "version": "19.0.1.1.0",
    "category": "Sales/CRM",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["mail_gateway_whatsapp_document", "sale_crm"],
    "data": [
        "data/utm_medium_data.xml",
        "views/mail_gateway_views.xml",
        "views/crm_lead_views.xml",
        "views/sale_order_views.xml",
        "views/account_move_views.xml",
    ],
    "demo": ["demo/mail_whatsapp_template_demo.xml"],
    "assets": {
        "web.assets_backend": [
            "mail_gateway_whatsapp_crm/static/src/js/channel_commands.esm.js",
        ],
        "web.assets_tests": [
            "mail_gateway_whatsapp_crm/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
