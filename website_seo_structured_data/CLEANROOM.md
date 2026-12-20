# Clean-room record: website_seo_structured_data

- Spec: specs/website_storefront.md @ e3d77049d59374102eeb28ac2516d70a984edfa5 (section
  B.2, R40–R49, and acceptance tests 25–31)
- Spec sources: specs/\_sources/website_storefront.md @
  e3d77049d59374102eeb28ac2516d70a984edfa5 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 95ff0fb5-312a-4ded-a525-6e0010d029af, 2026-11-30
- Implementation session(s): 86967ea8-3ce4-4ae4-8269-3aa2ce697c0a, 2026-11-30;
  d4962609-36cf-4933-bea1-ff1801eddfa6, 2026-12-19 (rendering tests with `website_sale`
  installed)
- Reused code: none. The module extends Odoo Community's `website` (LGPL-3) by
  inheritance and calls its public helpers (`get_base_url`, `ir.http._url_localized`,
  `odoo.tools.json.scriptsafe`). No code was copied.
- Encountered forbidden material: none
