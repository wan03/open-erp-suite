# Clean-room record: resource_booking_question

- Spec: specs/website_resource_booking.md @ 13d532118a3047367c692103348daf84a525916a
  (section B, R17-R24, with R78, R79, R85 and R86 for this module's models and
  screens; acceptance tests 16-21, and the answer parts of 62 and 66; spec issue #43,
  PR #75)
- Spec sources: specs/\_sources/website_resource_booking.md @
  13d532118a3047367c692103348daf84a525916a (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 69cb4e67-e208-4736-a22d-437ed4f0ceb6, 2026-11-30
- Implementation session(s): 954cfe02-6cca-4abc-b02a-9e4af3ec15cf, 2026-11-30 (issue
  #95)
- Reused code: none. The module extends OCA's `resource_booking` 19.0.1.0.2 (AGPL-3,
  installed from PyPI as `odoo-addon-resource_booking`) by model and view inheritance
  only; no code was copied from it. It uses Odoo Community (LGPL-3) through its public
  APIs (`odoo.tools.is_html_empty`, the ORM) and `lxml` to find its own block in the
  meeting description.
- Licence: AGPL-3, because the module depends on the AGPL-3 `resource_booking`
  (`standards/licences.md`); the spec's module table says LGPL-3.
- Encountered forbidden material: none
- open-erp-suite contributors
