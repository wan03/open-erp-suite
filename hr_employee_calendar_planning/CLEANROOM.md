# Clean-room record: hr_employee_calendar_planning

- Spec: none of our own. This is OCA's module, vendored to fix it, not a module written
  from a spec. The work item is specs/services-survey.md §7 V9 and §8 finding 1 @
  804e4cfac149901af3ca66ba193da0c673d152ee, and issue #299.
- Spec sources: specs/\_sources/services-survey.md @
  804e4cfac149901af3ca66ba193da0c673d152ee (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 0cae0ad3-30ba-4b2e-b3ea-acb7da7a2f8e, 2026-12-31 (the survey)
- Implementation session(s): fa345840-0a54-4e95-8a33-174df6cfe03f, 2026-12-31 (issue
  #299: reproduced the failure of Community's `hr_holidays` demo data on several
  creation dates, found its cause in Community's demo data and this module's code, fixed
  it, added tests and completed Spanish); a3697c53-8cf4-4031-a113-cca3bd2b43dc,
  2027-01-01 (issue #339: reproduced the failure to duplicate an employee, fixed it,
  made the copy test fail when the copy fails); fd788e24-45ce-468d-934e-980c8db66df4,
  2027-01-01 (issue #341: reproduced the access error when an HR manager changes a
  planning line whose calendar has public holidays, fixed it, added tests and a tour)
- Reused code: the whole module is OCA code, AGPL-3, authors Tecnativa and the Odoo
  Community Association, from the PyPI release 19.0.1.4.3 of OCA/hr (see `VENDORED.md`).
  Its authors are kept in `__manifest__.py` and in the file headers; "open-erp-suite
  contributors" was added for our changes. The fixes were written from Odoo Community's
  `hr`, `hr_holidays`, `resource`, `web` and ORM source.
- Licence: AGPL-3, as upstream (`standards/licences.md`).
- Encountered forbidden material: none
