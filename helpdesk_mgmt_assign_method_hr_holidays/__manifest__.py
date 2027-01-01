# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "helpdesk_mgmt_assign_method_hr_holidays",
    "summary": "Prevents users on leave from being assigned to helpdesk tickets.",
    "author": "Tecnativa, Odoo Community Association (OCA), "
    "open-erp-suite contributors",
    "website": "https://github.com/wan03/open-erp-suite",
    "license": "AGPL-3",
    "category": "Helpdesk",
    "version": "19.0.1.0.0",
    "development_status": "Beta",
    "depends": ["helpdesk_mgmt_assign_method", "hr_holidays"],
    "auto_install": True,
    "data": [
        "views/helpdesk_ticket_team_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "helpdesk_mgmt_assign_method_hr_holidays/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
