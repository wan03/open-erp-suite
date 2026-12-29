# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Contracts in the web shop",
    "summary": "Sell contract products in the shop: the contract is created, its "
    "payment method saved and its first period invoiced and paid at checkout",
    "version": "19.0.1.0.0",
    "category": "Website/Website",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["website_sale", "product_contract", "contract_payment_token"],
    "data": [
        "views/templates.xml",
    ],
    "installable": True,
}
