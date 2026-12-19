# Clean-room record: account_loan

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/oca-replacements.md §6 (rank P10, item A18) @
  8268923e901dffc693eddda81c122ccb6a3fb494, and issue #88.
- Spec sources: specs/\_sources/oca-replacements.md @
  8268923e901dffc693eddda81c122ccb6a3fb494 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f, 2026-11-30 (the survey)
- Implementation session(s): c4b39c81-bbf9-4d0b-88ff-be4ec944fb46, 2026-11-30 (port to
  19.0: made installable, manifest author and development status, requirements)
- Reused code: the whole module is OCA code, AGPL-3, from OCA/account-financial-tools PR
  #2235, commit `5d4a384525fddceec1f59923808c3a9143dba8c5` (see `VENDORED.md`). Its
  authors are kept in `__manifest__.py` and in the file headers. Some wizard files carry
  the header "Part of Odoo. See LICENSE file for full copyright and licensing details."
  as in the upstream PR. They are unchanged.
- Licence: AGPL-3, as upstream (`standards/licences.md`).
- Encountered forbidden material: none
