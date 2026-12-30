# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Automation OCA - A/B tests of email and SMS steps",
    "summary": "Split the participants of an email or SMS step among versions of "
    "its message, and send the winning version to the others",
    "version": "19.0.1.0.0",
    "category": "Marketing/Automation",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "automation_oca_goal",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/automation_ab_test_security.xml",
        "views/automation_step_variant_views.xml",
        "views/automation_configuration_step_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "automation_oca_ab_test/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
