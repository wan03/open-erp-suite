# Clean-room record: contract_payment_token_demo_test

- Spec: specs/contract_recurring_revenue.md @ 4e1be49c808dd84792d96e6afa76ee51a195e0fe,
  with R28, R32 and acceptance test 14b amended for issue #191 (the maintainer's
  answers, issue #198). The addon holds the tests of `contract_payment_token` (sections
  D and E, acceptance tests 10-19, 21-23, 40 and 41) that need Community's demo payment
  provider.
- Spec sources: specs/\_sources/contract_recurring_revenue.md @
  4e1be49c808dd84792d96e6afa76ee51a195e0fe (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 00c92b9c-4e5a-4bd0-9b24-72fbc796e218, 2026-11-30
- Implementation session(s): 65099b1c-5209-4fce-9116-dace5a7e770a, 2026-12-29 (issue
  #191, the tests); 3d763abd-108e-499b-9e7f-e1b94da66011, 2026-12-29 (issue #198, the
  addon and test 14b); dfd657ab-3d72-45ac-9028-0bf6309c65f8, 2026-12-29 (issue #199,
  payment booking pinned in the shared data, test 10b)
- Reused code: none. The tests use Odoo Community's `payment_demo` (LGPL-3) through its
  public fields and methods (`demo_simulated_state`, `action_demo_set_done`,
  `action_demo_set_error`) and Community's test helpers. How payments are booked was
  read in Community's `account` and `account_payment` source
  (`account.move._get_invoice_in_payment_state`, `account.payment.create`,
  `payment.provider._ensure_payment_method_line`).
- Licence: AGPL-3, as `contract_payment_token`, whose tests it extends.
- Encountered forbidden material: none
