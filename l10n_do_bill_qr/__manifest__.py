# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Dominican Republic - Read the QR code of printed e-CF",
    "summary": "Find and check DGII's verification QR code in suppliers' PDF files "
    "and photos, on the company's own server",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations/EDI",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": ["l10n_do_bill_pdf_text"],
    # R1: zxing-cpp decodes; pypdf takes the images out of PDF pages (R31.1).
    # pypdfium2 is optional (Q2) and imported only when present (R31.3).
    # Where PyPDF2 2.x is missing (Python 3.10, 3.13), Odoo uses pypdf for every
    # PDF once it is installed, and OCA's sign_oca cannot sign with pypdf 7.
    "external_dependencies": {"python": ["pypdf<7", "zxing-cpp"]},
    "data": [
        "views/l10n_do_bill_reading_views.xml",
        "views/l10n_do_bill_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_bill_qr/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
