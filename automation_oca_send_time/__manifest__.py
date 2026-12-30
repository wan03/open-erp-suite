# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Automation OCA - Sending windows",
    "summary": "Run automation steps only on chosen days and hours, in the "
    "recipient's time zone, or at the recipient's most active hour",
    "version": "19.0.1.0.0",
    "category": "Marketing/Automation",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["automation_oca_mass_mailing"],
    "data": [
        "views/automation_configuration_step_views.xml",
        "views/automation_record_step_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "automation_oca_send_time/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
