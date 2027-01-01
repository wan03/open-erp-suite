# Clean-room record: hr_timesheet_sheet_activity

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/services-survey.md §7 V10 (feature T4) @
  804e4cfac149901af3ca66ba193da0c673d152ee, and issue #299, which asks for reminders
  capped per person and period.
- Spec sources: specs/\_sources/services-survey.md @
  804e4cfac149901af3ca66ba193da0c673d152ee (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 0cae0ad3-30ba-4b2e-b3ea-acb7da7a2f8e, 2026-12-31 (the survey)
- Implementation session(s): fa345840-0a54-4e95-8a33-174df6cfe03f, 2026-12-31 (issue
  #299: ported 18.0 to 19.0, capped the reminders per person and period, fixed the
  review deadline of monthly and daily sheets, added tests and a browser tour, completed
  Spanish)
- Reused code: the whole module is OCA code, AGPL-3, authors CorporateHub (Brainbean
  Apps) and the Odoo Community Association, from the PyPI release 18.0.1.0.0.4 of
  OCA/timesheet (see `VENDORED.md`). Its authors are kept in `__manifest__.py` and in
  the file headers; "open-erp-suite contributors" was added for our changes. The port
  was written from OCA's `hr_timesheet_sheet` 19.0 and Odoo Community's `mail` source.
- Licence: AGPL-3, as upstream (`standards/licences.md`).
- Encountered forbidden material: none
