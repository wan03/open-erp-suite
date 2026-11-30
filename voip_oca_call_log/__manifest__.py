# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "VoIP OCA - Call log",
    "summary": "Calls linked to the records they are about, number matching, "
    "outcome, wrap-up note and chatter note for the OCA softphone",
    "version": "19.0.1.0.0",
    "category": "Productivity/VOIP",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Beta",
    "depends": ["voip_oca", "phone_validation", "mail"],
    "external_dependencies": {"python": ["phonenumbers"]},
    "data": [],
    "installable": True,
}
