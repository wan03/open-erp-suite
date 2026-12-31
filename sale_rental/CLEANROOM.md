# Clean-room record: sale_rental

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/oca-replacements.md §6 (rank P9, feature S2) @
  8268923e901dffc693eddda81c122ccb6a3fb494, and issue #87.
- Spec sources: specs/\_sources/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f, 2026-11-30 (the survey)
- Implementation session(s): 611dda30-5674-4447-8179-6db0c0e0a00c, 2026-12-31 (issue
  #87: made installable on 19.0, fixed multi-company and multi-warehouse bugs and a
  double delivery, added tests, regenerated the template and completed Spanish);
  574d8863-2297-473b-b4bf-a5ff47af8a47, 2026-12-31 (issue #230: rental state after
  partial deliveries, returns, sales and scraps; written from the issue and Odoo
  Community's stock code); 44af3a7c-7507-4999-8c9e-444103ecfb01, 2026-12-31 (issue #260:
  selling, extending and showing a rental delivered or returned in several parts;
  written from the issue and Odoo Community's stock code);
  687ec299-595f-49ec-9362-d15e4888a6b1, 2026-12-31 (issue #279: selling what is left of
  a rental and cancelling that sale; written from the issue and Odoo Community's stock
  code)
- Reused code: the whole module is OCA code, AGPL-3, authors Akretion, Sodexis and the
  Odoo Community Association, from OCA/vertical-rental PR #88, commit
  `a4ab72baa21eca4138287949ac275b8f300e06c1` (see `VENDORED.md`). Its authors are kept
  in `__manifest__.py` and in the file headers; "open-erp-suite contributors" was added
  for our changes.
- Licence: AGPL-3, as upstream (`standards/licences.md`).
- Encountered forbidden material: none
