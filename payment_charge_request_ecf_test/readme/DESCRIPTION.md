Test-only module. It checks that the invoices made by `payment_charge_request` and
`payment_charge_request_sale` are valid Dominican electronic fiscal documents (e-CF) of
`l10n_do_ecf`:

- the invoice of a charge without order, made and posted when the payment arrives, is
  an e-CF of type 31 whose totals match the payment and whose XML follows DGII's schema;
- the down-payment invoice of a quotation paid through a charge is an e-CF, and the
  order's later balance invoice deducts it as `l10n_do_ecf` does for any down payment;
- when `l10n_do_ecf` refuses to post the invoice, the payment stays booked, the invoice
  stays a draft and the accounting contact gets a task with the reason.

The charge modules themselves do not depend on `l10n_do_ecf`.

Do not install this module on a database in use: it only carries tests.
