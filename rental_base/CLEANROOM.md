# Clean-room record: rental_base

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/oca-replacements.md §6 (rank P9, feature S2) @
  8268923e901dffc693eddda81c122ccb6a3fb494, and issue #87.
- Spec sources: specs/\_sources/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f, 2026-11-30 (the survey)
- Implementation session(s): 611dda30-5674-4447-8179-6db0c0e0a00c, 2026-12-31 (issue
  #87: port from 18.0 to 19.0, scoped the changes to rental orders, fixed bugs, added
  tests, regenerated the template and added Spanish);
  687ec299-595f-49ec-9362-d15e4888a6b1, 2026-12-31 (issue #279: "Update Times" moves
  every open move of a rental delivered or returned in parts; written from the issue and
  Odoo Community's stock code)
- Reused code: the whole module is OCA code, AGPL-3, authors elego Software Solutions
  GmbH and the Odoo Community Association, from OCA/vertical-rental branch 18.0, commit
  `48bf3b483727f0f7965b0b138c09d14a3ae74925` (see `VENDORED.md`). Its authors are kept
  in `__manifest__.py` and in the file headers; "open-erp-suite contributors" was added
  for our changes.
- Licence: AGPL-3, as upstream (`standards/licences.md`).
- Encountered forbidden material: none
