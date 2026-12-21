# Clean-room record: l10n_do_bank_payment_file

- Spec: specs/l10n_do_bank_payment_file.md @ 12899b20f66f241e06359a662f54d8e14ccf5720
  (R1-R54, Appendices A-C and acceptance tests 1-18)
- Spec sources: specs/\_sources/l10n_do_bank_payment_file.md @
  12899b20f66f241e06359a662f54d8e14ccf5720 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 89095f7a-3aa9-48e6-9558-a271944425cc, 2026-11-30
- Implementation session(s): bb6f31e6-8375-4a46-80d2-a09e6da5cf58, 2026-11-30
- Reused code: none copied. The module extends by inheritance OCA
  `account_payment_batch_oca` 19.0.2.2.0.3 and `account_payment_base_oca` (AGPL-3):
  `account.payment.order.generate_payment_file` and `draft2open`,
  `account.payment.method.line._compute_default_date_prefered`, and the payment order
  and method line forms; and Odoo Community 19.0 (LGPL-3):
  `account.payment.method._get_payment_method_information`,
  `account.payment._get_method_codes_using_bank_account`, `res.bank` and
  `res.partner.bank` and their views. The bank directory and the expected files of the
  tests are the spec's Appendix A and acceptance tests 9-13, transcribed.
- Licence: AGPL-3, because the module depends on AGPL-3 `account_payment_batch_oca`
  (`standards/licences.md`; spec R2, Q11).
- Encountered forbidden material: none
