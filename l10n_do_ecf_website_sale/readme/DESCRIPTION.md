This module adapts the web shop of a Dominican company that issues electronic fiscal
documents (e-CF) with `l10n_do_ecf`:

- prices are shown with ITBIS by default, and a notice says so when a shop chooses to
  show them without it;
- the order summary shows one row per tax group (ITBIS, Propina…) instead of a single
  "Taxes" row;
- a "Fiscal receipt" checkout step asks whether the buyer needs a tax credit invoice
  (e-CF 31) or a consumer invoice (e-CF 32), and collects the RNC or cédula and the
  legal name when they are needed;
- the invoices created from the order get the matching e-CF type;
- the terms and conditions checkbox of the payment step is switched on, and OCA's
  `website_sale_require_legal` records the acceptance in the order's chatter.

It is written from the behaviour specification `specs/website_storefront.md`, section
B.1, of the open-erp-suite repository, and from Odoo Community source.
