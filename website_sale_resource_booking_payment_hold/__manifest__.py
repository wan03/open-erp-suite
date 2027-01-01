# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Shop booking holds while a payment is confirmed",
    "summary": "Keep shop bookings held while their online payment is being "
    "confirmed, and tell staff when a payment arrives after the release",
    "version": "19.0.1.0.0",
    "category": "Website",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["website_sale_resource_booking"],
    "data": [
        "views/payment_provider_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "website_sale_resource_booking_payment_hold/static/tests/tours/*.esm.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
}
