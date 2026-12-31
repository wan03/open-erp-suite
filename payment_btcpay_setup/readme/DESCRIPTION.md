This module helps a small business without a specialist to set up crypto payments on a
BTCPay Server provider (`payment_btcpayserver` with `payment_btcpay_coins`) and to go
live only when the legal and tax choices are made:

- the **connection test** of the provider runs twelve checks in order (address, server,
  API key, permissions, store, server version and nodes, webhook, whether BTCPay can
  reach this database, coins on the store, exchange rates, store settings, legal and
  tax choices). Each result is "Passed", "Warning", "Error" or "Not checked"; every
  warning and error says what is wrong and what to do, never shows a key, and the
  results are kept on the provider with the time and the user. The test only reads from
  BTCPay;
- a **checklist** "Getting started" on the provider form marks the eight steps from the
  BTCPay address to the provider enabled;
- a **guide** in Spanish walks through the whole setup, from the server to the day to
  day;
- four **legal and tax choices** per company (identification of the customer above an
  amount, notice about crypto currencies, what a refund returns, network fee), each
  shown with its sources, with no option preselected. Every choice is kept with who made
  it and when, and written to the provider's change log;
- a BTCPay provider cannot be **enabled** while a choice is missing. In test mode the
  payment form says that choices are missing.

Specification: `specs/payment_btcpay_coins.md` (module M2, sections 8 and 10).
