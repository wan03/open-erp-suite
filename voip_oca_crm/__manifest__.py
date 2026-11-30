# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "VoIP OCA - CRM",
    "summary": "Leads and opportunities in the OCA softphone: caller "
    "identification, lead pop-up, create a lead from a call, call counts",
    "version": "19.0.1.0.0",
    "category": "Sales/CRM",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Beta",
    "depends": ["voip_oca_call_log", "crm"],
    "data": [
        "security/voip_oca_crm_security.xml",
        "views/crm_lead_views.xml",
        "views/voip_call_views.xml",
    ],
    "auto_install": True,
    "installable": True,
}
