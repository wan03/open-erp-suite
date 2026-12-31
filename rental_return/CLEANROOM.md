# Clean-room record: rental_return

- Spec: specs/rental_deposit_late_fee.md @ d0ccb8f7 (step 1 of section 1: sections 2, A,
  B and C, R1 to R34, "Data" for `rental_return`, acceptance tests 1 to 3, 5, 11 to 16
  and 24 to 27 as they apply to this module; spec issue #220)
- Spec sources: specs/\_sources/rental_deposit_late_fee.md @ d0ccb8f7 (not read by the
  implementation session, as `standards/role-impl.md` requires)
- Spec session: ededb69d-62ba-47e6-a869-7cce04d8c7b2, 2026-12-31
- Implementation session(s): 917a1e76-aefc-4ed5-87c3-ce03a80a7f99, 2026-12-31 (issue
  #229); 687ec299-595f-49ec-9362-d15e4888a6b1, 2026-12-31 (issue #279: the R12
  quantities get a compute method of their own, so that sale_rental's quantities keep
  theirs; tests of the quantities after selling what is left of a rental, cancelling
  that sale, and "Update Times")
- Reused code: none. The module extends this repository's ports of OCA `sale_rental` and
  `rental_base` (AGPL-3) by model and view inheritance only, without changing them (R1).
  It uses Odoo Community (LGPL-3) through its public APIs: stock transfers and their
  backorders, scraps, move splitting, mail templates and activities, customer invoices,
  fiscal positions and code translations.
- Licence: AGPL-3, because the module depends on `rental_base` (AGPL-3), as spec section
  1 and question Q4 say.
- Encountered forbidden material: none
