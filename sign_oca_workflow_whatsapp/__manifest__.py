# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Signing codes by WhatsApp",
    "summary": "Send the one-time signing code of sign_oca_workflow by WhatsApp, "
    "with Meta's delivery status and an optional fallback to e-mail",
    "version": "19.0.1.0.0",
    "category": "Productivity",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["sign_oca_workflow", "mail_gateway_whatsapp_document"],
    "data": [
        "views/res_config_settings_views.xml",
        "views/sign_oca_request_views.xml",
    ],
    "assets": {
        "oca_sign.assets_frontend_sign": [
            "sign_oca_workflow_whatsapp/static/src/signer_page/whatsapp.xml",
            "sign_oca_workflow_whatsapp/static/src/signer_page/whatsapp.esm.js",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
}
