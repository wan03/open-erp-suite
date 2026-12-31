# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Field Service Worksheets",
    "summary": "Worksheet templates with fixed question kinds, a worksheet on each "
    "field service order, required answers that block completion, retention",
    "version": "19.0.1.0.0",
    "category": "Field Service",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["fieldservice"],
    "data": [
        "security/ir.model.access.csv",
        "security/fsm_worksheet_security.xml",
        "views/fsm_worksheet_template_views.xml",
        "views/fsm_worksheet_line_views.xml",
        "views/fsm_order_views.xml",
        "views/fsm_template_views.xml",
        "views/fsm_legal_decision_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
        "report/fsm_order_report.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "fieldservice_worksheet/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
