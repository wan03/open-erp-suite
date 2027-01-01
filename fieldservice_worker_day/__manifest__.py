# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Field Service Worker Day",
    "summary": "The technician's day on a phone: own orders, worksheets, time, "
    "materials and on-site signature, kept on the phone until the server confirms",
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
    ],
    "data": [
        "views/day_screen_templates.xml",
    ],
    "assets": {
        # The phone page /mi-dia (spec sections J, K, N-P, R99). It is not part of
        # the back office: it carries only Community's core, OWL and the signature
        # pad library, so that the service worker can keep it for offline use.
        "fieldservice_worker_day.assets_day_screen": [
            ("include", "web._assets_helpers"),
            ("include", "web._assets_frontend_helpers"),
            "web/static/src/scss/pre_variables.scss",
            "web/static/lib/bootstrap/scss/_variables.scss",
            "web/static/lib/bootstrap/scss/_variables-dark.scss",
            "web/static/lib/bootstrap/scss/_maps.scss",
            ("include", "web._assets_bootstrap_frontend"),
            ("include", "web._assets_core"),
            "web/static/lib/signature_pad/signature_pad.umd.js",
            "fieldservice_worker_day/static/src/day_screen/**/*",
        ],
        # Test mode only (web.conditional_assets_tests): the tour runner on /mi-dia.
        "fieldservice_worker_day.assets_day_screen_tour_runner": [
            "web_tour/static/src/js/tour_pointer/**/*",
            "web_tour/static/src/js/utils/**/*",
            "web_tour/static/src/js/tour_state.js",
            "web_tour/static/src/js/tour_service.js",
            "web_tour/static/src/js/tour_recorder/tour_recorder_state.js",
            "web_tour/static/src/tour_utils.js",
        ],
        "web.assets_unit_tests": [
            "web/static/lib/signature_pad/signature_pad.umd.js",
            "fieldservice_worker_day/static/src/day_screen/**/*",
            ("remove", "fieldservice_worker_day/static/src/day_screen/main.js"),
            ("remove", "fieldservice_worker_day/static/src/day_screen/**/*.scss"),
            "fieldservice_worker_day/static/tests/helpers/**/*",
            "fieldservice_worker_day/static/tests/*.test.js",
        ],
        "web.assets_tests": [
            "fieldservice_worker_day/static/tests/tours/**/*",
        ],
    },
    "installable": True,
}
