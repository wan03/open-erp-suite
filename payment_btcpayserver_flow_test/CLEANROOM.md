# Clean-room record: payment_btcpayserver_flow_test

- Spec: none of our own. Tests of the port of `payment_btcpayserver`, issue #222 (point
  5).
- Spec sources: none (no spec session).
- Spec session: none.
- Implementation session(s): f34b83fd-0ddf-4ab8-8516-8b5552e45887, 2026-12-31 (issue
  #222)
- Reused code: none. The tests use `payment_btcpayserver`'s fake BTCPay server and
  Community's test helpers (`payment`, `account_payment`).
- Licence: GPL-3, because it depends on `payment_btcpayserver` (GPL-3,
  `standards/licences.md`).
- Encountered forbidden material: none
