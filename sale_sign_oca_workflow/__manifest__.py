# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Quotations signed with the signing workflow",
    "summary": "Send a quotation to sign with its own signature page; on completion "
    "the order keeps the signature and can be confirmed",
    "version": "19.0.1.0.0",
    "category": "Sales/Sales",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["sale", "sign_oca_workflow"],
    "data": [
        "views/sale_order_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "sale_sign_oca_workflow/static/tests/tours/sale_sign_oca_workflow_tour.esm.js",
        ],
    },
    "installable": True,
}
