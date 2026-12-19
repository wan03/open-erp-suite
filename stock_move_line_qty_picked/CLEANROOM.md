# Clean-room record: stock_move_line_qty_picked

- Spec: specs/oca-replacements.md @ 76b0134da4713ef5c4a889534bf2cc1915ce0543 (survey
  item I1, ranked port P1, R15 "the port is kept as a module in this repo"; issue #166).
  This module is a port, not a clean-room build: `stock_barcodes` (P1) depends on it and
  it has no 19.0 release on PyPI.
- Spec sources: specs/\_sources/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f, 2026-11-30
- Implementation session(s): ee90a185-e5c7-4b81-b1a3-7d228b207038, 2026-12-19 (issue
  #166: vendored into this repository so that `stock_barcodes` installs from the lock)
- Reused code: the whole module is OCA code, AGPL-3, from OCA/stock-logistics-workflow
  PR #2459 at commit `c6e293caac611636c6b972c98117a1796fa651ab`, copied verbatim (see
  `VENDORED.md`). Its licence (AGPL-3), copyright headers and authors are kept;
  "open-erp-suite contributors" is added to the authors for the changes made here.
- Dependencies: Community's `stock` (LGPL-3).
- Licence: AGPL-3, because the module is OCA AGPL-3 code (`standards/licences.md`).
- Encountered forbidden material: none
