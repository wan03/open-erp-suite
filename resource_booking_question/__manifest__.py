# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Resource booking questions",
    "summary": "Questions on booking types and the answers on each booking",
    "version": "19.0.1.0.0",
    "category": "Appointments",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["resource_booking"],
    "data": [
        "security/ir.model.access.csv",
        "security/resource_booking_question_security.xml",
        "views/resource_booking_type_views.xml",
        "views/resource_booking_views.xml",
    ],
    "installable": True,
}
