# Clean-room record: rental_late_fee

- Spec: specs/rental_deposit_late_fee.md @ d0ccb8f7 (step 2 of section 1: sections 2
  and D, R1 to R8 and R65 to R79, "Data" for `rental_late_fee`, acceptance tests 2 to 13
  and 16, 25 to 27 as they apply to this module; spec issue #220)
- Spec sources: specs/\_sources/rental_deposit_late_fee.md @ d0ccb8f7 (not read by the
  implementation session, as `standards/role-impl.md` requires)
- Spec session: ededb69d-62ba-47e6-a869-7cce04d8c7b2, 2026-12-31
- Implementation session(s): 53a7b137-e4ea-44bb-a663-30cae3e2d469, 2026-12-31 (issue
  #267)
- Reused code: none. The module extends this repository's `rental_return` (AGPL-3)
  through the extension points it provides, and the ports of OCA `sale_rental` and
  `rental_base` (AGPL-3) by model and view inheritance only, without changing them (R1).
  It uses Odoo Community (LGPL-3) through its public APIs: company-dependent fields,
  currency conversion, mail messages and code translations. Month arithmetic uses
  `dateutil.relativedelta`, as R71 says.
- Licence: AGPL-3, because the module depends on `rental_return` and `rental_base`
  (AGPL-3), as spec section 1 and question Q4 say.
- Encountered forbidden material: none
