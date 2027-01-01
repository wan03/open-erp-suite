# Clean-room record: helpdesk_mgmt_assign_method_hr_holidays

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/services-survey.md §7 (rank V3, feature H6) @
  804e4cfac149901af3ca66ba193da0c673d152ee, and issue #298.
- Spec sources: specs/\_sources/services-survey.md @
  804e4cfac149901af3ca66ba193da0c673d152ee (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 0cae0ad3-30ba-4b2e-b3ea-acb7da7a2f8e, 2026-12-31 (the survey)
- Implementation session(s): 1e3e38d6-f4ea-4d90-b094-0c96ad2e079d, 2026-12-31 (issue
  #298: port to 19.0, fixes, tests, Spanish)
- Reused code: the whole module is OCA code, AGPL-3, from the PyPI release named in
  `VENDORED.md`. Its authors are kept in `__manifest__.py` and in the file headers;
  "open-erp-suite contributors" was added for our changes. The 19.0 adaptations follow
  Odoo Community 19.0 source (website form builder, hr_holidays, mail activities).
- Licence: AGPL-3, as upstream (`standards/licences.md`).
- Encountered forbidden material: none
