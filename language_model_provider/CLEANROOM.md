# Clean-room record: language_model_provider

- Spec: specs/crm_lead_suggestion.md @ 9c385ee9444c8c601ff75dc7f6e06805b8c33879
  (sections 1, 2, A, B, C and D, R1 to R56, and acceptance tests 1 to 19 of step 1)
- Spec sources: specs/\_sources/crm_lead_suggestion.md @
  9c385ee9444c8c601ff75dc7f6e06805b8c33879 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: cb7726ad-41ee-4016-aa12-ac1186c7ab0a, 2026-12-31
- Implementation session(s): 26a71d96-3841-4a01-8586-31187bcdc0ef, 2026-12-31
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3) by
  inheritance: `res.company`, `res.partner` (with `mail.thread`'s `message_post`),
  `res.config.settings` and the general settings view of `base_setup`, and uses
  Community's `res.currency._convert`, `@api.autovacuum`, `LazyTranslate` and
  `format_date`/`format_time`. HTTP helpers use `requests`, an Odoo requirement.
- Licence: LGPL-3. Dependencies `base_setup` and `mail` are Odoo Community, LGPL-3.
- Encountered forbidden material: none
