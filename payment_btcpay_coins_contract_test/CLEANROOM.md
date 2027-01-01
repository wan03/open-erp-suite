# Clean-room record: payment_btcpay_coins_contract_test

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4. The
  addon is the test-only module that section 15 names; it holds the parts of acceptance
  tests 10 (place `contract`) and 21 (place `donation`) that need a module
  `payment_btcpay_coins` does not depend on, and the sale-order side of R34, R35, R37
  and R50 that issue #254 asks for.
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): edf994ab-cae8-489d-a4c0-a9e972f21150, 2026-12-31
- Reused code: none. The tests use OCA's `contract` (AGPL-3) and Odoo Community's
  `website_payment` and `sale` (LGPL-3) through their public routes, fields and methods,
  read in their source (`/donation/pay`, `/donation/transaction/<minimum_amount>`,
  `payment.transaction._send_donation_email`, `contract.contract`,
  `account.move.line.contract_line_id`, `payment.transaction._post_process` of `sale`).
- Licence: AGPL-3, because it depends on the AGPL-3 `contract`
  (`standards/licences.md`).
- Encountered forbidden material: none
