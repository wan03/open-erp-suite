# Clean-room record: l10n_do_ecf_website_sale

- Spec: specs/website_storefront.md @ e3d77049d59374102eeb28ac2516d70a984edfa5, section
  B.1 (R1, R2, R10-R34) and acceptance tests 1-24
- Spec sources: specs/\_sources/website_storefront.md @
  e3d77049d59374102eeb28ac2516d70a984edfa5 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 95ff0fb5-312a-4ded-a525-6e0010d029af, 2026-11-30
- Implementation session(s): 807f2068-9b5d-43df-a0be-96f4ba19db3a, 2026-11-30
- Reused code: none. The tax-display default follows the pattern of Odoo Community's
  `l10n_ar_website_sale` and the extra checkout step the pattern of
  `l10n_tw_edi_ecpay_website_sale` (both LGPL-3), as the spec says; no code was copied
  from them. OCA `website_sale_require_legal` (AGPL-3) is a module dependency only; its
  source was read to integrate with it, and none of it was copied.
- Encountered forbidden material: none
