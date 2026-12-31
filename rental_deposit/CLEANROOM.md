# Clean-room record: rental_deposit

- Spec: specs/rental_deposit_late_fee.md @ d0ccb8f7 (step 3 of section 1: section E, R85
  to R110, "Data" for `rental_deposit`, section G, acceptance tests 17 to 23 and the
  deposit parts of 24 to 27; spec issue #220)
- Spec sources: specs/\_sources/rental_deposit_late_fee.md @ d0ccb8f7 (not read by the
  implementation session, as `standards/role-impl.md` requires)
- Spec session: ededb69d-62ba-47e6-a869-7cce04d8c7b2, 2026-12-31
- Implementation session(s): fc524610-5507-4af0-ba39-343c88db36e6, 2026-12-31 (issue
  #269)
- Reused code: none. The module extends `rental_return` (this repository) through the
  extension points that module provides, and this repository's ports of OCA
  `sale_rental` and `rental_base` (AGPL-3) by model and view inheritance only. It uses
  Odoo Community (LGPL-3) through its public APIs: payments and their outstanding
  accounts, the payment register wizard, reconciliation, credit notes, payment providers,
  transactions, refunds and payment links, the customer portal, mail templates,
  activities and QWeb reports.
- Licence: AGPL-3, because the module depends on `rental_return` and `rental_base`
  (AGPL-3).
- Encountered forbidden material: none
