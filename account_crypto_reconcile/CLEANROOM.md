# Clean-room record: account_crypto_reconcile

- Spec: specs/payment_crypto_treasury.md @ ba8cd8e0cc5bc60f225559554ff5427b8262c8fe
  (module M5: section J, R80-R86, the Data section's statement models, acceptance test
  38, the matching part of test 37 and journey Tour D)
- Spec sources: specs/\_sources/payment_crypto_treasury.md @
  ba8cd8e0cc5bc60f225559554ff5427b8262c8fe (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 2d682c26-4cca-44dc-b79e-9d915ccb44ed, 2026-12-31
- Implementation session(s): e59562cc-cf02-4c56-b958-27c67d2f3ad3, 2026-12-31
- Reused code: none copied. The module extends `account_crypto_ledger` of this
  repository (LGPL-3) by inheritance (`account.crypto.movement`, `account.crypto.log`,
  `account.crypto.operation.mixin`) and uses Odoo Community 19.0 (LGPL-3) APIs only.
  `pyproject.toml` follows the other modules of this repository.
- Licence: LGPL-3; the only dependency is `account_crypto_ledger` (LGPL-3).
- Encountered forbidden material: none
