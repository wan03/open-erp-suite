# Clean-room record: account_dms_field

- Spec: none of its own. The work item is issue #323, the follow-up of #309 (question 3)
  and of specs/office-tools-survey.md @ 79c934af8bc26afc647b1c856a92d4897fd080b0, item
  T5 (section 6, "a document folder inside each partner, invoice or project form") and
  feature D5 (section 2.1). The issue's rules add: the access and lifecycle rules are
  those of `dms_field`; someone who may not open the record never sees its files, its
  folder's name or how many files it has; a posted invoice's folder still takes files; a
  cancelled or deleted draft does not lose them.
- Spec sources: specs/\_sources/office-tools-survey.md @
  79c934af8bc26afc647b1c856a92d4897fd080b0 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 8c10dfbe-81b6-4f77-b6f3-4aaac4e199c7, 2026-12-31 (the survey)
- Implementation session(s): a288bc4e-61e9-42b5-8143-5db869e25de4, 2027-01-01 (issue
  #323); 54a49e58-ab19-496e-8a65-e2da2d5a4c02, 2027-01-01 (issue #328: the folder
  follows the record's name)
- Reused code: none. The module adds `dms_field`'s mixin to the invoices model and its
  folder field to the form, as `dms_field` does for contacts, by inheritance. It was
  written from `dms_field` in this repository and Odoo Community 19.0's
  account/views/account_move_views.xml (the form `account.view_move_form`, its notebook
  and `move_type`) and account/models/account_move.py (`is_invoice`). No code was
  copied.
- Licence: AGPL-3, because it depends on `dms_field`, which is AGPL-3
  (`standards/licences.md`).
- Encountered forbidden material: none
