# Clean-room record: resource_booking_policy

- Spec: specs/website_resource_booking.md @ 13d532118a3047367c692103348daf84a525916a
  (section A, R1-R16, acceptance tests 1-15; spec issue #43, PR #75)
- Spec sources: specs/\_sources/website_resource_booking.md @
  13d532118a3047367c692103348daf84a525916a (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 69cb4e67-e208-4736-a22d-437ed4f0ceb6, 2026-11-30
- Implementation session(s): edd7f319-6de9-41d5-95c0-ae8fb8a19112, 2026-11-30 (issue
  #94); 9821fd7d-1884-413c-80dd-9b0bd4c4b66d, 2026-11-30 (issue #148, Spanish
  translation, written in our own words from the module's exported terms)
- Reused code: none. The module extends OCA's `resource_booking` 19.0.1.0.2 (AGPL-3,
  installed from PyPI as `odoo-addon-resource_booking`) by model inheritance only and
  calls its functions `_availability_is_fitting` and `_merge_intervals` by import; no
  code was copied from it. It calls Odoo Community's `resource` and `calendar` (LGPL-3)
  through their public methods. The row lock of R14 follows PostgreSQL's documented
  repeatable-read behaviour.
- Licence: LGPL-3, depending on an AGPL-3 module as `standards/licences.md` allows.
- Encountered forbidden material: none
