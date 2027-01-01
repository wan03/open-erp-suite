# Clean-room record: l10n_do_payment_binance_merchant

- Spec: specs/payment_binance_pay.md @ df3b65622a7ecc2955213be2eaef5293b774faa1 (step
  S5: R110-R113, with R120, M21, M22 and open question Q6 at its default; acceptance
  tests 35-37; issue #264)
- Spec sources: specs/\_sources/payment_binance_pay.md @
  df3b65622a7ecc2955213be2eaef5293b774faa1 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: cc91b2f0-6a90-406d-a5cf-9d8f9cafb434, 2026-12-31
- Implementation session(s): 08fede39-d2af-4645-aa31-1e999c5fb2e0, 2026-12-31 (issue
  #264, step S5)
- Reused code: none. The module extends this repository's `payment_binance_merchant`
  (setup decisions: `_get_decision_topics`, `_record`, `_record_scope_domain`,
  `_binance_check_can_enable`) and `l10n_do_dgii_formats` (the journal's
  `l10n_do_dgii_payment_method`), and Odoo Community 19.0 `account_payment` (LGPL-3: the
  provider's `journal_id`), through their fields and methods. No code was copied.
- Notice: the Dominican notice is our own wording of the facts R112 lists, with the
  sources R112 names.
- Encountered forbidden material: none
