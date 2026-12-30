# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Automation OCA - Campaign templates",
    "summary": "Save OCA automations as reusable templates, share them as files, "
    "and start new automations from them or from three built-in examples",
    "version": "19.0.1.0.0",
    "category": "Marketing/Automation",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "automation_oca_ab_test",
        "automation_oca_send_time",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/automation_template_security.xml",
        "data/automation_template_data.xml",
        "views/automation_template_views.xml",
        "wizards/automation_template_save_views.xml",
        "wizards/automation_template_use_views.xml",
        "wizards/automation_template_file_views.xml",
        "wizards/automation_template_start_views.xml",
        "views/automation_configuration_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "automation_oca_template/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
