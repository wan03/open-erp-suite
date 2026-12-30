# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Automation OCA - WhatsApp steps",
    "summary": "WhatsApp template steps in OCA automations: queued sending, "
    "pacing per gateway, statuses, replies, triggers and figures",
    "version": "19.0.1.0.0",
    "category": "Marketing/Automation",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "automation_oca_mass_mailing",
        "mail_gateway_whatsapp_document",
    ],
    "data": [
        "data/ir_cron.xml",
        "views/automation_configuration_views.xml",
        "views/automation_configuration_step_views.xml",
        "views/mailing_mailing_views.xml",
        "views/mail_gateway_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "automation_oca_whatsapp/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
