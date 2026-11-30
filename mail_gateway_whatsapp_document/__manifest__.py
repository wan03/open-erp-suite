# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "WhatsApp conversations on business documents",
    "summary": "Send WhatsApp templates and replies from any document, with the "
    "24-hour window, consent, threaded replies, statuses and retries",
    "version": "19.0.1.0.0",
    "category": "Discuss",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["mail_gateway_whatsapp"],
    # E.164 normalisation of numbers by Community's _phone_format (R11)
    "external_dependencies": {"python": ["phonenumbers"]},
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/ir_cron.xml",
        "views/mail_gateway_views.xml",
        "views/mail_whatsapp_template_views.xml",
        "views/mail_whatsapp_consent_views.xml",
        "views/res_partner_views.xml",
        "wizards/whatsapp_composer_views.xml",
        "wizards/whatsapp_consent_record_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mail_gateway_whatsapp_document/static/src/components/**/*",
        ],
        "web.assets_tests": [
            "mail_gateway_whatsapp_document/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
