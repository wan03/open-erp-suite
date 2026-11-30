# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Resource booking policy",
    "summary": "Minimum notice, booking horizon, buffers, seats and a slot lock "
    "for resource bookings",
    "version": "19.0.1.0.0",
    "category": "Appointments",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["resource_booking"],
    "data": [
        "views/resource_booking_type_views.xml",
        "views/resource_booking_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
}
