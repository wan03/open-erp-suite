{
    "name": "Dominican Republic - e-CF checkout for the web shop",
    "summary": "Ask for the fiscal receipt (e-CF 31 or 32) at checkout, show prices "
    "with ITBIS and require the terms checkbox",
    "version": "19.0.1.0.0",
    "category": "Website/Website",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": [
        "l10n_do_ecf",
        "website_sale",
        "website_sale_require_legal",
    ],
    "data": [],
    "assets": {
        "web.assets_tests": [
            "l10n_do_ecf_website_sale/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
