# Clean-room record: fieldservice_worker_day

- Spec: specs/fieldservice_worksheet.md @ a8e62425f407b7f743743d0d9ee28299f8902fa8 (step
  I2: sections 2, H2, I, L, M, N and O on the server, P server side (R85-R88, R95,
  R101), Q and R; "Data" and "Screens" for `fieldservice_worker_day`; acceptance tests
  20-45 and back-office tour 59; spec issue #302, implementation issue #324)
- Spec sources: specs/\_sources/fieldservice_worksheet.md @
  a8e62425f407b7f743743d0d9ee28299f8902fa8 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 5df6da10-25ab-4075-bcdb-7962da07aa6d, 2026-12-31
- Implementation session(s): ae7a2278-3f4b-41d8-8d92-c6feec8626bd, 2027-01-01 (issue
  #324, server side)
- Reused code: none. The module extends OCA's `fieldservice` 19.0.1.5.1,
  `fieldservice_route` 19.0.1.0.0, `fieldservice_sign` 19.0.1.0.0 and
  `fieldservice_timesheet` 19.0.1.0.0 (AGPL-3, installed from the OCA wheelhouse) and
  this repository's `fieldservice_worksheet` by model, view, rule and report inheritance
  only; no code was copied from them. It uses Odoo Community (LGPL-3) through its public
  APIs: the ORM, HTTP routes, `odoo.tools.float_round`,
  `odoo.tools.mimetypes.guess_mimetype`, `odoo.tools.mail.is_html_empty`, the scoped app
  manifest of `web`, and the tour helpers in tests.
- Licence: AGPL-3, because the module depends on AGPL-3 OCA modules
  (`standards/licences.md`), as spec section 1 says.
- Encountered forbidden material: none
