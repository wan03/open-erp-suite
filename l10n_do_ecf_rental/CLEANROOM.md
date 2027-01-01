# Clean-room record: l10n_do_ecf_rental

- Spec: specs/rental_deposit_late_fee.md @ d0ccb8f (step 4 of section 1: section F, R120
  to R125, and acceptance test 28; spec issue #220)
- Spec sources: specs/\_sources/rental_deposit_late_fee.md @ 3780631 (not read by the
  implementation session, as `standards/role-impl.md` requires)
- Spec session: ededb69d-62ba-47e6-a869-7cce04d8c7b2, 2026-12-31
- Implementation session(s): 78f1809f-91b6-44b7-876f-78bb2bab130d, 2026-12-31 (issue
  #285)
- Reused code: none. The module extends this repository's `l10n_do_ecf` (LGPL-3),
  `rental_late_fee` and `rental_deposit` (AGPL-3) through the extension points they
  provide (the 30-day preparation of credit notes, the settlement credit note and its
  expected difference, the sources of the legal settings). Its tests reuse the test
  helpers of `l10n_do_ecf` (fake DGII server, test certificates, XSD validation) and the
  fictional data of the rental modules' tests.
- Licence: AGPL-3, because the module depends on `rental_late_fee` and `rental_deposit`
  (AGPL-3).
- Encountered forbidden material: none
