# Clean-room record: fieldservice_worksheet

- Spec: specs/fieldservice_worksheet.md @ a8e62425f407b7f743743d0d9ee28299f8902fa8 (step
  I1: sections 0-2, A-H for legal choice L1, R1-R35, "Data" and "Screens" for
  `fieldservice_worksheet`, acceptance tests 1-19 and tour 60; the extension points that
  step I2 names; spec issue #302, implementation issue #307)
- Spec sources: specs/\_sources/fieldservice_worksheet.md @
  a8e62425f407b7f743743d0d9ee28299f8902fa8 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 5df6da10-25ab-4075-bcdb-7962da07aa6d, 2026-12-31
- Implementation session(s): 58cc5b3a-d225-4f26-928f-88e1b920b4b8, 2026-12-31 (issue
  #307)
- Reused code: none. The module extends OCA's `fieldservice` 19.0.1.5.1 (AGPL-3,
  installed from PyPI as `odoo-addon-fieldservice`) by model, view and report
  inheritance only; no code was copied from it. It uses Odoo Community (LGPL-3) through
  its public APIs: the ORM, `odoo.tools.float_round`,
  `odoo.tools.mimetypes.guess_mimetype`, the `many2many_binary` and selection widgets,
  and the tour helpers in tests.
- Licence: AGPL-3, because the module depends on the AGPL-3 `fieldservice`
  (`standards/licences.md`), as spec section 1 says.
- Encountered forbidden material: none
