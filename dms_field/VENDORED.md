# Vendored from an open OCA pull request, ported here

- Source: OCA/dms PR #576, commit `cdc18d50bb71bb40a0de5cdd12a180f6d2d7eaa3` (fetched
  2026-12-31).
- Licence: upstream's manifest says LGPL-3, but `models/dms_field_template.py` and
  `views/dms_field_template_views.xml` carry an AGPL-3 header from their authors, so the
  module is AGPL-3 here (`standards/licences.md`). Authors as in `__manifest__.py`. It
  includes the jsTree library with its own licence file (MIT) under `static/lib/jsTree`.
- Status: copied verbatim and marked `"installable": False`, then ported in place by
  issue #309 (survey T5). The vendored tests passed on 19.0 unchanged. What changed:
  - installable, `development_status` Beta, "open-erp-suite contributors" added to the
    authors, licence AGPL-3 (above);
  - a folder made for a record, its subfolders and their files need read access to the
    record, for every DMS permission, on top of the DMS access groups (before, a member
    of the folder's group saw the files of a contact of a company they do not have);
    `dms.field.template.create_dms_directory` refuses a record the user cannot open;
  - a deleted record keeps its folders in database and filestore storages (OCA `dms`
    deletes every folder and file linked to a deleted record, and the mixin deleted them
    too); with the record gone, only DMS managers in the folder's groups see them;
  - a partner merge moves the merged contact's folders to the contact that stays, or
    makes them subfolders of its folder in the same storage (before, they were deleted
    with the merged contact, or the merge failed when both had an access group);
  - the folder tab of a record shows the folders of that record's model only (it queried
    by record id alone, so a contact showed a template's folder of the same id);
  - the jsTree tree shows names as text (`core.force_text`): before, a file named `<i>…`
    was rendered as HTML, a stored injection;
  - the storage check of models only applies to storages limited to some models (before,
    a storage without models could not change its save type once it had a folder, which
    broke moving files to the filestore); constraint searches see every folder, whatever
    the user's access;
  - the contact form's folder tab ("Documents", for DMS users) is regular data; it was
    demo data, so a database without demo had no tab;
  - the translation template was regenerated and Spanish (`es`) covers every string; the
    other languages were left as upstream;
  - tests added: `tests/test_record_access.py`, `tests/test_record_lifecycle.py`,
    `tests/test_storage.py`, `tests/test_tour.py` (with
    `static/tests/tours/dms_field_tours.esm.js`) and `tests/test_translations.py`.
- jsTree 3.3.17 (checked 2026-12-31, without web access): no advisory database could be
  queried from the porting session, so known CVEs were not looked up. Reading the
  library: node text is inserted as HTML unless `core.force_text` is set (now set, see
  above); the `dnd` plugin, which also builds HTML from node text, is not enabled; the
  context menu labels are the module's own strings. jQuery comes from Odoo's
  `web._assets_jquery`, not from this module.
- Dependency: `dms` (OCA/dms, released for 19.0, LGPL-3).
