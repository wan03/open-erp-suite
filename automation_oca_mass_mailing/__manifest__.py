# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Automation OCA - SMS steps, mailing statistics and CRM figures",
    "summary": "SMS steps, mailing traces under a UTM campaign, and lead figures "
    "for OCA automations",
    "version": "19.0.1.2.0",
    "category": "Marketing/Automation",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "automation_oca",
        "mass_mailing_sms",
        "mass_mailing_crm",
    ],
    # R20: Community's phone_validation normalises numbers with it.
    "external_dependencies": {"python": ["phonenumbers"]},
    "data": [
        "views/automation_configuration_views.xml",
        "views/automation_configuration_step_views.xml",
        "views/mailing_mailing_views.xml",
        "views/automation_record_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "automation_oca_mass_mailing/static/src/js/tours/*.esm.js",
        ],
    },
    "pre_init_hook": "pre_init_hook",
    "post_init_hook": "post_init_hook",
    "installable": True,
}
