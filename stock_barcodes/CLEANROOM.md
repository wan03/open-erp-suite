# Clean-room record: stock_barcodes

- Spec: specs/oca-replacements.md @ 76b0134da4713ef5c4a889534bf2cc1915ce0543 (survey
  item I1, ranked port P1, R15; issue #78)
- Spec sources: specs/\_sources/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f, 2026-11-30
- Implementation session(s): ec50b292-5020-4331-967c-63635942c490, 2026-11-30 (port to
  19.0 in this repository); ee90a185-e5c7-4b81-b1a3-7d228b207038, 2026-12-19 (issue
  #166: installable from the distribution lock); 8efd0dda-abc0-4999-9bf4-a27f9a42e710,
  2026-12-22 (issue #133: destination of readings without an option group)
- Reused code: this module is OCA's `stock_barcodes` (AGPL-3, authors in
  `__manifest__.py`), copied from OCA/stock-logistics-barcode PR #742 at commit
  `8486eab0569824e80932a7e6cba6fdd1c4ebb354`; see `VENDORED.md`. It therefore stays
  AGPL-3 (`standards/licences.md`). The port's own changes are listed in `VENDORED.md`.
  `tests/test_js_unit.py` computes hoot's suite id with the same small hash as Odoo
  Community's `web/tests/test_js.py` (LGPL-3); the function was written here, not
  copied.
- Dependencies: `stock_move_line_qty_picked` (AGPL-3, OCA/stock-logistics-workflow PR
  #2459, vendored in this repository by issue #166), `web_widget_numeric_step` (AGPL-3,
  released for 19.0) and Community's `barcodes`, `stock`, `web`, `mail` (LGPL-3).
- Encountered forbidden material: none
