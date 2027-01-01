# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Field Service Technician Day",
    "summary": "The technician's own orders of the day on a phone: answers, timer and "
    "timesheets, materials, on-site signature, changes kept and sent once",
    "version": "19.0.1.0.0",
    "category": "Field Service",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "fieldservice_worksheet",
        "fieldservice_route",
        "fieldservice_sign",
        "fieldservice_timesheet",
        "hr",
        "product",
    ],
    "data": [
        "security/fieldservice_worker_day_groups.xml",
        "security/ir.model.access.csv",
        "security/fieldservice_worker_day_rules.xml",
        "data/ir_cron.xml",
        "wizards/fsm_day_change_resolve_views.xml",
        "views/fsm_order_views.xml",
        "views/fsm_day_change_views.xml",
        "views/product_template_views.xml",
        "views/res_config_settings_views.xml",
        "views/day_page_templates.xml",
        "report/fsm_order_report.xml",
    ],
    "assets": {
        "web.assets_tests": [
            # sign_oca 19.0.1.1.0.2 still ships a pre-17 tour that requires
            # the removed "web_tour.tour" module; it breaks every tour.
            ("remove", "sign_oca/static/src/tests/sign_tour.esm.js"),
            "fieldservice_worker_day/static/src/js/tours/"
            "fieldservice_worker_day_office_tour.esm.js",
        ],
    },
    "installable": True,
}
