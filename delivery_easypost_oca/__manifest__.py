{
    "name": "Easypost Shipping OCA",
    "version": "19.0.1.0.0",
    "summary": """ OCA Delivery Easypost """,
    "author": "Binhex, Odoo Community Association (OCA)",
    "website": "https://github.com/wan03/open-erp-suite",
    "category": "Inventory/Delivery",
    "depends": [
        "stock_delivery",
        "mail",
    ],
    "data": [
        "views/delivery_carrier_views.xml",
        "views/stock_package_type.xml",
    ],
    "external_dependencies": {"python": ["easypost==7.15.0"]},
    "installable": False,
    "license": "AGPL-3",
}
