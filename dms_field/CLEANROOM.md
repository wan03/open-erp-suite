# Clean-room record: dms_field

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/office-tools-survey.md @
  79c934af8bc26afc647b1c856a92d4897fd080b0, item T5 (section 6) and feature D5 (section
  2.1), and issue #309, whose rules add: a folder inside a record never shows files to
  someone who cannot open the record, or who can open it but not the files; a record
  that is deleted, archived, merged or renamed does not lose its files. Issue #328 adds:
  a record's folder takes the record's real name (an invoice posted, a contact or
  project renamed) while it keeps the name it was given at creation; a name a person
  typed is never changed; resetting an invoice to draft does not rename it back.
- Spec sources: specs/\_sources/office-tools-survey.md @
  79c934af8bc26afc647b1c856a92d4897fd080b0 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 8c10dfbe-81b6-4f77-b6f3-4aaac4e199c7, 2026-12-31 (the survey)
- Implementation session(s): 048d6359-f002-4f10-a0fc-fc32d7b5fe16, 2026-12-31 (issue
  #309: made installable on 19.0, record access on folders and files, folders kept on
  deletion and merge, folders of other models no longer shown, names shown as text in
  the tree, storage check fixed, tests, Spanish); a288bc4e-61e9-42b5-8143-5db869e25de4,
  2027-01-01 (issue #323: the access group made for a record follows the record's
  access, a hook for the records a template makes folders for, valid and unique folder
  names, jsTree check recorded); 54a49e58-ab19-496e-8a65-e2da2d5a4c02, 2027-01-01 (issue
  #328: a record's folder follows the record's name unless a person renamed it)
- Reused code: the module is OCA code from OCA/dms PR #576, commit
  `cdc18d50bb71bb40a0de5cdd12a180f6d2d7eaa3` (see `VENDORED.md`), authors Creu Blanca,
  Tecnativa, PyTech and the Odoo Community Association, kept in `__manifest__.py` and
  the file headers. It bundles jsTree 3.3.17 (MIT, `static/lib/jsTree/LICENSE`). The
  changes were written from the OCA `dms` 19.0.1.3.1 source (its security mixin, its
  `base.unlink` cascade, its directory model) and Odoo Community 19.0's partner merge
  wizard (`base/wizard/base_partner_merge.py`), by inheritance; nothing was copied.
- Licence: AGPL-3. Upstream's manifest says LGPL-3, but two of its files
  (`models/dms_field_template.py`, `views/dms_field_template_views.xml`) carry an AGPL-3
  header, so the module is distributed as AGPL-3 (`standards/licences.md`; asked on the
  issue).
- Encountered forbidden material: none
