# Clean-room record: dms_file_search

- Spec: specs/office-tools-survey.md @ 79c934af8bc26afc647b1c856a92d4897fd080b0, item T6
  (section 6) and feature D6 (section 2.1). The rules of issue #300 add to it: a search
  never shows a file, its name or a piece of its text to someone who cannot open the
  file; a file that cannot be read is listed as not indexed; the three storage types are
  tested; user-visible strings are in Spanish. The survey has no behaviour spec for T6
  (its R11 asks for one), so the choices below are marked "(implementer's choice)" in
  the code and the tests, and are asked about on the issue.
- Spec sources: specs/\_sources/office-tools-survey.md @
  79c934af8bc26afc647b1c856a92d4897fd080b0 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 8c10dfbe-81b6-4f77-b6f3-4aaac4e199c7, 2026-12-31
- Implementation session(s): c4ff55cc-1ff2-4632-8421-29c90085e430, 2026-12-31;
  048d6359-f002-4f10-a0fc-fc32d7b5fe16, 2026-12-31 (issue #309, the maintainer's answers
  to #300: a text search returns only matches, the filter "Include not indexed", the
  count of unread files, plain text read in UTF-8 or Windows-1252 in every storage,
  matching with and without accents)
- Reused code: none. The module extends OCA's `dms` 19.0.1.3.1 (LGPL-3, from PyPI) by
  inheritance. It calls Odoo Community's `ir.attachment._index` (LGPL-3, extended by
  `attachment_indexation`) to read text, and reads Community's attachment index. The
  order in which a file's content is looked up (filestore attachment, then database,
  then linked attachment) follows `dms.file._compute_content`, read in the `dms` wheel.
  The notice of unread files extends the `dms` list and kanban renderers
  (`dms.ListRenderer`, `dms.KanbanRenderer`) by template inheritance. No code was
  copied.
- Licence: LGPL-3. Its dependencies `dms` and `attachment_indexation` are LGPL-3, and
  `pdfminer.six` is MIT (`standards/licences.md`).
- Encountered forbidden material: none
