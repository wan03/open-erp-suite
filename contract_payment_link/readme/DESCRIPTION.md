Contracts paid by a payment link sent with each invoice, for customers who pay
with a method that cannot be saved (bank transfer pages, crypto, wallets).
Built on `contract_payment_token`, whose attempts, holds and stop rule it
reuses:

- contract templates and contracts get **Send a payment link with each
  invoice**, which excludes **Charge automatically**; a contract takes the
  option from its template;
- each invoice of the scheduled contract invoicing is queued; the hourly
  charge job posts it and emails the customer the invoice PDF with Community's
  signed link to pay it in the portal, where every provider that can pay the
  invoice is offered;
- the attempt follows the invoice: paid when the invoice is paid or a payment
  is confirmed, pending while a payment is being confirmed;
- reminders a set number of days after the link was sent, and after a set
  number of days the invoice counts as unpaid, so that the stop rule of
  `contract_payment_token` applies;
- a **Send payment link** button on the contract, and a section on the
  contract's portal page listing the open invoices with a **Pay** button.

A contract charged to its saved payment method works as before.
