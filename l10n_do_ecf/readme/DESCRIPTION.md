This module lets a Dominican company that DGII has authorised as an electronic issuer
document its sales, credit and debit notes and some purchases as electronic fiscal
documents (e-CF), from ordinary Odoo Community invoices.

When a document is posted, the module takes the next number of a DGII-authorised e-NCF
range, builds the e-CF XML in DGII's format (version 1.0), validates it against DGII's
schemas, signs it with the company's certificate and sends it to DGII. It follows
DGII's verdict, sends consumer invoices under RD$250,000.00 as a summary (RFCE),
delivers accepted documents to electronic buyers, receives their commercial approval,
voids unused numbers (ANECF) and prints the representation DGII requires, with its QR
code.

It is written from the behaviour specification `specs/l10n_do_ecf.md` of the
open-erp-suite repository, from Odoo Community source and from DGII's published
schemas.
