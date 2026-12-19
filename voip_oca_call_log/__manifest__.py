# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "VoIP OCA - Call log",
    "summary": "Calls linked to the records they are about, number matching, "
    "outcome, wrap-up note and chatter note for the OCA softphone",
    "version": "19.0.1.0.0",
    "category": "Productivity/VOIP",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["voip_oca", "phone_validation", "mail"],
    "external_dependencies": {"python": ["phonenumbers"]},
    "data": [
        "security/voip_call_security.xml",
        "security/ir.model.access.csv",
        "views/voip_call_views.xml",
        "views/voip_pbx_views.xml",
        "views/res_partner_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "voip_oca_call_log/static/src/**/*",
        ],
        "web.assets_unit_tests": [
            "voip_oca_call_log/static/tests/fake_sip/*",
            "voip_oca_call_log/static/tests/*.js",
        ],
        "web.assets_tests": [
            "voip_oca_call_log/static/tests/fake_sip/*",
            "voip_oca_call_log/static/tests/tours/*",
        ],
    },
    "uninstall_hook": "uninstall_hook",
    "installable": True,
}
