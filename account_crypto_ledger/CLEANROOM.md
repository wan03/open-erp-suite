# Clean-room record: account_crypto_ledger

- Spec: specs/payment_crypto_treasury.md @ ba8cd8e0cc5bc60f225559554ff5427b8262c8fe
  (module M1: sections B, C, D and I, the Data section, ledger acceptance tests 1-16 and
  journeys Tour A and Tour B)
- Spec sources: specs/\_sources/payment_crypto_treasury.md @
  ba8cd8e0cc5bc60f225559554ff5427b8262c8fe (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 2d682c26-4cca-44dc-b79e-9d915ccb44ed, 2026-12-31
- Implementation session(s): cbb2f645-8af3-43da-bf83-fe9e061becc0, 2026-12-31
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3) by
  inheritance: `account.move` (buttons to pay or refund in crypto assets),
  `account.move.line` (link to the crypto movement) and `res.company`. Payments use
  Community's `account.payment.register` and reversals use
  `account.move._reverse_moves`. `pyproject.toml` follows the other modules of this
  repository.
- Licence: LGPL-3; the only dependency is Community `account`.
- Encountered forbidden material: none
