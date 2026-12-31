# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Payment charge requests from quotations and orders",
    "summary": "Charges from quotations and sales orders: the quotation is "
    "confirmed at its prepayment, advance invoices, payments on account "
    "assigned to an order",
    "version": "19.0.1.0.0",
    "category": "Sales/Sales",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["payment_charge_request", "sale"],
    "data": [
        "security/ir.model.access.csv",
        "views/sale_order_views.xml",
        "views/payment_charge_request_views.xml",
        "views/res_config_settings_views.xml",
        "wizards/payment_charge_request_wizard_views.xml",
        "wizards/payment_charge_assign_order_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "payment_charge_request_sale/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
