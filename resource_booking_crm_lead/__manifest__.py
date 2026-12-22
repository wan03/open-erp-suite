# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Resource booking CRM leads",
    "summary": "A lead or opportunity for each booking, with its answers and "
    "the visitor's origin",
    "version": "19.0.1.0.0",
    "category": "Sales/CRM",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["resource_booking_question", "crm"],
    "excludes": ["resource_booking_crm"],
    "data": [
        "security/ir.model.access.csv",
        "views/resource_booking_type_views.xml",
        "views/resource_booking_views.xml",
        "views/crm_lead_views.xml",
    ],
    "installable": True,
}
