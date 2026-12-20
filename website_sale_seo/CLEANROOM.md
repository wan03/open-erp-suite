# Clean-room record: website_sale_seo

- Spec: specs/website_storefront.md @ e3d77049d59374102eeb28ac2516d70a984edfa5 (section
  B.3, R50-R64, and acceptance tests 32-43; R2 for translations)
- Spec sources: specs/\_sources/website_storefront.md @
  e3d77049d59374102eeb28ac2516d70a984edfa5 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 95ff0fb5-312a-4ded-a525-6e0010d029af, 2026-11-30
- Implementation session(s): 40f759b9-7150-466e-863a-7dda1bb32f4a, 2026-11-30;
  9ed5aec7-c529-4925-a8fb-61e3f9d383a9, 2026-12-19 (issue #167: test of R60 for other
  fields); 3cd9f225-909c-48b8-a397-b412438deafc, 2026-12-19 (issue #173: R61 responses
  stay private when Community marks them public); 6238e375-99d9-4ef8-aac1-62c84fd49d36,
  2026-12-20 (issue #175: R61 also for URLs with an access_token)
- Reused code: Odoo Community 19.0 (LGPL-3), by inheritance. The `t-options` dicts of
  four image fields in `website_sale/views/templates.xml`,
  `website_sale/views/product_tile_templates.xml` and
  `website/views/website_templates.xml` are repeated in `views/templates.xml` so that
  options can be added to them, and the signature of `content_image` in
  `web/controllers/binary.py` is repeated to override it. No other code was copied.
- Licence: LGPL-3. No AGPL code is copied and no OCA module is a dependency.
- Encountered forbidden material: none
