# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Website resource booking",
    "summary": "Public booking pages, a page to move or cancel a booking, and "
    "booking emails with calendar files",
    "version": "19.0.1.0.0",
    "category": "Website/Website",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": [
        "resource_booking_policy",
        "resource_booking_question",
        "website",
    ],
    "excludes": ["website_appointment_booking"],
    "external_dependencies": {"python": ["vobject"]},
    "data": [
        "security/ir.model.access.csv",
        "data/mail_message_subtype_data.xml",
        "data/mail_template_data.xml",
        "data/ir_cron_data.xml",
        "views/resource_booking_type_views.xml",
        "views/resource_booking_views.xml",
        "views/website_templates.xml",
        "views/portal_templates.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "website_resource_booking/static/src/interactions/*.esm.js",
            "website_resource_booking/static/src/scss/*.scss",
        ],
        "web.assets_tests": [
            "website_resource_booking/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
