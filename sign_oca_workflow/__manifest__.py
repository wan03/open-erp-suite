# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Signing workflow for OCA Sign",
    "summary": "Signing order, reminders, consent, one-time code, fingerprints, "
    "evidence record and completion certificate for sign_oca requests",
    "version": "19.0.1.1.0",
    "category": "Productivity",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["sign_oca"],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/sign_oca_role.xml",
        "data/mail_templates.xml",
        "data/ir_cron.xml",
        "reports/report_evidence.xml",
        "reports/report_certificate.xml",
        "templates/portal_templates.xml",
        "views/sign_oca_request_views.xml",
        "views/sign_oca_texts_views.xml",
        "views/res_config_settings_views.xml",
        "wizards/sign_oca_workflow_send_views.xml",
        "wizards/sign_oca_workflow_manage_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            # sign_oca 19.0.1.1.0.2 ships a test file written for the removed
            # legacy tour API; it fails to load in every back-end tour.
            # Listed first, so that removing it works when another module has
            # removed it already.
            "sign_oca/static/src/tests/sign_tour.esm.js",
            ("remove", "sign_oca/static/src/tests/sign_tour.esm.js"),
            "sign_oca_workflow/static/tests/tours/sign_oca_workflow_tour.esm.js",
        ],
        "sign_oca_workflow.assets_check": [
            "sign_oca_workflow/static/src/check_page/check_page.js",
        ],
        "oca_sign.assets_frontend_sign": [
            "sign_oca_workflow/static/src/signer_page/signer_page.xml",
            "sign_oca_workflow/static/src/signer_page/signer_page.scss",
            "sign_oca_workflow/static/src/signer_page/signer_page.esm.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
}
