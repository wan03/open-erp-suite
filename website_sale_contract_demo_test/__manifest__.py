# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Contracts in the web shop: tests with the demo provider",
    "summary": "Test-only: runs the payment tests of website_sale_contract with "
    "Community's demo and wire transfer payment providers",
    "version": "19.0.1.0.0",
    "category": "Hidden",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "website_sale_contract",
        "contract_payment_token_demo_test",
        "payment_demo",
        "payment_custom",
    ],
    "data": [],
    "assets": {
        "web.assets_tests": [
            "website_sale_contract_demo_test/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
