# Clean-room record: l10n_do_dgii_formats

- Spec: specs/l10n_do_dgii_formats.md @ ad6bbaf96afeddad484569e9d549b8d20431bc1b
- Spec sources: specs/\_sources/l10n_do_dgii_formats.md @
  ad6bbaf96afeddad484569e9d549b8d20431bc1b (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 0a084dbc-9b1e-459d-b13d-99e80c705c6f, 2026-11-24
- Implementation session(s): c93433d5-4d8b-4af4-bdfb-d64db7701b05, 2026-11-26;
  658cbfe5-3e9c-4408-b9cf-173cbc4bc7f6, 2026-11-28 (issue #19: the ISR checks from
  DGII's pre-validator, taken from the maintainer's runs of DGII's tool as reported in
  the issue, not from the spec's sources)
- Reused code: none. The chart-template presets and the post-init hook follow the
  pattern of this repository's `l10n_do_ecf` (LGPL-3); the payment and reconciliation
  data are read through Odoo Community's `account` models (LGPL-3). No code was copied.
- Third-party data: DGII's 609 country list and code lists, as restated in the spec's
  Appendices B and D; ISO 3166-1 numeric codes from Babel's CLDR data (BSD-3-Clause),
  which Odoo already requires.
- Encountered forbidden material: none
