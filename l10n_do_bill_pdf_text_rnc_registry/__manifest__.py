# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Dominican Republic - Read vendor bills with the DGII taxpayer list",
    "summary": "Supplier names from the local DGII taxpayer list on read vendor bills, "
    "and a supplier created from the list in one click",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": ["l10n_do_bill_pdf_text", "l10n_do_rnc_registry"],
    "data": ["views/account_move_views.xml"],
    "auto_install": True,
    "installable": True,
}
