In *Invoicing ▸ Configuration ▸ Settings*, section *Automatic contract charges*,
set per company:

- the days after sending a payment link at which the two reminders go out
  (defaults 3 and 7; 0 sends no reminder);
- after how many days an invoice whose link was sent counts as unpaid (default
  15). The contract is then marked as failing, and the setting *Stop unpaid
  contracts* of `contract_payment_token` applies.

Turn on online payment of invoices and enable at least one payment provider
that can pay invoices in the portal. The two emails are in *Settings ▸
Technical ▸ Email templates* ("Contract: ...").
