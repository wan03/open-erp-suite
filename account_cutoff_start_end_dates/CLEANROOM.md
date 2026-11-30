# Clean-room record: account_cutoff_start_end_dates

- Spec: specs/oca-replacements.md @ 76b0134da4713ef5c4a889534bf2cc1915ce0543 (feature A9,
  rank P3 of §6, R15 "ports are done in this repository", Q3 default). This module is a
  port, not a clean-room build: the spec names the OCA pull request to build on.
- Spec sources: specs/\_sources/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f, 2026-11-30
- Implementation session(s): 9925787e-6479-4357-976b-9d62784a4b33, 2026-11-30 (issue
  #81: made installable on 19.0, lint and tests)
- Reused code: the whole module is OCA code, AGPL-3, from OCA/account-closing PR #383 at
  commit `b0b3701320b69a88becba3ea1a641395714866df`, vendored verbatim in d328872 (see
  `VENDORED.md`). Its licence (AGPL-3), copyright headers and authors are kept; "open-erp-
  suite contributors" is added to the authors for the changes made here. It depends on
  OCA's `account_cutoff_base` (AGPL-3, OCA/account-closing PR #381, pinned in
  `test-requirements-unreleased.txt`) and `account_invoice_start_end_dates` (LGPL-3,
  released 19.0.1.0.0.6).
- Licence: AGPL-3, because the module is OCA AGPL-3 code (`standards/licences.md`).
- Encountered forbidden material: none
