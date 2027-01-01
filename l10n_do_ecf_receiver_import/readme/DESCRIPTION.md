Imports suppliers' Dominican electronic fiscal documents (e-CF) from XML files into
draft vendor bills, for documents that did not reach the company's reception service.

Files can be uploaded on the vendor bills (one or many XML files, a ZIP, or an XML with
its PDF), e-mailed to a purchase journal's alias, or posted in the chatter of an empty
draft bill. Each e-CF goes through the same checks as the reception service of
`l10n_do_ecf_receiver` (format, signature, buyer, duplicates), then DGII's status is
asked once before the bill is built with the receiver's bill builder.

An import never sends a receipt (ARECF) or a commercial approval (ACECF): the supplier
and DGII are not told anything. Every upload or e-mail is kept as an import with the
result of each file, so refused files show why in plain Spanish.

Legal choices the law leaves open (consumer invoices of type 32, the exchange rate of
documents in another currency) are company settings with no default: files that need
them wait until an accounting manager chooses, and every choice is recorded.
