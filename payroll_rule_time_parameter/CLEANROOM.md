# Clean-room record: payroll_rule_time_parameter

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/hr-payroll-survey.md §6 (rank H2) @
  04521f41048ebaf29e869c824b430544570e072b, and issue #239 (part 1).
- Spec sources: specs/\_sources/hr-payroll-survey.md @
  acb3ae8ba6a63f661fff2d1f208f977f9ef4856b (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: a0f46078-4041-40af-b2b1-107893821853, 2026-12-31 (the survey)
- Implementation session(s): d95f4f1a-19ad-4b6e-a8ed-0ebe4840ead1, 2026-12-31 (issue
  #239: made installable on 19.0, fixed the lookup for several companies, zero values
  and missing values, added tests, a browser tour and Spanish)
- Reused code: the whole module is OCA code, LGPL-3, authors nimarosa, appstogrow and
  the Odoo Community Association, from OCA/payroll branch `18.0`, commit
  `92829fe5fd794d9704d852a090f829e1948b38bc` (see `VENDORED.md`). Its authors are kept
  in `__manifest__.py` and in the file headers; "open-erp-suite contributors" was added
  for our changes. Code read for the port: the released 19.0 OCA `payroll` wheel
  (19.0.1.0.2.8) and Odoo Community 19.0.
- Licence: LGPL-3, as the upstream manifest.
- Encountered forbidden material: none
