# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Support tickets from WhatsApp",
    "summary": "Turn WhatsApp conversations into helpdesk tickets: one support team "
    "per number, open or reopened tickets, replies on both sides, /soporte",
    "version": "19.0.1.0.0",
    "category": "Helpdesk",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "mail_gateway_whatsapp_document",
        "helpdesk_mgmt",
        "rating",
        "resource",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/helpdesk_ticket_channel_data.xml",
        "views/mail_gateway_views.xml",
        "views/helpdesk_ticket_views.xml",
        "views/res_partner_views.xml",
        "views/mail_whatsapp_consent_views.xml",
        "wizards/whatsapp_support_block_views.xml",
    ],
    "demo": ["demo/mail_whatsapp_template_demo.xml"],
    "assets": {
        "web.assets_backend": [
            "mail_gateway_whatsapp_helpdesk/static/src/js/channel_commands.esm.js",
        ],
        "web.assets_tests": [
            "mail_gateway_whatsapp_helpdesk/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
