# Clean-room record: crm_lead_suggestion

- Spec: specs/crm_lead_suggestion.md @ 9c385ee9444c8c601ff75dc7f6e06805b8c33879
  (sections 1, 2 and F, R110 to R160, and acceptance tests 40 to 73 of step 2c)
- Spec sources: specs/\_sources/crm_lead_suggestion.md @
  9c385ee9444c8c601ff75dc7f6e06805b8c33879 (not read by the implementation sessions, as
  `standards/role-impl.md` requires)
- Spec session: cb7726ad-41ee-4016-aa12-ac1186c7ab0a, 2026-12-31
- Implementation session(s): an earlier session of issue #259 whose work was saved after
  its connection was lost (commit "[WIP] work saved after the session was cut off"), and
  c5c583e1-3a6e-46fc-a808-7b53a257a735, 2026-12-31
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3) by
  inheritance: `crm.lead` and its form view, `res.company`, `res.config.settings` and
  the CRM settings view, and opens Community's `mail.compose.message` and
  `mail.activity` forms. It uses the interface, masking and fake model of our own
  `language_model_provider` (LGPL-3).
- Licence: LGPL-3. Dependencies `crm` (Odoo Community, LGPL-3) and
  `language_model_provider` (this repository, LGPL-3).
- Encountered forbidden material: none
