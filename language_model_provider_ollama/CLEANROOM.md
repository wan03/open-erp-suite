# Clean-room record: language_model_provider_ollama

- Spec: specs/crm_lead_suggestion.md @ 9c385ee9444c8c601ff75dc7f6e06805b8c33879
  (section E.1, R70 to R74, and acceptance tests 20 to 26 of step 2a; rules R1, R3,
  R13, R14, R16, R17 and R18 where they apply to this kind)
- Spec sources: specs/\_sources/crm_lead_suggestion.md @
  9c385ee9444c8c601ff75dc7f6e06805b8c33879 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: cb7726ad-41ee-4016-aa12-ac1186c7ab0a, 2026-12-31
- Implementation session(s): e560e91e-6e73-47c1-96b3-425784d82ed3, 2026-12-31
- Reused code: none copied. The module extends our `language_model_provider` (LGPL-3)
  by inheritance (`selection_add` on `kind`, `_kind_defaults`, `_http_send`,
  `_http_json`) and inherits its provider form view. The request and answer formats are
  those the spec gives for Ollama's HTTP API (MIT). HTTP goes through `requests`, an
  Odoo requirement.
- Licence: LGPL-3. Dependency `language_model_provider` is ours, LGPL-3.
- Encountered forbidden material: none
