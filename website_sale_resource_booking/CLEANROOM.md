# Clean-room record: website_sale_resource_booking

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/oca-replacements.md §6 (rank P14, feature W4) @
  8268923e901dffc693eddda81c122ccb6a3fb494, and issue #92.
- Spec sources: specs/\_sources/oca-replacements.md @
  ebc8a9d87fe9ea5694e8b6b88bd8e632fb0520af (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f, 2026-11-30 (the survey)
- Implementation session(s): db79aefa-28f5-49a1-b845-ef354ef410e0, 2026-12-31 (issue
  #92: no test framework in business code, checks of the public shop routes, made
  installable)
- Reused code: the whole module is OCA code, AGPL-3, from OCA/e-commerce branch 19.0,
  commit `026b8adb69bdd479621e5de9a1fc818c96cf6dc9` (see `VENDORED.md`). Its authors are
  kept in `__manifest__.py` and in the file headers. The changes made here are listed in
  `VENDORED.md`. The replacement of the share wizard form follows what Odoo Community's
  `portal.share` wizard (`addons/portal/wizard/portal_share.py`, LGPL-3) does; no code
  was copied from it.
- Dependencies: `sale_resource_booking` and `resource_booking` (AGPL-3, OCA, released
  for 19.0) and Community's `website_sale` (LGPL-3).
- Encountered forbidden material: none
