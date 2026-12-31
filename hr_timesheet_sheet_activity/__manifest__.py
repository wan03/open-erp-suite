# Copyright 2020 Brainbean Apps (https://brainbeanapps.com)
# Copyright 2020 CorporateHub (https://corporatehub.eu)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "HR Timesheet Sheet Activities",
    "version": "19.0.1.0.0",
    "development_status": "Beta",
    "category": "Human Resources",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": (
        "CorporateHub, Odoo Community Association (OCA), open-erp-suite contributors"
    ),
    "license": "AGPL-3",
    "summary": (
        "Automatic activities related to submission and review of timesheet sheets"
    ),
    "depends": [
        "hr_timesheet_sheet",
    ],
    "data": [
        "data/hr_timesheet_sheet_activity_data.xml",
        "views/mail_activity.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "hr_timesheet_sheet_activity/static/tests/tours/*.js",
        ],
    },
}
