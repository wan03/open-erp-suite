# Clean-room record: payment_crypto_receipt

- Spec: specs/payment_crypto_treasury.md @ ba8cd8e0cc5bc60f225559554ff5427b8262c8fe
  (module M2: section E.1 to E.3, the Data section rows of M2, receipt acceptance tests
  17 to 22; not the provider glue of E.4 and E.5, which are M6 and M7)
- Spec sources: specs/\_sources/payment_crypto_treasury.md @
  ba8cd8e0cc5bc60f225559554ff5427b8262c8fe (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 2d682c26-4cca-44dc-b79e-9d915ccb44ed, 2026-12-31
- Implementation session(s): a8fdd6fb-c40e-4c10-9081-38ddc77e09e7, 2026-12-31
- Reused code: none copied. The module extends Odoo Community 19.0 (LGPL-3) by
  inheritance: `payment.transaction` (after `account_payment`'s `_post_process`),
  `payment.provider`, `account.payment`, and the views
  `payment.payment_transaction_form`, `payment.payment_provider_form` and
  `account.view_account_payment_form`. It posts through `account_crypto_ledger`'s
  movement API. `pyproject.toml` follows the other modules of this repository.
- Licence: LGPL-3; dependencies Community `account_payment` (LGPL-3) and
  `account_crypto_ledger` (LGPL-3, this repository).
- Encountered forbidden material: none
