# Copyright 2019 Tecnativa - Pedro M. Baeza
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Employee Calendar Planning",
    "version": "19.0.1.4.6",
    "development_status": "Beta",
    "category": "Human Resources",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": (
        "Tecnativa,Odoo Community Association (OCA),open-erp-suite contributors"
    ),
    "license": "AGPL-3",
    "installable": True,
    "depends": ["hr"],
    "data": [
        "security/ir.model.access.csv",
        "views/hr_employee_views.xml",
        "views/resource_calendar_views.xml",
        "wizards/hr_employee_calendar_wizard_views.xml",
    ],
    "pre_init_hook": "pre_init_hook",
    "post_init_hook": "post_init_hook",
    "assets": {
        "web.assets_tests": [
            "hr_employee_calendar_planning/static/tests/tours/*.js",
        ],
    },
    "maintainers": ["victoralmau", "pedrobaeza"],
}
