# Clean-room record: hr_appraisal_oca

- Spec: none of our own. This is a port of an OCA module, not a module written from a
  spec. The work item is specs/hr-payroll-survey.md §6 (rank H13) @
  04521f41048ebaf29e869c824b430544570e072b, and issue #315, which also sets the access
  rules tested here (R1: an employee sees only their own appraisals; R2: a manager only
  those of their own people; R3: what a manager writes stays hidden from the employee
  until it is shared), and issue #327 (what the employee writes stays hidden from
  everyone but them and the appraisal HR officers until they publish it).
- Spec sources: specs/\_sources/hr-payroll-survey.md @
  acb3ae8ba6a63f661fff2d1f208f977f9ef4856b (not read by the implementation session)
- Spec session: a0f46078-4041-40af-b2b1-107893821853, 2026-12-31 (the survey)
- Implementation session(s): 2abe3c9c-2c7e-405d-9fea-78923b948b6c, 2027-01-01 (issue
  #315: made installable on 19.0, fixed the access and confidentiality bugs listed in
  `VENDORED.md`, added tests, browser tours and Spanish);
  74b9df0f-755f-49f2-8238-ec2861bcad51, 2027-01-01 (issue #327: the employee's
  unpublished self-assessment protected on the server, with tests, tours, Spanish and a
  migration script)
- Reused code: the whole module is OCA code, AGPL-3, authors Fundación Esment and the
  Odoo Community Association, from the published wheel
  `odoo_addon_hr_appraisal_oca-18.0.1.2.3.2` (sha256
  `9f6f25f2ebc0db653dd0f7ac858a6cd582620d14e70dab25fb2754a0dfa6902b`, see
  `VENDORED.md`). Its authors are kept in `__manifest__.py` and in the file headers;
  "open-erp-suite contributors" was added for our changes. Code read for the port: Odoo
  Community 19.0 (`hr`, `mail`, `web`, `web_tour`).
- Licence: AGPL-3, as the upstream manifest.
- Encountered forbidden material: none. `readme/USAGE.md` was rewritten in our own words
  rather than kept, because its upstream text could not be checked against Odoo's
  documentation from here.
