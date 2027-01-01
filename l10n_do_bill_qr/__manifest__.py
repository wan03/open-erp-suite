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
    # Step I5 of specs/l10n_do_bill_pdf_text.md: the finder and the parser only.
    # Step I6 replaces "base" with "l10n_do_bill_pdf_text" (spec section 1).
    "depends": ["base"],
    # R1: zxing-cpp decodes; pypdf takes the images out of PDF pages (R31.1).
    # pypdfium2 is optional (Q2) and imported only when present (R31.3).
    "external_dependencies": {"python": ["pypdf", "zxing-cpp"]},
    "installable": True,
}
