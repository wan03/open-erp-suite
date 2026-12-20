# Clean-room record: l10n_do_dgii_formats

- Spec: specs/l10n_do_dgii_formats.md @ ad6bbaf96afeddad484569e9d549b8d20431bc1b;
  section O (R96-R101) @ a559297f2bdd4e33e805ac042aff5310df0b0267
- Spec sources: specs/\_sources/l10n_do_dgii_formats.md @
  ad6bbaf96afeddad484569e9d549b8d20431bc1b and @ a559297 (not read by the implementation
  sessions, as `standards/role-impl.md` requires)
- Spec session: 0a084dbc-9b1e-459d-b13d-99e80c705c6f, 2026-11-24 (R1-R95);
  52265172-ee57-4a3c-9418-848d608faa5c, 2026-11-30 (section O, R96-R101, issue #25)
- Implementation session(s): c93433d5-4d8b-4af4-bdfb-d64db7701b05, 2026-11-26;
  658cbfe5-3e9c-4408-b9cf-173cbc4bc7f6, 2026-11-28 (issue #19: the ISR checks from
  DGII's pre-validator, taken from the maintainer's runs of DGII's tool as reported in
  the issue, not from the spec's sources); 27d8883e-8f87-4a79-9c93-52fb793edacc,
  2026-11-30 (issue #29: section O, R96-R101, and R39's ITBIS-withheld date check as
  measured by the maintainer and stated in the issue);
  40950fd0-55d9-4f2b-9ac4-f3aafbfe5eaf, 2026-11-30 (issue #146: regenerated .pot,
  Spanish review and es_DO test; translations written from the module's own English
  terms); d9ec95e3-ca16-462c-a19f-6f369ac89969, 2026-11-30 (issue #156: tests only; the
  payment order tests drive OCA's `account_payment_batch_oca` (AGPL-3) through its
  public methods, as a test-time dependency that is not in the manifest; no code
  copied); db0ea348-3d1c-4674-a144-1ac3921bd7a7, 2026-11-30 (issue #163: outstanding
  accounts on the bank and cash payment method lines of Dominican companies, the fix the
  maintainer chose in the issue; the spec does not cover it. Follows Odoo Community's
  `account.journal._assign_outsanding_account_to_payment_method_lines()` pattern
  (LGPL-3) without copying it. The tests run against OCA's `account_payment_batch_oca`
  (AGPL-3) where it is installed, as a test-time dependency kept out of the manifest;
  the module only reads its `payment_order_ok` field by name; no code copied)
- Reused code: none. The chart-template presets and the post-init hook follow the
  pattern of this repository's `l10n_do_ecf` (LGPL-3); the payment and reconciliation
  data are read through Odoo Community's `account` models (LGPL-3). No code was copied.
- Third-party data: DGII's 609 country list and code lists, as restated in the spec's
  Appendices B and D; ISO 3166-1 numeric codes from Babel's CLDR data (BSD-3-Clause),
  which Odoo already requires.
- Encountered forbidden material: none
