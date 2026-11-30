# Clean-room record: l10n_do_dgii_returns

- Spec: specs/l10n_do_dgii_returns.md @ 026b6b3fd621f6c376fa53cb0b2b7aa4f68bf3e4
- Spec sources: specs/\_sources/l10n_do_dgii_returns.md @
  026b6b3fd621f6c376fa53cb0b2b7aa4f68bf3e4 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: bb2c9624-da83-4f03-8d6d-46fc1cf78a92, 2026-11-30
- Implementation session(s): 4215ce0b-4d58-4ae8-8ca9-dca5fecea0f3, 2026-11-30 (issue
  #108)
- Reused code: none copied. Documents, amounts, withholdings and the 607 payment split
  are computed by this repository's `l10n_do_dgii_formats` (LGPL-3), which this module
  calls (R2); this change adds the journal item to its withholding records so that the
  closing entry can find their accounts. The chart-template presets and the post-init
  hook follow the pattern of `l10n_do_dgii_formats`. Journal entries, reversals and lock
  dates use Odoo Community's `account` models (LGPL-3).
- Third-party data: DGII's box numbers, Spanish box names, formulas and IR-17 rates, as
  restated in the spec's Appendices A, B and D.
- Encountered forbidden material: none
