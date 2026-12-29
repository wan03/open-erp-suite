# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "MRP Multi Level Demand Schedule",
    "summary": "A period-by-product grid to enter forecasts and follow the "
    "multi-level MRP plan",
    "version": "19.0.1.0.0",
    "category": "Manufacturing",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["mrp_multi_level_estimate"],
    "data": [
        "security/ir.model.access.csv",
        "views/mrp_area_views.xml",
        "views/product_mrp_area_views.xml",
        "wizards/mrp_schedule_add_product_views.xml",
        "wizards/mrp_schedule_forecast_fill_views.xml",
        "wizards/mrp_schedule_row_settings_views.xml",
        "views/demand_schedule_action.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "mrp_multi_level_schedule/static/src/demand_schedule/*",
        ],
        "web.assets_tests": [
            "mrp_multi_level_schedule/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
