Dominican glue between the rental modules and the electronic fiscal documents (e-CF) of
`l10n_do_ecf`. It installs itself when `l10n_do_ecf`, `rental_late_fee` and
`rental_deposit` are all installed.

- Charge invoices (late fees, damage, loss) and deposit invoices are ordinary customer
  invoices: `l10n_do_ecf` gives them their e-CF type and builds, signs and sends them
  unchanged.
- A deposit held as a refundable guarantee makes no invoice, so no e-CF: receiving,
  applying and refunding it are not fiscal documents.
- Deposits are never down payments, so the order's own invoices deduct nothing for them.
- When a deposit backed by a fiscal document is settled more than 30 days after its
  invoice, the credit note does not return the ITBIS. The settlement wizard says so
  before confirming, and the company bears the difference.
- The legal settings of rentals show, for a Dominican company, what each option means
  for the e-CF, with its Dominican sources.
