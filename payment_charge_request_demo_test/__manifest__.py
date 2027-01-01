# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Payment charge requests: tests with the demo provider",
    "summary": "Test-only: the browser journeys where a customer pays a charge, "
    "with Community's demo and wire transfer payment providers",
    "version": "19.0.1.0.0",
    "category": "Hidden",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "payment_charge_request",
        "payment_charge_request_sale",
        "payment_charge_request_crm",
        "payment_demo",
        "payment_custom",
    ],
    "data": [],
    "assets": {
        "web.assets_tests": [
            "payment_charge_request_demo_test/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
