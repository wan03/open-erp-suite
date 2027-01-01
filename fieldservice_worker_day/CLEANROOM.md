# Clean-room record: fieldservice_worker_day

- Spec: specs/fieldservice_worksheet.md @ a8e62425f407b7f743743d0d9ee28299f8902fa8 (step
  I2: sections 2, H2, I, L, M, N and O on the server, P server side (R85-R88, R95,
  R101), Q and R; "Data" and "Screens" for `fieldservice_worker_day`; acceptance tests
  20-45 and back-office tour 59; spec issue #302, implementation issue #324)
  I3: the phone screen of sections I-P, R42-R43, R79-R100 and R104-R106 on the phone's
  side, the contract of section R as a client, "Screens", unit tests 46-48 and browser
  tours 50-58; spec issue #302, implementation issue #325). Step I2, the server side of
  this module, is built in its own issue and adds its own line here.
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
- Implementation session(s): f22f5945-0393-469b-9b88-51ff2c2833b4, 2027-01-01 (I3, issue
  #325)
- Reused code: none copied. The phone screen uses Odoo Community (LGPL-3) through its
  public JavaScript modules: OWL, `@web/env` (`mountComponent`), the translation and
  localization modules, the asset bundles, the scoped web app manifest route, and the
  signature pad library Community ships in `web/static/lib/signature_pad` (MIT, used in
  place, not copied). The tests use Community's Hoot test framework and tour helpers.
  `tests/test_day_screen_js.py` computes the id Hoot gives a test suite with the same
  short string hash Hoot uses, written again in Python.
- Licence: AGPL-3, because the module depends on the AGPL-3 `fieldservice` family
  (`standards/licences.md`), as spec section 1 says.
- Encountered forbidden material: none
