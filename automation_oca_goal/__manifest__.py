# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Automation OCA - Goals, conversions and revenue",
    "summary": "Goals for OCA automations: stop journeys when reached, "
    "conversion and revenue figures with last-touch attribution",
    "version": "19.0.1.0.0",
    "category": "Marketing/Automation",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "automation_oca_mass_mailing",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/automation_goal_security.xml",
        "data/ir_cron.xml",
        "views/automation_goal_hit_views.xml",
        "views/automation_configuration_views.xml",
        "views/automation_configuration_step_views.xml",
        "views/automation_record_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "automation_oca_goal/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
