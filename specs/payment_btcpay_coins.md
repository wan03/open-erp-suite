---
module:
  payment_btcpay_coins, payment_btcpay_setup, payment_btcpay_refund,
  sale_payment_btcpay, pos_online_payment_btcpay,
  website_sale_resource_booking_payment_hold, contract_payment_link,
  website_sale_contract_payment_link, website_sale_payment_btcpay
status: ready
spec_session: 1e5143b7-1f48-4029-ac22-890c425f0f8f
date: 2026-12-31
---

# Crypto wherever online payments work: coins, places, amounts, refunds and setup on BTCPay Server

## Purpose

A small business that runs its own BTCPay Server wants its customers to be able to pay
in crypto everywhere they can already pay online: the web shop, an online quotation or
its down payment, an invoice in the customer portal, a payment link, a donation form, a
point of sale order paid from the customer's phone, a self-order kiosk, a booking sold
in the shop, and the periodic invoices of a contract. The coins are Bitcoin on-chain,
Bitcoin over Lightning, USDT on the networks BTCPay's USDT plugin supports, and Monero
through BTCPay's community Monero plugin.

The business's staff choose which coins to accept and where, see what was received and
what is wrong with a payment (too little, too much, too late), refund in the coin the
customer used, and set the whole thing up from a guide with a connection test that says
what is wrong. Customers see which coins are accepted before they leave the page, pay an
amount quoted in the currency of the document they are paying, and are never charged for
an order that was not fully paid.

This spec covers issue #216. It adds nine modules of ours on top of the BTCPay provider
module `payment_btcpayserver` (BTCPay Server team, GPL-3), whose port to 19.0 is a
separate issue.

"(our design)" marks behaviour that no source prescribes and that this spec chose.
"(base)" marks behaviour that `payment_btcpayserver` already has and that our modules
rely on without re-implementing it. "(Community)" marks behaviour of Odoo Community
19.0.

### Terms used in this spec

| Term                 | Meaning                                                                                                                                                                                       |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| BTCPay provider      | A `payment.provider` with `code = 'btcpayserver'` (base).                                                                                                                                     |
| BTCPay invoice       | The invoice that BTCPay Server creates for one payment attempt (Greenfield `InvoiceData`). Never confused with a customer invoice (`account.move`), which this spec calls "customer invoice". |
| BTCPay method id     | The identifier BTCPay's Greenfield API gives a way of paying, for example `BTC-CHAIN`, `BTC-LN`, `USDT-TRON`, `XMR-CHAIN` (section 3).                                                        |
| Coin                 | A way of paying offered to customers: one `payment.method` record of ours that maps to one or more BTCPay method ids (section 3). "Bitcoin", "Bitcoin Lightning", "USDT (Tron)", "Monero"…    |
| Place                | Where a payment starts: shop, quotation, invoice, link, donation, POS, self-order, contract (section 4). Our `payment.btcpay.place`.                                                          |
| Coin availability    | One row per BTCPay provider and coin: the places where the coin is offered and the minimum and maximum amounts (section 4). Our `payment.btcpay.coin.availability`.                           |
| Document             | What the customer pays: sale order, customer invoice, POS order, or nothing (a bare payment link or a donation).                                                                              |
| Document currency    | The currency of the payment transaction, which Community takes from the document (Community).                                                                                                 |
| Payment window       | How long a BTCPay invoice accepts payment at the rate it fixed when it was created (BTCPay `expirationMinutes`). The rate lock.                                                               |
| Monitoring window    | How long BTCPay keeps watching an expired invoice for late payments (BTCPay `monitoringMinutes`).                                                                                             |
| Received value       | What the customer actually paid, in the document currency, at the rate the BTCPay invoice fixed: BTCPay's `paidAmount`.                                                                       |
| Review               | A record that tells staff a crypto payment needs a decision: underpaid, late, overpaid, marked by hand, not confirmed, without an open document (section 6). Our `payment.btcpay.review`.     |
| Credited transaction | A done `payment.transaction` that a review creates to book money that BTCPay received outside the normal flow (R52). It is never sent to BTCPay.                                              |
| Refund task          | A record that asks a person to send a refund by hand from the business's own wallet, for coins whose BTCPay wallet cannot send (section 9). Our `payment.btcpay.refund.task`.                 |
| Policy choice        | A legal or tax setting where the sources allow more than one reading. The business picks one option; who picked it and when is kept (section 8). Our `payment.btcpay.policy.choice`.          |
| Fake BTCPay          | The test double of section 15.1 that replaces every HTTP call to BTCPay Server in tests.                                                                                                      |

---

## 1. Modules and how to split the work

| #   | Module                                       | What it does                                                                                                                                                                      | `depends`                                        | Licence (Q1) |
| --- | -------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ | ------------ |
| M1  | `payment_btcpay_coins`                       | Coins as payment methods, places and per-place coins, invoice options (payment window, monitoring, confirmations), outcomes and reviews, status page, webhook hardening, secrets. | `payment_btcpayserver`, `account_payment`        | GPL-3        |
| M2  | `payment_btcpay_setup`                       | Connection test with a diagnosis per check, setup guide in Spanish, policy choices (legal and tax), gate before going live.                                                       | `payment_btcpay_coins`                           | GPL-3        |
| M3  | `payment_btcpay_refund`                      | Refunds per coin: BTCPay pull payments with the claim link sent to the customer, manual refund tasks with the customer's address, proof and no double refund.                     | `payment_btcpay_coins`, `portal`                 | GPL-3        |
| M4  | `sale_payment_btcpay`                        | Places "shop" and "quotation"; no second payment of a quotation while a crypto payment is being confirmed; payments on cancelled orders. Auto-installed.                          | `sale`, `payment_btcpay_coins`                   | GPL-3        |
| M5  | `website_sale_resource_booking_payment_hold` | Keep shop bookings held while their online payment is being confirmed; tell staff when a payment arrives for a booking that was already released.                                 | `website_sale_resource_booking`                  | AGPL-3       |
| M6  | `pos_online_payment_btcpay`                  | Places "POS" and "self-order"; waiting screens instead of errors; late or orphan payments; coins fit for a counter. Auto-installed.                                               | `pos_online_payment`, `payment_btcpay_coins`     | GPL-3        |
| M7  | `contract_payment_link`                      | Contracts paid by a link sent with each period's invoice, with reminders and the existing stop rule, for any redirect provider including BTCPay.                                  | `contract_payment_token`                         | AGPL-3       |
| M8  | `website_sale_contract_payment_link`         | Contract products sold in the shop without a saved payment method when their template is paid by link. Auto-installed.                                                            | `website_sale_contract`, `contract_payment_link` | AGPL-3       |
| M9  | `website_sale_payment_btcpay`                | Place "shop" for orders with a website; the shop checkout tour. Auto-installed.                                                                                                   | `website_sale`, `sale_payment_btcpay`            | GPL-3        |

M9 exists because the `sales` profile of the distribution has `sale` without
`website_sale`, so M4 must not depend on the shop. `pos_online_payment_self_order`
behaviour (place "self-order") is in M6, which checks at run time whether that module is
installed (our design: no separate module, because the self-order glue is a few lines in
the same transaction hooks).

**Order of work and parallelism** (each row can be one issue):

1. **M1** first. It needs the 19.0 port of `payment_btcpayserver` merged (assumptions in
   section 2.2).
2. After M1, **M2, M3, M4 and M6 can run at the same time**: they touch different models
   and different controllers. M3 adds the "Devolver" buttons to M1's review form through
   view inheritance only. **M9** follows M4 (it is small and may be in the same issue).
3. **M7 does not need BTCPay at all and can start now**, in parallel with M1. **M8**
   starts after M7.
4. **M5 does not need BTCPay and can start now.**

Common facts for all nine (our design unless noted):

- Names follow `standards/naming.md`: OCA style `<area>_<what>`; none contains "Odoo" or
  equals an Odoo Enterprise app name. On 2026-12-31 PyPI had no `odoo-addon-` package
  with any of these names, and OCA/contract has no `contract_payment_link` on 16.0 to
  19.0 (sources file, section 5). `docs/module-names.md` gets one line per module in
  each implementation PR (spec sessions may not write it).
- Author "open-erp-suite contributors", development status Alpha, version `19.0.1.0.0`,
  `readme/` with DESCRIPTION.md, USAGE.md, CONTRIBUTORS.md (and CONFIGURE.md for M1,
  M2), tests in `tests/`, `CLEANROOM.md` naming this spec.
- No new Python library. Keccak-256 (needed for Monero and Ethereum address checks, R81)
  is written in pure Python inside M3 from the published Keccak specification (sources
  file, section 4), because Python's `hashlib.sha3_256` uses different padding.
- Every user-visible string is ours, translatable, and has a Spanish (`es`) translation.
  The strings this spec quotes are the Spanish texts to ship; the English source strings
  are the implementer's own.
- Tests never open a network connection: BTCPay is replaced by the fake BTCPay (section
  15.1).

## 2. What exists, and what this spec assumes

### 2.1 Places in Community 19.0 and this repository (survey)

The survey read Community 19.0 and this repository at `eb9efda` (sources file, sections
1 and 2). "Works today" means: a redirect provider without saved payment methods,
without manual capture and without express checkout, whose result arrives later by
webhook, can be chosen there and completes a payment.

| Place (our code)                               | Where in Community / this repo                                                                      | Works today?                                                                                      | What is missing for crypto                                                                                                                                                                                  | Where this spec fixes it | Tests       |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------ | ----------- |
| Shop checkout (`shop`)                         | `website_sale` `/shop/payment`, `/shop/payment/transaction/<id>`; order confirmed by `sale` on done | Yes                                                                                               | The status page waits forever on `pending` (not a final state); post-processing waits for the 10-minute cron; no coin per place.                                                                            | M1 R40–R42, M4           | 15.4, 15.10 |
| Online quotation, down payment (`quotation`)   | `sale` portal `/my/orders/<id>`, `prepayment_percent`, `_check_amount_and_confirm_order`            | Yes                                                                                               | `sale.order._has_to_be_paid` ignores pending transactions, so a customer can pay a second time while the first crypto payment confirms.                                                                     | M4 R101–R103             | 15.10       |
| Invoice in the portal (`invoice`)              | `account_payment` `/my/invoices/<id>`, `/invoice/transaction/<id>`                                  | Yes                                                                                               | A pending transaction blocks the pay button with no end if it never resolves; a payment on an already paid or cancelled invoice is not flagged.                                                             | M1 R55, R58              | 15.5        |
| Payment link (`link`, or the document's place) | `payment.link.wizard` (`payment`, `account_payment`, `sale`); generic `/payment/pay`                | Yes                                                                                               | Nothing beyond the shared gaps. A sale order link's amount is not signed (Community); the portal refuses less than the prepayment.                                                                          | M1                       | 15.3        |
| Donation (`donation`)                          | `website_payment` `/donation/pay`, `/donation/transaction/<minimum_amount>`                         | Yes                                                                                               | The donor gets no email while the payment confirms (the thank-you email is sent on done only, which is right).                                                                                              | M1 R43                   | 15.3        |
| POS online payment (`pos`)                     | `pos_online_payment` `/pos/pay/<order_id>`, bus notification to the till                            | Partly: works if the payment is confirmed while the cashier waits and the session is open         | A pending transaction shows an error on the customer's phone; no time limit; a late payment for a deleted order or a closed session is not handled; slow coins are unusable at a counter.                   | M6 R110–R118             | 15.11       |
| Self-order online payment (`self_order`)       | `pos_online_payment_self_order`                                                                     | Partly (same as POS)                                                                              | Pending is reported to the kiosk as `fail`.                                                                                                                                                                 | M6 R113                  | 15.11       |
| Booking sold in the shop (`shop`)              | this repo: `website_sale_resource_booking`; OCA `sale_resource_booking`                             | Partly: works if done arrives before the booking hold expires (default 1 hour, cron every minute) | The hold is not extended while the payment confirms; a payment that arrives after the hold was released confirms an order whose booking is cancelled.                                                       | M5 R105–R109             | 15.12       |
| Event tickets, courses, gift cards (`shop`)    | `website_event_sale`, `website_sale_slides`, `sale_loyalty`                                         | Yes (event seats are not held while a payment is pending)                                         | Seats are checked only when the transaction is created. Holding seats is out of scope (section 17); a payment on a sold-out event ends as a review of kind "document closed" when confirmation fails (R58). | M1 R58                   | —           |
| Rentals                                        | this repo: `sale_rental`, `rental_base`, `rental_pricelist` (no payment code)                       | Yes, as quotations                                                                                | Nothing.                                                                                                                                                                                                    | —                        | —           |
| Contract charges (`contract`)                  | this repo: `contract_payment_token` (saved payment methods only, `operation='offline'`)             | **No**: saved-method charging does not exist for crypto                                           | A mode that sends a payment link with each period's invoice instead of charging a saved method.                                                                                                             | M7 R120–R131             | 15.13       |
| Contract products in the shop (`shop`)         | this repo: `website_sale_contract` (`_is_tokenization_required` true for auto-charged templates)    | No for auto-charged contract products; yes otherwise                                              | Checkout without a saved method when the template is paid by link.                                                                                                                                          | M8 R132–R135             | 15.13       |

Shared gaps of the `payment` framework that M1 closes for BTCPay transactions only:

- `pending` is not a final state of the status page script
  (`payment/static/src/interactions/post_processing.js`, `getFinalStates`), so the
  customer is kept on a "please wait" page while BTCPay waits for confirmations, which
  may take an hour (R40).
- After a webhook moves a transaction to done, post-processing (order confirmation,
  account payment, reconciliation) waits for `payment.cron_post_process_payment_tx`,
  every 10 minutes (R42).
- `_validate_amount` has no tolerance and compares the provider's amount with the
  transaction's. The base returns the BTCPay invoice's requested amount, which always
  equals the transaction's; what was really paid is checked by R50 instead.
- `_set_pending` is allowed from `draft` only and `_set_done` is not allowed from
  `cancel` (Community `payment_transaction.py`). This is why late and partial payments
  are booked through credited transactions (R52) instead of reviving a cancelled
  transaction.

### 2.2 Assumptions about the 19.0 port of `payment_btcpayserver`

This spec was written against branch `20.0` of github.com/btcpayserver/odoo, version
20.0.2.0 (Greenfield API), commit `6be63ea` (sources file, section 3). Branch `19.0` of
that repository still uses the legacy BitPay API and is not the base. The port issue
brings the Greenfield code to 19.0. Our modules rely on these behaviours of the port; if
the port differs, the implementer of M1 adapts the hook named here and says so in the
PR:

- **A1.** Provider `code = 'btcpayserver'`; fields `btcpay_location`, `btcpay_api_key`,
  `btcpay_store_id`, `btcpay_webhook_secret`, `btcpay_webhook_id`,
  `btcpay_refund_variant`; methods `_btcpay_client()`, `_btcpay_credentials_complete()`,
  `action_btcpay_test_connection()`.
- **A2.** `GreenfieldClient` with `_request(method, path, payload)`, `create_invoice`,
  `get_invoice`, `get_store`, `get_store_payment_methods`, `refund_invoice`,
  `get_current_api_key`, and `is_valid_webhook_signature`. All HTTP goes through
  `requests.request` inside `_request` (the fake BTCPay patches it).
- **A3.** The checkout route `/btcpay/checkout` builds the BTCPay invoice from the
  transaction on the server, reuses a payable invoice of a draft transaction and
  replaces an expired or invalid one, and stores `btcpay_invoiceId` and
  `provider_reference`. **M1 needs one hook in it**: the body of the create-invoice
  request is built by a method of `payment.transaction` (our name:
  `_btcpay_invoice_request_values()`, returning the dict
  `{amount, currency, metadata, checkout}`). If the port inlines the body, M1 overrides
  the controller method instead.
- **A4.** The webhook route `/payment/btcpay/webhook` checks `BTCPay-Sig`, selects the
  provider by `storeId`, finds the transaction by the stored invoice id, fetches the
  invoice through the API, checks the binding (invoice id, `metadata.orderId`), and
  hands `{reference, status, additionalStatus, invoiceID, amount, currency}` to the
  transaction (on 19.0 through `_process('btcpayserver', data)`, which calls
  `_apply_updates`).
- **A5.** `_apply_updates` maps `status`/`additionalStatus` to transaction states. **M1
  replaces this mapping for all BTCPay transactions** (section 5.3); the base's mapping
  is not used.
- **A6.** `_send_refund_request` creates a BTCPay pull payment (refund) and stores its
  id in `provider_reference` and its claim link in `btcpay_refund_link`; payout webhooks
  (`PayoutCreated`, `PayoutApproved`, `PayoutUpdated`) update the refund transaction. M3
  extends this method (section 9).
- **A7.** The base ships one payment method
  `payment_btcpayserver.payment_method_btcpayserver` (code `btcpayserver`) linked to the
  provider. M1 adds coins and unlinks this one (R7).

### 2.3 Assumptions about the parallel issues

- **"Charge" action on opportunities, quotations and contacts** (separate spec): it
  sends the customer a payment link or a quotation. Such payments land in place `link`,
  `quotation` or `invoice` according to their document (R16) and need nothing else from
  this spec.
- **Binance Pay** (separate spec): a separate provider. Nothing here applies to it. Our
  place detection (R16, R17) is in M1's namespace; extracting it into a generic module
  for both providers is question Q9.
- **Holding or converting received crypto, with its accounting** (separate spec): it
  books what the wallet holds. This spec books in Odoo only what Community already books
  for a done transaction (an `account.payment` in the document currency on the
  provider's journal) and stores, per transaction, the facts that spec needs: coin,
  crypto amounts, rate, network fee, BTCPay invoice id (R45). Money that BTCPay received
  but that was not accepted (underpaid and refused, late and refused, overpaid excess)
  is **not** booked by these modules; reviews and refund tasks expose it (R59) for that
  spec to book.
- **Port of `payment_btcpayserver`** (separate issue): section 2.2. The port also has to
  add GPL-3 to `standards/licences.md`, which today has no row for it (question Q1).

---

## 3. Coins (M1)

### 3.1 What BTCPay says about each coin

Verified in BTCPay Server's source and its plugins' source on 2026-12-31 (sources file,
section 4). BTCPay's latest release is 2.5.1 (2026-12-17).

| Coin (name shown, es)  | Our code              | BTCPay method id(s)   | Where it comes from                                                                                         | When BTCPay counts a payment as settled                                                                                                                                                       | Can BTCPay send a refund? |
| ---------------------- | --------------------- | --------------------- | ----------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------- |
| Bitcoin                | `btcpay_btc`          | `BTC-CHAIN`           | BTCPay core                                                                                                 | Speed policy: `MediumSpeed` 1 confirmation, `LowMediumSpeed` 2, `LowSpeed` 6. Zero-confirmation (`HighSpeed`) was removed in 2.5.0 and is mapped to `MediumSpeed`. Before that: `Processing`. | Yes: payout `BTC-CHAIN`   |
| Bitcoin Lightning      | `btcpay_btc_ln`       | `BTC-LN`, `BTC-LNURL` | BTCPay core                                                                                                 | At once: a Lightning payment is recorded as settled; no confirmations.                                                                                                                        | Yes: payout `BTC-LN`      |
| USDT (Tron)            | `btcpay_usdt_tron`    | `USDT-TRON`           | Plugin "Tether USDt" (`btcpayserver-tether/BTCPayServer.Plugins.USDt`, MIT, 0.7.11)                         | Plugin rule: `MediumSpeed` 6 blocks, `LowMediumSpeed` 12, `LowSpeed` 20 (`HighSpeed` 2, no longer reachable).                                                                                 | No payout handler         |
| USDT (Ethereum)        | `btcpay_usdt_eth`     | `USDT-ETHEREUM`       | Same plugin                                                                                                 | Same as USDT (Tron).                                                                                                                                                                          | No                        |
| USDT (Polygon)         | `btcpay_usdt_polygon` | `USDT-POLYGON`        | Same plugin                                                                                                 | Same as USDT (Tron).                                                                                                                                                                          | No                        |
| USDT (BNB Smart Chain) | `btcpay_usdt_bsc`     | `USDT-BSC`            | Same plugin: present in its source, absent from its README. Shipped **archived** (our design, question Q4). | Same as USDT (Tron).                                                                                                                                                                          | No                        |
| USDT (Liquid)          | `btcpay_usdt_liquid`  | `USDT-CHAIN`          | BTCPay core "Altcoins" plugin, Liquid assets (`ReadonlyWallet = true`)                                      | Same handler as Bitcoin on-chain, so 1/2/6 (inferred from the source, not stated).                                                                                                            | No (read-only wallet)     |
| Monero                 | `btcpay_xmr`          | `XMR-CHAIN`           | Plugin `btcpay-monero/btcpayserver-monero-plugin` (MIT, 1.5.0, needs BTCPay ≥ 2.3.7)                        | Per-store threshold set in BTCPay: speed policy, 0, at least 1, at least 10, or a custom number. With the speed policy: 0/1/2/6. Before that: `Processing`.                                   | No (view-only wallet)     |

Facts the requirements rely on:

- The `checkout.paymentMethods` list of a create-invoice request is free text and
  accepts plugin ids; by default BTCPay offers every method enabled on the store.
- `GET /api/v1/stores/{storeId}/payment-methods?onlyEnabled=true` (permission
  `btcpay.store.canviewstoresettings`, which the base already requests) lists the
  methods enabled on the store, plugins included.
- BTCPay registers a payout handler, which refunds need, only for networks whose wallet
  can send (`!ReadonlyWallet && WalletSupported`): `BTC-CHAIN` and `BTC-LN`. The USDT
  plugin, Liquid USDT and the Monero plugin have none.
- The USDT plugin watches a pool of receiving addresses that the merchant enters; each
  open invoice reserves one, and when none is free the plugin refuses to create the
  invoice ("All your TRON addresses are currently waiting payment"). It reads the chains
  through public or paid JSON-RPC endpoints, not a node of the business.
- The Monero plugin shares **one wallet across all stores of a BTCPay server** ("use
  this plugin only if you are not sharing your instance"). The wallet is view-only:
  primary address, private view key, restore height.

### 3.2 Requirements

- **R1.** **Coins are payment methods.** M1 ships one `payment.method` per row of
  section 3.1 (codes as listed, Spanish names as listed, our own logo images,
  `is_primary` true, `support_tokenization` false, `support_express_checkout` false,
  `support_manual_capture` none, `support_refund` `partial`), and stores on each coin
  its BTCPay method ids, its refund route (`btcpay` for Bitcoin and Bitcoin Lightning,
  `manual` for the others) and its address rule (R81). `btcpay_usdt_bsc` is shipped with
  `active = False`.
- **R2.** **The business chooses coins per provider** with the provider's own "Payment
  methods" list (Community field `payment_method_ids`). Only coins (and the base's
  method, R7) can be linked to a BTCPay provider; linking another payment method to a
  BTCPay provider raises «Este proveedor solo acepta monedas de BTCPay.»
- **R3.** **Coin availability rows.** Linking a coin to a BTCPay provider creates its
  coin availability row with the default places of R12 and no minimum or maximum;
  unlinking it archives the row. A row can be edited (places, minimum, maximum,
  sequence) only by Settings administrators (`base.group_system`).
- **R4.** **A coin is offered only if the store has it.** M1 keeps, per provider, the
  list of BTCPay method ids enabled on the store (the _store snapshot_: ids and the time
  read). The snapshot is read by the connection test (base, extended by M2), by an
  hourly cron, and on save of the provider. A coin is offered only if at least one of
  its BTCPay method ids is in the snapshot. When the snapshot is older than 2 hours or
  was never read, coins are offered as configured (our design: a stale snapshot must not
  take payments offline) and the provider form shows «La lista de monedas activas en
  BTCPay no se ha actualizado desde {fecha}.»
- **R5.** **A coin is offered only if BTCPay can price the document currency.** For each
  currency used on a payment page, M1 asks BTCPay for the rate `<CRYPTO>_<CURRENCY>` of
  each offered coin (`GET /api/v1/stores/{storeId}/rates?currencyPair=…`, where `CRYPTO`
  is `BTC` for both Bitcoin coins, `USDT` for every USDT coin and `XMR` for Monero) and
  caches the answer for 10 minutes per provider and pair. A coin whose pair has no rate,
  or whose answer lists errors, is not offered for that currency, and the provider form
  shows «BTCPay no tiene tipo de cambio para {par}. Revise las reglas de cambio de la
  tienda en BTCPay.» When BTCPay cannot be reached, the last cached answer up to 24
  hours old is used; with no answer at all, the coin is offered (our design, as R4).
- **R6.** **Minimum and maximum.** A coin with a minimum or maximum on its availability
  row is offered only when the amount to pay, converted to the company currency at the
  Odoo rate of the day, is within the bounds (bounds included). No bound means no limit.
- **R7.** **The base's generic method.** On install, M1 unlinks
  `payment_btcpayserver.payment_method_btcpayserver` from every BTCPay provider and
  links the coins `btcpay_btc` and `btcpay_btc_ln`; on uninstall it links the generic
  method back. If a business links the generic method again, it is offered like a coin
  whose BTCPay method ids are the union of all coins offered at that place (R8), and the
  payment form lists the names of those coins under it (R10).
- **R8.** **The BTCPay invoice offers only the chosen coin.** When M1 builds the
  create-invoice request (A3), `checkout.paymentMethods` is the list of BTCPay method
  ids of the transaction's coin (`payment_method_id`) that are in the store snapshot
  (all of the coin's ids when the snapshot is stale), and
  `checkout.defaultPaymentMethod` is the first of them. For the generic method it is the
  union of R7.
- **R9.** **Re-check when the BTCPay invoice is created.** At `/btcpay/checkout`, before
  any call to BTCPay, M1 recomputes the place of the transaction (R16) and refuses to
  create the BTCPay invoice when the coin is not offered there any more (R11, R4–R6,
  R71). The customer sees «Esta moneda ya no está disponible para este pago. Vuelva
  atrás y elija otra forma de pago.» and the transaction is set to `error` with the same
  message.
- **R10.** **The customer sees the coins before leaving the page.** On every payment
  form where a BTCPay provider is offered, each offered coin appears as its own option,
  with its logo and its Spanish name, and, under the option, one line in our words that
  says how long confirmation usually takes and how long the rate is held. Texts per coin
  (our design; `{n}` is the provider's payment window in minutes):
  - Bitcoin: «Se confirma en la red de Bitcoin (normalmente entre 10 y 60 minutos). El
    tipo de cambio se mantiene {n} minutos.»
  - Bitcoin Lightning: «Pago instantáneo con una billetera Lightning. El tipo de cambio
    se mantiene {n} minutos.»
  - USDT (any network): «USDT en la red {red}. Envíe solo desde esa red. Se confirma en
    pocos minutos. El tipo de cambio se mantiene {n} minutos.» with `{red}` = Tron,
    Ethereum, Polygon, BNB Smart Chain or Liquid.
  - Monero: «Se confirma en la red de Monero (normalmente entre 2 y 20 minutos). El tipo
    de cambio se mantiene {n} minutos.»
  - Generic method (R7): «Monedas aceptadas: {lista}.»

## 4. Places (M1, with M4 and M6)

- **R11.** **A coin is offered at a place only if its availability row lists the
  place.** The places of a coin are edited on its availability row (R3). A coin with no
  place is offered nowhere. Where no BTCPay coin is offered, the BTCPay provider is not
  shown at all (Community hides a provider with no compatible payment method).
- **R12.** **Default places** (our design) of a new availability row. "Counter" means
  the places `pos` and `self_order`, where a customer stands and waits:

  | Coin                   | Default places              | Why not at the counter                                   |
  | ---------------------- | --------------------------- | -------------------------------------------------------- |
  | Bitcoin                | all but `pos`, `self_order` | At least one confirmation, about 10 minutes, often more. |
  | Bitcoin Lightning      | all                         | —                                                        |
  | USDT (Tron)            | all                         | —                                                        |
  | USDT (Ethereum)        | all but `pos`, `self_order` | Ethereum network fees are high for small amounts.        |
  | USDT (Polygon)         | all                         | —                                                        |
  | USDT (BNB Smart Chain) | all                         | —                                                        |
  | USDT (Liquid)          | all                         | —                                                        |
  | Monero                 | all but `pos`, `self_order` | Ten confirmations take about 20 minutes.                 |

- **R13.** **Places shipped by M1** (`payment.btcpay.place`, code and Spanish name; all
  eight are shipped by M1 even when the module behind a place is not installed): `shop`
  «Tienda en línea»; `quotation` «Cotizaciones y pedidos en el portal»; `invoice`
  «Facturas en el portal»; `link` «Enlaces de pago»; `donation` «Donaciones»; `pos`
  «Punto de venta: pago en línea»; `self_order` «Autopedido: pago en línea»; `contract`
  «Facturas de contratos».
- **R14.** **Place of a payment page.** Coins are filtered for a payment page by the
  place of the documents being paid, computed by the rule of R16 from the documents the
  page is for (the order of `/shop/payment` and `/my/orders/<id>`, the invoice of
  `/my/invoices/<id>`, the POS order of `/pos/pay/<id>`, none for `/payment/pay`, with
  the donation flag for `/donation/pay`). The place is computed on the server from the
  documents, never from a value sent by the browser. M1 extends the controllers of
  `payment` (`/payment/pay`) and `account_payment` (invoice portal and overdue
  invoices); M4 those of `sale` and, when installed, `website_sale`; M6 that of
  `pos_online_payment`.
- **R15.** **Fallback.** Where a page gives no document (a page added by another module
  that M1 does not know), the place is `link`.
- **R16.** **Place of a transaction**, first match wins:
  1. a POS order is linked (`pos_order_id`, from `pos_online_payment`): `self_order` if
     the order came from self-order (field `source` in `mobile` or `kiosk`, from
     `pos_self_order`), else `pos` (M6; without M6 installed, `pos`);
  2. sale orders are linked: `shop` if the first order has a website (`website_id` set,
     from `website_sale`; M9), else `quotation` (M4; M1 alone also answers `quotation`);
  3. customer invoices are linked: `contract` if a line of one of them comes from a
     contract line (`contract_line_id` set, field from OCA `contract`), else `invoice`;
  4. no document: `donation` if the transaction is a donation (`is_donation` from
     `website_payment`), else `link`.

  The place is stored on the transaction when it is created and shown on its form.

- **R17.** **Refusal at creation.** Creating a BTCPay transaction whose coin is not
  offered at its place (R11, R4–R6, R71) raises «Esta moneda no está disponible para
  este pago.» and no transaction is created. This guards against a page that was open
  before an administrator changed the coins.
- **R18.** **Coins screen.** The BTCPay provider form has a tab «Monedas» listing the
  availability rows (coin, places as tags, minimum, maximum, «Activa en BTCPay» from the
  store snapshot, «Tipo de cambio» from R5 for the company currency, refund route of
  R79) and, under it, the time of the store snapshot.
- **R19.** **Per place only.** There is no per-document or per-customer coin choice (our
  design; out of scope, section 17).
- **R20.** **Other providers are not affected.** Every filter of this section applies to
  BTCPay providers and coins only.

## 5. Amounts and time (M1)

### 5.1 Provider settings

On the BTCPay provider, tab «Configuración», in a group «Pagos en cripto» (our design;
defaults from BTCPay's own defaults where it has one):

- **R21.** **Payment window** «Tiempo para pagar (minutos)», integer, default 15,
  between 5 and 120. It is sent as `checkout.expirationMinutes`. During the window the
  crypto amount and the rate stay fixed.
- **R22.** **Monitoring window** «Vigilar pagos tardíos durante (horas)», integer,
  default 24, between 1 and 168. It is sent as `checkout.monitoringMinutes` (hours ×
  60).
- **R23.** **Confirmations** «Confirmaciones requeridas», selection sent as
  `checkout.speedPolicy`: `MediumSpeed` «Normal» (default), `LowMediumSpeed` «Más
  seguro», `LowSpeed` «Máxima seguridad». Under the field, the form shows what each coin
  will wait for with the chosen value, from section 3.1: for «Normal», «Bitcoin: 1
  confirmación · USDT: 6 bloques · USDT (Liquid): 1 confirmación · Monero: según el
  ajuste de la tienda en BTCPay · Lightning: al instante». Zero confirmations is not
  offered (BTCPay ≥ 2.5 does not support it for Bitcoin).
- **R24.** **Late payments** «Pagos completos que llegan tarde», selection: `review`
  «Revisarlos antes de aceptarlos» (default) or `credit` «Aceptarlos automáticamente (el
  negocio asume la variación del tipo de cambio)». See R35.
- **R25.** **Buyer data** «Enviar nombre y correo del cliente a BTCPay», boolean,
  default false. When false, the BTCPay invoice carries no personal data (R29).

### 5.2 The BTCPay invoice

- **R26.** **Quoted in the document currency.** The BTCPay invoice's `amount` is the
  transaction amount and its `currency` is the transaction currency (base), which is the
  document's currency. M1 never converts the amount to another currency; BTCPay converts
  it to crypto with its rate (R5).
- **R27.** **Options sent** (through hook A3): `checkout.paymentMethods` and
  `checkout.defaultPaymentMethod` (R8), `checkout.expirationMinutes` (R21),
  `checkout.monitoringMinutes` (R22), `checkout.speedPolicy` (R23),
  `checkout.paymentTolerance` = `0`, and the base's `redirectURL` and
  `redirectAutomatically`.
- **R28.** **No tolerance.** `paymentTolerance` is always `0`, whatever the store's own
  setting, so BTCPay itself never settles an invoice that is short of the amount. R50
  checks again on our side.
- **R29.** **Metadata.** `metadata.orderId` = transaction reference (base);
  `metadata.itemDesc` = the names of the documents, comma-separated, or «Pago» when
  there is none (for example «S00042» or «INV/2026/00007»); `metadata.posData` is not
  sent. `buyerName` and `buyerEmail` are sent only when R25 is on.
- **R30.** **Reuse of a payable invoice** is the base's behaviour (A3): a draft
  transaction reuses its BTCPay invoice while it is payable and replaces it once it is
  expired or invalid. M1 adds one check: a reused invoice must offer the same BTCPay
  method ids as R8 would now; otherwise M1 creates a new one (the old one expires
  unpaid).

### 5.3 From BTCPay status to transaction state

BTCPay facts used here (sources file, section 4): `status` is `New`, `Processing`,
`Settled`, `Expired` or `Invalid`; `additionalStatus` is `None`, `PaidPartial`,
`PaidOver`, `PaidLate`, `Marked` (the API description also lists `Invalid`). An invoice
goes `New → Processing` when what was paid covers the amount and the payments are not
yet confirmed; `Processing → Settled` when confirmed payments cover it; `New → Expired`
when the payment window ends, with `PaidPartial` if something was paid; an `Expired`
invoice that is then paid in full keeps `Expired` with `PaidLate`;
`Processing → Invalid` when the monitoring window ends before confirmation; `Marked`
means a person changed the status in BTCPay by hand. `paidAmount` is what was paid, in
the invoice currency.

- **R31.** **Mapping.** M1 replaces the base's mapping (A5). On each authenticated
  notification, with the invoice as fetched from BTCPay (base), the transaction moves as
  follows. "Review" refers to section 6; "—" means no change.

  | BTCPay status | additionalStatus     | Transaction                                            | Review created                          | Document                                 |
  | ------------- | -------------------- | ------------------------------------------------------ | --------------------------------------- | ---------------------------------------- |
  | `New`         | `None`               | —                                                      | —                                       | —                                        |
  | `New`         | `PaidPartial`        | — (stays draft; the customer is still paying)          | —                                       | —                                        |
  | `Processing`  | `None` or `PaidOver` | `pending` (R32)                                        | —                                       | Community: quotation becomes "sent"      |
  | `Settled`     | `None`               | `done` if R50 holds, else stays and review             | `underpaid` if R50 fails                | Community: order confirmed, invoice paid |
  | `Settled`     | `PaidOver`           | `done` if R50 holds                                    | `overpaid` (R36)                        | as above                                 |
  | `Settled`     | `Marked`             | `pending` (from draft) or unchanged                    | `marked` (R37)                          | —                                        |
  | `Expired`     | `None`               | `cancel`                                               | —                                       | —                                        |
  | `Expired`     | `PaidPartial`        | `cancel`                                               | `underpaid` (R34)                       | —                                        |
  | `Expired`     | `PaidLate`           | `cancel` (if not already)                              | `late` (R35)                            | — unless R24 is `credit`                 |
  | `Invalid`     | any                  | `error` if draft or pending                            | `unconfirmed` if `paidAmount` > 0 (R38) | —                                        |
  | any other     | any                  | `error` with «Estado de BTCPay desconocido: {estado}.» | —                                       | —                                        |

- **R32.** **Pending.** `Processing` sets the transaction `pending` with the state
  message «Pago recibido en {moneda}. Esperando confirmaciones de la red.»
- **R33.** **Done.** `Settled` with `None` or `PaidOver` sets the transaction `done`
  (Community then confirms the order or pays the invoice), but only when R50 holds.
- **R34.** **Underpaid.** `Expired` with `PaidPartial` cancels the transaction with the
  state message «Pago incompleto: se recibió {recibido} de {total}.» and creates an
  `underpaid` review. The document is never confirmed or marked paid by an incomplete
  payment: an order needs the amounts of done transactions to reach its prepayment
  (Community `_check_amount_and_confirm_order`), and a cancelled transaction counts for
  nothing.
- **R35.** **Late.** `Expired` with `PaidLate` creates a `late` review. When R24 is
  `credit`, the review is credited at once by the system (R52) and closed; the chatter
  of the review says «Acreditado automáticamente según la configuración del proveedor.»
- **R36.** **Overpaid.** `Settled` with `PaidOver` (and R50) sets the transaction done
  for its amount and creates an `overpaid` review for the excess, `paidAmount − amount`.
- **R37.** **Marked by hand in BTCPay.** `Settled` with `Marked` does **not** confirm
  anything (our design: a person marking an invoice settled in BTCPay is not proof that
  money arrived). It creates a `marked` review; accepting it sets the transaction done
  (R53).
- **R38.** **Not confirmed.** `Invalid` (for example payments that never confirmed
  within the monitoring window) sets the transaction `error` with «El pago no se
  confirmó en la red.» and, when BTCPay recorded a paid amount, creates an `unconfirmed`
  review.
- **R39.** **After done.** A notification that would move a done transaction (for
  example an invoice marked invalid in BTCPay after it settled) leaves the transaction
  done and creates a `reversed` review: «BTCPay cambió esta factura a {estado} después
  de confirmarse el pago.»

### 5.4 What the customer and staff see

- **R40.** **Pending is a final state on the status page for BTCPay.** For transactions
  of BTCPay providers, the status page script treats `pending` as final (as Community's
  `payment_custom` does for its own code), so the customer leaves the "please wait" page
  and reaches the landing page of the flow (shop confirmation, quotation, invoice,
  payment confirmation). M6 overrides this for the POS pages (R111).
- **R41.** **Messages to the customer** (our words), shown on the landing page and the
  status page for BTCPay transactions instead of the provider's static messages:
  - pending: «Recibimos su pago en {moneda}. La red lo está confirmando; esto puede
    tardar {espera}. Le enviaremos un correo cuando se confirme.» with `{espera}` taken
    from R10 («unos minutos» for Lightning and USDT, «hasta una hora» for Bitcoin,
    «hasta 20 minutos» for Monero);
  - done: «Pago confirmado. ¡Gracias!»;
  - done with an `overpaid` review: «Pago confirmado. Recibimos {exceso} más de lo
    debido; le contactaremos para devolvérselo.»;
  - cancelled without payment: «El tiempo para pagar terminó y no recibimos ningún pago.
    Puede intentarlo de nuevo.»;
  - cancelled with an `underpaid` review: «Recibimos un pago incompleto ({recibido} de
    {total}). No se confirmó su pedido. Le contactaremos para completar el pago o
    devolverle el dinero.»;
  - cancelled with a `late` review: «Su pago llegó después del tiempo para pagar. Lo
    estamos revisando y le contactaremos.»;
  - error: «El pago no se pudo confirmar. Si envió dinero, le contactaremos.»
- **R42.** **No 10-minute wait.** When a notification changes the state of a BTCPay
  transaction, M1 triggers Community's post-processing cron at once
  (`payment.cron_post_process_payment_tx`, `_trigger()`), so the order is confirmed or
  the invoice paid within seconds instead of at the next scheduled run.
- **R43.** **Email when confirmation comes later.** When a BTCPay transaction goes from
  `pending` to `done`, the customer (transaction partner, if it has an email) gets the
  email «Pago confirmado» (our template, Spanish): document names, amount in the
  document currency, coin, and a link to the document in the portal when there is one.
  No email is sent for `draft → done` (the customer is still on the page) (our design).
  A donation keeps Community's thank-you email in addition.
- **R44.** **Staff view of a transaction.** The form of a BTCPay transaction shows a
  group «BTCPay» with the facts of R45, a link «Ver en BTCPay» to
  `{btcpay_location}/invoices/{invoiceId}` and the related reviews and refund tasks.
- **R45.** **Facts kept per transaction**, refreshed on every notification from the
  fetched invoice and from `GET /api/v1/invoices/{invoiceId}/payment-methods`: place
  (R16); BTCPay status and additional status; `paidAmount` (received value);
  `expirationTime`; `monitoringExpiration`; and for the method that received money (the
  one with `paymentMethodPaid` > 0): BTCPay method id, crypto code (`currency`), rate,
  crypto amount due (`amount`), crypto amount paid (`paymentMethodPaid`), network fee
  added to the customer (`paymentMethodFee`), and the list of payments (id, date, value,
  status). These are read-only.
- **R46.** **Status texts for staff.** The BTCPay status and additional status are shown
  translated: `New` «Nueva», `Processing` «Pagada, confirmando», `Settled` «Liquidada»,
  `Expired` «Vencida», `Invalid` «Inválida»; `PaidPartial` «Pago incompleto», `PaidOver`
  «Pago en exceso», `PaidLate` «Pago tardío», `Marked` «Marcada a mano».
- **R47.** **More than one coin paid.** If more than one method of a BTCPay invoice
  received money (possible with the generic method of R7), R45 keeps the one with the
  largest `paymentMethodPaid × rate`, and the transaction form lists the others; refunds
  of such a payment are manual (R79).
- **R48.** **Never a partial confirmation.** No path of this spec sets a document
  confirmed or paid for less than the transaction amount: R33 needs R50, R34 cancels,
  and R52 books only what was received, which confirms an order only if Community's own
  rule finds the prepayment reached.
- **R49.** **The network fee.** BTCPay may add a network fee to what the customer has to
  send (`paymentMethodFee`, store setting `networkFeeMode`). It is not part of the
  document amount, is not booked by M1, and is shown to staff (R45). Whether the
  business lets BTCPay charge it is a policy choice (R74).
- **R50.** **Checks before done.** A BTCPay transaction becomes done only if all hold
  for the fetched invoice: `currency` equals the transaction currency; `amount` equals
  the transaction amount (base); `paidAmount` is at least `amount` (compared with the
  currency's rounding); every method with `paymentMethodPaid` > 0 is one of the BTCPay
  method ids sent in R8. If one fails, the transaction stays as it is and an `underpaid`
  review (amount checks) or `marked` review (method check) is created with the reason in
  its chatter.

## 6. Reviews (M1)

- **R51.** **What a review holds.** Number (sequence `CRV/%(year)s/`), company,
  provider, transaction, customer, documents (from the transaction), kind, state, BTCPay
  invoice id and link, coin, amount expected (transaction amount), received value,
  difference, crypto amounts and rate (R45), who decided, when, and a note. Kinds:
  `underpaid` «Pago incompleto», `late` «Pago tardío», `overpaid` «Pago en exceso»,
  `marked` «Marcada a mano en BTCPay», `unconfirmed` «Pago no confirmado», `reversed`
  «Cambiada después de confirmarse», `document_closed` «Documento cerrado o ya pagado»,
  `orphan` «Pago sin pedido abierto» (M6). States: `open` «Por revisar», `credited`
  «Acreditado», `refunding` «En devolución» (M3), `closed` «Cerrado».
- **R52.** **«Acreditar lo recibido».** On an open `underpaid` or `late` review, this
  button creates a credited transaction: same provider, coin, partner, currency and
  documents as the reviewed transaction; amount = the smaller of the received value and
  the reviewed transaction's amount; reference `{referencia}-C{n}`; operation
  `online_redirect`; a link to the review; no BTCPay invoice id. It is set done and
  post-processed (R42) like any done transaction, so Community books an
  `account.payment` and reconciles it, and confirms an order only if the amounts of done
  transactions reach its prepayment. The review becomes `credited`. A credited
  `underpaid` review leaves the rest of the document to pay: for a sale order the portal
  asks for the remaining amount (Community), for an invoice the residual stays open.
- **R53.** **«Aceptar»** on an open `marked` review sets the reviewed transaction done
  (from `pending`) and the review `credited`. «Rechazar» cancels the transaction and
  closes the review.
- **R54.** **«Cerrar sin acción»** closes any open review; a note is required.
- **R55.** **A payment that stays pending.** A BTCPay transaction still `pending` one
  day after its monitoring window ended gets an `unconfirmed` review, and the
  transaction is set `error` so that the invoice's pay button (blocked by Community
  while a transaction is pending) comes back. A daily cron does this.
- **R56.** **One open review per transaction and kind.** A repeated notification updates
  the amounts of the open review of the same kind instead of creating another.
- **R57.** **Staff are told.** A new review creates a to-do activity «Revisar pago en
  cripto» for the provider's «Responsable de revisiones» (our field on the provider, a
  user; default: the user who enabled the provider) and sends the customer one email
  «Estamos revisando su pago» for kinds `underpaid`, `late`, `overpaid` and
  `unconfirmed` (text as in R41). Menu: Facturación › Clientes › «Revisiones de pagos en
  cripto», with a counter of open reviews.
- **R58.** **Document closed or already paid.** When a BTCPay transaction becomes done
  and its documents can no longer take it (every linked sale order is cancelled; or
  every linked invoice is cancelled or fully paid; or confirming the order fails, for
  example an event with no seat left), M1 creates a `document_closed` review. The
  payment is still booked by Community (the money arrived) and stays as a customer
  credit until staff refund or use it.
- **R59.** **Unaccepted money is visible.** The review list has a filter «Dinero
  recibido sin registrar» for: open or closed reviews of kinds `underpaid`, `late` that
  were not credited, `overpaid` (the excess), `unconfirmed` with a paid amount, and
  `orphan`. This is what the accounting spec of the parallel issue books (section 2.3).
- **R60.** **Access.** Reviews: read by `account.group_account_invoice`; buttons of
  R52–R54 for `account.group_account_manager` only; no one deletes a review (our design:
  they are part of the payment trail), except the superuser.

## 7. Security (M1)

What the base already does and M1 keeps (A4): the `BTCPay-Sig` header must equal
`sha256=` + hex HMAC-SHA256 of the raw body with the webhook secret, compared in
constant time, fail-closed when body, header or secret is missing; the provider is
selected by `storeId`; the transaction is found by the stored BTCPay invoice id, never
by payload data; the invoice is fetched through the API and its id and
`metadata.orderId` must match the transaction; the invoice's amount and currency must
equal the transaction's; the checkout route reads amount and currency from the
transaction, never from the browser; the API key travels only in a POST body during the
setup wizard.

BTCPay facts (sources file, section 4): the signature covers only the body; there is no
timestamp header; automatic redelivery retries after 10 s, 1 min and then six times
every 10 min, on HTTP 5xx, 408, 429 or network errors only; every redelivery has a new
`deliveryId`, `isRedelivery = true` and the first delivery's id in `originalDeliveryId`;
delivery bodies are pruned after 60 days.

- **R61.** **Size limit.** The webhook route refuses a body larger than 64 KiB with HTTP
  413 before parsing or verifying it (our design).
- **R62.** **Duplicate deliveries.** M1 keeps a delivery log (provider,
  `originalDeliveryId`, last `deliveryId`, event type, BTCPay invoice id, received at,
  result). A delivery whose `originalDeliveryId` is already logged as processed for the
  same provider is answered HTTP 200 and changes nothing. The log row is written in the
  same database transaction as the processing, so a delivery whose processing failed and
  rolled back is processed again when BTCPay redelivers it. Rows older than 90 days are
  deleted by a daily cron.
- **R63.** **Replays cannot move a payment.** Because the state always comes from the
  invoice fetched at processing time, an old body sent again can only re-apply the
  current state. M1 also guarantees that processing the same invoice state twice creates
  no second review (R56), no second credited transaction (R52 works only on open
  reviews) and no refund.
- **R64.** **Status from the API only.** M1 reads no status, amount, currency or
  metadata from the webhook body; only `storeId`, `invoiceId`, `type`, `deliveryId` and
  `originalDeliveryId` are used, to route and to log.
- **R65.** **Amounts and currency.** R50 (paid amount, currency, methods) is checked on
  top of the base's equality checks before any transaction becomes done.
- **R66.** **Secrets are hidden.** `btcpay_api_key` and `btcpay_webhook_secret` are
  readable only by `base.group_system` (field `groups`), shown in the form as a password
  field with a hint «Termina en …{últimos 4}», never copied (base `copy=False`), never
  placed in a URL, a chatter message, a state message or an error shown to anyone.
- **R67.** **No secrets in logs.** All loggers of M1 to M3 use Community's
  `get_payment_logger` with the sensitive keys `apiKey`, `secret`, `btcpay_api_key`,
  `btcpay_webhook_secret` and `Authorization`; request headers are never logged. Errors
  shown to customers never contain the BTCPay address or a BTCPay response body (base).
- **R68.** **Change log.** Each change of a BTCPay provider's address, API key, store
  id, webhook id or secret, linked coins, coin availability rows, settings R21–R25,
  state (disabled, test, enabled), review responsible, and each policy choice (section
  8), writes a row to the change log: provider, user, time, field label, old and new
  value. For the API key and the webhook secret the values are never stored, only
  «(cambiado)». Rows are read-only and cannot be deleted except by the superuser. The
  provider form shows them in a tab «Registro de cambios».
- **R69.** **Who can do what.**

  | Action                                                       | Group                               |
  | ------------------------------------------------------------ | ----------------------------------- |
  | See or change the provider, keys, coins, places, settings    | `base.group_system` (Community ACL) |
  | Run the connection test, read the guide, make policy choices | `base.group_system`                 |
  | Read reviews and refund tasks                                | `account.group_account_invoice`     |
  | Decide reviews, record or cancel refund tasks                | `account.group_account_manager`     |
  | Read the change log and the delivery log                     | `base.group_system`                 |

- **R70.** **Stale checkout.** `/btcpay/checkout` refuses a transaction created more
  than 24 hours earlier with «Este intento de pago venció. Vuelva a la página de pago.»
  (our design: an old browser tab must not create a new BTCPay invoice, at a new rate,
  for an old transaction).

## 8. Legal and tax: policy choices (M2)

The sources (sources file, section 6) give clear official rules for some points and
leave others open. Clear rules are built in (R75). Open points are policy choices:
neutral options, each with its sources, chosen by the business, with who chose and when
kept (R76). Neither option is preselected (R78). Nothing here is legal advice; the guide
says so.

- **R71.** **Identification of the payer** (`crypto_identification`), shown as
  «Identificación del cliente en pagos con cripto»:
  - `none` «No pedir datos adicionales». Source shown: Ley 155-17, arts. 32 and 33 (list
    of obligated persons; ordinary merchants are not listed, while some trades are, such
    as dealers in precious metals and vehicles and real-estate agents).
  - `threshold` «Pedir nombre completo y cédula o RNC cuando el pago supere un monto»,
    with an amount in the company currency. Sources shown: Ley 155-17, arts. 32, 33 and
    45; GAFILAT, guide on regulating virtual assets and their providers (2023), which
    restates FATF's USD/EUR 1,000 threshold for virtual-asset providers.

  With `threshold`, a payment whose amount in company currency is **above** the amount
  is offered BTCPay coins only if the paying partner has a name and a tax id (`vat`);
  otherwise the payment form shows, in place of the coins, «Para pagos con cripto de más
  de {monto} necesitamos su nombre completo y su cédula o RNC. Puede completarlos en Mi
  cuenta.» with a link to `/my/account` (portal users) or no link (public visitors).

- **R72.** **Notice to customers** (`crypto_notice`), «Aviso sobre criptomonedas»:
  - `show` «Mostrar el aviso debajo de las monedas»;
  - `hide` «No mostrar el aviso».

  Source shown for both: Banco Central de la República Dominicana, communiqué of 30
  September 2021 (repeating 27 June 2017): crypto is not legal tender, has no backing
  from the Banco Central, no one is obliged to accept it, and whoever accepts it does so
  at their own risk. The notice text is a translatable field on the provider, default
  (our words): «Las criptomonedas no son moneda de curso legal en la República
  Dominicana y no están respaldadas por el Banco Central. Su valor puede cambiar. Al
  pagar con ellas acepta ese riesgo.»

- **R73.** **What a refund returns** (`refund_basis`), «Base de los reembolsos de pagos
  aceptados»:
  - `document_amount` «El monto del documento en {moneda}, convertido a cripto al tipo
    de cambio del día del reembolso» (BTCPay variant `Fiat`);
  - `crypto_amount` «La misma cantidad de cripto que pagó el cliente» (BTCPay variant
    `RateThen`).

  Sources shown: Ley 358-05, art. 62 (sales at a distance, including the internet:
  returns through the same channel as the sale; the law does not say in what currency or
  means a refund is paid) and art. 87 (prices in national currency); BTCPay Server's
  refund documentation (the variants). The choice sets the base field
  `btcpay_refund_variant`, which becomes read-only on BTCPay providers, and drives the
  manual refund amount (R85). Money that was not accepted is always returned in the
  crypto received (R88), whatever this choice.

- **R74.** **Network fee charged to the customer** (`network_fee`), «Comisión de red
  cobrada al cliente»:
  - `never` «No cobrarla»: the BTCPay store must have `networkFeeMode = Never`; M2's
    connection test reports an error otherwise (check C11). Source shown: Ley 358-05,
    art. 87 (prices must not change with the means of payment);
  - `btcpay` «Dejar que BTCPay la cobre según su configuración». Source shown: BTCPay
    Server FAQ (the fee covers the merchant's later cost of spending many small
    payments; by default it is added only after a first partial payment).
- **R75.** **Built-in rules** (no choice; the texts are editable translations):
  - the price and the amount to pay stay in the document's currency (Ley 358-05, arts.
    46 and 87): R26;
  - these modules add no surcharge and no discount for paying in crypto (Ley 358-05,
    art. 87);
  - taxes and fiscal documents are not changed: an order or invoice paid in crypto keeps
    its taxes, its currency and its e-CF; how the crypto received is valued and taxed
    (DGII technical consultations 2021–2024: income is taxable when the crypto is
    converted; Ley 30-26, art. 19: crypto assets as capital assets) belongs to the
    accounting spec of the parallel issue.
- **R76.** **What is kept.** Each choice is a row (company, policy, option, amount for
  `threshold`, chosen by, chosen on, the source texts shown at that moment, note). A new
  choice adds a row; old rows stay. Settings › «Pagos con cripto» › «Decisiones legales
  y fiscales» lists them, current first. Each choice also writes the change log (R68) of
  every BTCPay provider of the company.
- **R77.** **Gate before going live.** A BTCPay provider cannot be set to `enabled`
  while any of R71–R74 has no choice for its company: «Antes de activar los pagos con
  cripto, elija una opción en: {lista}.» Test mode is allowed.
- **R78.** **No silent choice.** The choice form starts with no option selected and
  shows the options in a fixed order with their sources. Until a choice exists (test
  mode only), M1 behaves as follows and the payment form shows the banner «Modo de
  prueba: faltan decisiones de configuración»: identification is not asked, the notice
  is shown, refunds use the base's variant, and the network fee is not checked.

## 9. Refunds (M3)

- **R79.** **Refund route per coin.** `btcpay`: BTCPay creates a pull payment and the
  customer claims it with a link (Bitcoin and Bitcoin Lightning, which have payout
  handlers). `manual`: a person sends the refund from the business's own wallet (all
  USDT coins and Monero, whose BTCPay wallets cannot send; and any payment of R47). The
  route is shown on the coin availability row and on the refund wizard.
- **R80.** **Refund of an accepted payment** starts with Community's refund action on
  the payment (`payment.refund.wizard`), full or partial; the base's guard on the
  remaining refundable amount stays.
  - Route `btcpay`: the base creates the pull payment (variant of R73 for a full refund,
    `Custom` in the transaction currency for a partial one). M3 sets `payoutMethods` to
    the payout id of the coin the customer used (`BTC-CHAIN` or `BTC-LN`) instead of
    every payout method of the store, and emails the customer «Reclame su reembolso»
    with the claim link (`viewLink`), the amount, and the words «Abra el enlace e
    indique una dirección de Bitcoin o una factura Lightning». Payout states then follow
    the base; when BTCPay reports the payout `Cancelled`, M3 creates an activity «El
    reembolso {referencia} fue cancelado en BTCPay» for the review responsible.
  - Route `manual`: M3 makes no BTCPay call. It creates a refund task (R84) linked to
    the refund transaction, sets the refund transaction `pending` with «Reembolso
    manual: esperando la dirección del cliente.», and emails the customer «Indíquenos
    dónde devolverle su dinero» with the task's portal link.
- **R81.** **Address rules** (our design, from the coins' published formats), applied
  wherever an address is entered:
  - **Monero.** Monero's Base58 alphabet; 95 characters decoding to 69 bytes whose first
    byte is 18 (main address, starts with `4`) or 42 (subaddress, starts with `8`), or
    106 characters decoding to 77 bytes whose first byte is 19 (integrated address); the
    last 4 bytes equal the first 4 bytes of the Keccak-256 hash of the bytes before
    them. First bytes 24, 36, 53, 54, 63 (stagenet and testnet) are refused with «Esta
    dirección es de una red de prueba.» unless the provider is in test mode.
  - **USDT (Tron).** 34 characters starting with `T`, Bitcoin's Base58 alphabet, valid
    Base58Check checksum, 21 bytes whose first byte is `0x41`.
  - **USDT (Ethereum, Polygon, BNB Smart Chain).** `0x` followed by 40 hexadecimal
    characters; when the letters mix upper and lower case, the EIP-55 checksum must
    hold.
  - **USDT (Liquid).** 20 to 120 characters of `[0-9A-Za-z]`; the task form shows «No
    podemos comprobar esta dirección; confírmela con el cliente.»

  A failing address shows «La dirección no es válida para {moneda}.»

- **R82.** **The customer's address page** `/my/crypto-refund/<id>?access_token=<token>`
  (Community portal access token; a wrong token answers 404). It shows the coin, the
  network, the amount in the document currency and the approximate crypto amount
  («aprox.»), and the warning «Indique solo una dirección de {moneda} en la red {red}.
  Si la dirección es de otra red, el dinero se pierde y no podremos recuperarlo.» It
  asks the address twice (they must match: «Las direcciones no coinciden.») and a
  checkbox «Confirmo que esta dirección es mía y es de la red {red}.» It accepts input
  only while the task waits for an address; afterwards it shows the address with its
  middle hidden (first 6 and last 6 characters) and the task state. After a valid
  submission: «Gracias. Le avisaremos cuando enviemos su reembolso.»
- **R83.** **Staff may enter the address** (for example given by phone); the task
  records who entered it and when. Once the task is ready, the customer cannot change
  the address; staff can, and the chatter keeps the old value.
- **R84.** **Refund task.** Number (`CRF/%(year)s/`), company, coin, network, customer,
  refund transaction or review (R88), amount in the document currency, basis (R73),
  suggested crypto amount (R85), address, entered by, crypto amount sent, network
  transaction id, Monero transaction key (optional), proof file (optional), sent by,
  sent on, state: `waiting_address` «Esperando dirección», `ready` «Lista para enviar»,
  `done` «Enviada», `cancelled` «Cancelada». Menu: Facturación › Clientes › «Reembolsos
  en cripto».
- **R85.** **Suggested crypto amount.** Basis `document_amount`: amount ÷ the current
  rate `<CRYPTO>_<CURRENCY>` read from BTCPay when the task form is opened (shown with
  its time); basis `crypto_amount`: crypto amount paid × (refund amount ÷ transaction
  amount). Rounded down to 8 decimals, 12 for Monero (the plugin's divisibility). It is
  a suggestion; staff enter what they really sent.
- **R86.** **«Registrar envío».** From `ready`, with crypto amount sent > 0 and a
  network transaction id of the right form (Monero, Tron, Liquid: 64 hexadecimal
  characters; Ethereum, Polygon, BNB Smart Chain: `0x` + 64 hexadecimal characters) and,
  for Monero, an optional transaction key of 64 hexadecimal characters. The task becomes
  `done`, the refund transaction becomes done (Community then books the outgoing
  payment), and the customer gets «Le enviamos su reembolso» with amount, coin, network,
  masked address, transaction id and, for Monero, the transaction key with one sentence
  on how to check it in a wallet.
- **R87.** **No double refund.**
  1. The base's guard stays: refund transactions in draft, pending or done count against
     the refundable amount.
  2. One task per refund transaction, and one open task per review (database
     constraints).
  3. «Registrar envío» locks the task row and works only from `ready`; a second call
     fails with «Este reembolso ya se registró como enviado.»
  4. A network transaction id can be used once per coin across all tasks: «Esa
     transacción ya se registró en el reembolso {número}.»
  5. A refund request for a payment that has an open task or a pending BTCPay refund is
     refused: «Ya hay un reembolso en curso para este pago.»
  6. Cancelling a task (note required) cancels its refund transaction, which frees the
     amount.
- **R88.** **Returning money that was not accepted.** On a review of kind `underpaid`,
  `late`, `unconfirmed` (with a paid amount) or `orphan` that was not credited, the
  button «Devolver lo recibido»; on an `overpaid` review, «Devolver el exceso».
  - Route `btcpay`: M3 asks BTCPay for a refund of the BTCPay invoice
    (`POST /api/v1/invoices/{invoiceId}/refund`) with `refundVariant` `RateThen` (the
    crypto received) or `OverpaidAmount` (the excess), and `payoutMethods` as in R80; it
    emails the claim link; the review becomes `refunding` and is closed when the payout
    is `Completed`.
  - Route `manual`: a refund task whose crypto amount is fixed to the crypto received
    (or the excess: paid − due), the document-currency amount shown for information; the
    review is closed when the task is done.

  No refund transaction is created and nothing is booked: no payment was booked for this
  money (section 2.3).

- **R89.** **Access**: as R69.
- **R90.** **Reminders.** A task waiting for an address sends the customer a reminder
  after 3 and 10 days; after 30 days it creates an activity «El cliente no ha indicado
  dónde devolverle el dinero» for the review responsible. A daily cron does this.
- **R91.** **Monero task help.** The form of a Monero task says «BTCPay solo tiene una
  billetera de solo lectura. Envíe el reembolso desde su billetera Monero, la que tiene
  la clave de gasto.» and the transaction key field's help says «Si su billetera la
  muestra, la clave de la transacción permite al cliente comprobar el envío.»
- **R92.** **BTCPay cannot send.** When BTCPay answers a refund request of route
  `btcpay` with an HTTP 4xx error (for example no payout method is available for the
  coin), M3 creates a manual task instead and says so in the refund transaction's
  message: «BTCPay no pudo crear el reembolso; se creó un reembolso manual.» An HTTP 5xx
  or network error is shown to the user as the base does, and nothing is created.
- **R93.** **POS payments** are refunded the same way, from the payment in the back
  office (Community has no refund path for online payments inside the POS).
- **R94.** **Rate differences.** The rate of a refund is shown for information. Booking
  any gain or loss in crypto value belongs to the accounting spec of the parallel issue.
- **R95.** **Refund of a BTCPay transaction of another company** is refused by
  Community's multi-company rules; M3 adds nothing.

## 10. Setup (M2)

### 10.1 Connection test, checklist, guide

- **R96.** **Connection test.** The button «Probar conexión» (base) runs these checks in
  order and shows each result as «Correcto», «Aviso» or «Error», with the message below
  and, for every warning and error, what to do. Later checks that depend on a failed one
  are shown as «No comprobado».

  | #   | Check                      | How                                                                                                                              | Result and message (es)                                                                                                                                                                                                                                                                                 |
  | --- | -------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | C1  | Address                    | `btcpay_location` is `https://` + host (+ optional path), no query; `http://` only in test mode                                  | Error «La dirección de BTCPay debe empezar por https://.»                                                                                                                                                                                                                                               |
  | C2  | Server reachable           | `GET /api/v1/health` (no key)                                                                                                    | Error «No se pudo conectar con {dirección}: {motivo}. Revise la dirección y que el servidor esté encendido.»; TLS failure: «El certificado HTTPS de {dirección} no es válido.»; `synchronized: false`: Aviso «BTCPay se está sincronizando con la red; los pagos pueden tardar en verse.»               |
  | C3  | API key                    | `GET /api/v1/api-keys/current`                                                                                                   | 401/403: Error «La clave de API no es válida o fue borrada. Conecte BTCPay de nuevo.»                                                                                                                                                                                                                   |
  | C4  | Permissions                | Base check of the six permissions, scoped to the store                                                                           | Error «A la clave le faltan permisos: {lista}. Conecte BTCPay de nuevo.»; not scoped: Aviso «La clave sirve para todas las tiendas del servidor; es más seguro limitarla a esta tienda.»                                                                                                                |
  | C5  | Store                      | `GET /api/v1/stores/{storeId}`                                                                                                   | 403/404: Error «La tienda {id} no existe o la clave no tiene acceso a ella.»; OK shows the store name.                                                                                                                                                                                                  |
  | C6  | Server version and nodes   | `GET /api/v1/server/info`: `version`, `fullySynched`, `syncStatus[].available` per method id                                     | `version` < 2.0.0: Error «Se necesita BTCPay Server 2.0 o posterior (tiene {versión}).»; a linked coin whose method is not `available`: Error «{moneda}: el nodo o la billetera de BTCPay no está disponible.»                                                                                          |
  | C7  | Webhook                    | Base check (exists, points to this database) and `authorizedEvents` include the base's nine events, `enabled` true               | Error «El aviso automático (webhook) no existe o no apunta a esta base de datos. Pulse "Registrar webhook de nuevo".» / «El webhook no recibe todos los eventos necesarios…»                                                                                                                            |
  | C8  | This database is reachable | `web.base.url` is `https://` and its host is not `localhost`, an IP of a private range, or a name ending in `.local` or `.lan`   | Error «BTCPay no podrá avisar a esta base de datos: la dirección {url} no es accesible desde Internet.»                                                                                                                                                                                                 |
  | C9  | Coins on the store         | `GET /api/v1/stores/{storeId}/payment-methods?onlyEnabled=true`; also `supportedPaymentMethods` of C6                            | Per linked coin not enabled: Error «{moneda} no está activada en la tienda de BTCPay.»; not supported by the server at all: «El complemento de {Monero / USDt} no está instalado en BTCPay.» Refreshes the store snapshot (R4).                                                                         |
  | C10 | Rates                      | R5 for each linked coin and each currency: the company currency, plus the provider's allowed currencies when set                 | Error «BTCPay no tiene tipo de cambio para {par}. Configure una regla de cambio en la tienda de BTCPay.»                                                                                                                                                                                                |
  | C11 | Store settings             | `GET /api/v1/stores/{storeId}`: `paymentTolerance`, `networkFeeMode`, `speedPolicy`, `invoiceExpiration`, `monitoringExpiration` | `networkFeeMode` ≠ `Never` while R74 is `never`: Error «La tienda cobra comisión de red al cliente, pero usted eligió no cobrarla. Cámbielo en BTCPay: Ajustes de la tienda › Pago.»; `paymentTolerance` > 0: Aviso «La tienda acepta pagos incompletos; este sistema envía tolerancia 0 en cada pago.» |
  | C12 | Policy choices             | R77                                                                                                                              | Missing choice: Aviso in test mode, Error when enabled.                                                                                                                                                                                                                                                 |

  Each call has a 10-second timeout (our design). The results, the time and the user are
  stored on the provider and shown in a tab «Diagnóstico».

- **R97.** **Checklist.** The provider form shows a checklist «Puesta en marcha» with a
  mark per step, from stored results: 1 «Dirección de BTCPay» (C1), 2 «Conectado»
  (C3–C5), 3 «Webhook» (C7, C8), 4 «Monedas activas en BTCPay» (C9), 5 «Tipos de cambio»
  (C10), 6 «Decisiones legales y fiscales» (C12), 7 «Pago de prueba» (a done transaction
  of this provider in test mode exists), 8 «Activado» (state `enabled`).
- **R98.** **Guide.** A button «Guía» opens the guide of section 10.2 (a backend page,
  `base.group_system` only), and `readme/CONFIGURE.md` of M2 carries the same content.
- **R99.** **Monero and USDT warnings.** When Monero is linked, the coins tab shows
  «Monero usa una sola billetera para todo el servidor BTCPay. Use un servidor propio,
  no uno compartido con otros negocios.» When a USDT coin is linked: «Cada pago abierto
  reserva una dirección de su lista en BTCPay. Cargue tantas direcciones como pagos
  simultáneos espere.»
- **R100.** **No live call in tests and no call outside the button.** The connection
  test runs only on the button and on save of credentials (base); R4 and R5 use their
  own cache and cron. No check sends money or creates a BTCPay invoice.

### 10.2 Guide content (Spanish, our words; the implementer may format it but not drop steps)

1. **Qué necesita.** Un servidor BTCPay (propio, en un servidor virtual con el
   instalador oficial de BTCPay en Docker, o una cuenta en un servidor de un tercero,
   que conoce sus datos de venta y no sirve para Monero), un dominio con HTTPS para
   BTCPay, y que esta base de datos tenga una dirección pública con HTTPS. BTCPay es
   gratuito; usted paga el servidor.
2. **Tamaño del servidor.** Para Bitcoin con nodo podado: al menos 2 GB de memoria y 80
   GB de disco (requisitos publicados por BTCPay). Si añade Monero: el nodo de Monero
   podado ocupa unos 105 GB (medición de julio de 2026 en una guía pública); cuente con
   250 GB de disco SSD y 4 GB de memoria o más. USDT no necesita nodo propio, pero sí un
   servicio de acceso a la red (por ejemplo una clave de un proveedor de acceso a Tron)
   para uso real.
3. **Billetera.** Cree la tienda en BTCPay y conecte una billetera de Bitcoin de la que
   usted tenga las palabras de recuperación, guardadas fuera del servidor. Para devolver
   dinero en Bitcoin sin tocar el servidor, use una billetera de solo lectura y firme
   los envíos con su billetera; para envíos automáticos, BTCPay ofrece una billetera en
   el servidor, más cómoda y más expuesta.
4. **Lightning.** Opcional. Conecte un nodo Lightning a la tienda. Los pagos por
   Lightning se confirman al instante y las devoluciones pueden hacerse por Lightning.
5. **USDT.** Instale el complemento «Tether USDt» desde Complementos de BTCPay, active
   las redes que quiera aceptar (Tron, Ethereum, Polygon) y cargue una lista de
   direcciones de su billetera de USDT: cada pago abierto reserva una. BTCPay no puede
   enviar USDT: las devoluciones se hacen a mano desde su billetera.
6. **Monero.** Solo con un servidor propio: el complemento de Monero usa una sola
   billetera para todas las tiendas del servidor. Active Monero en el instalador de
   BTCPay (variable `BTCPAYGEN_CRYPTO2=xmr`), instale el complemento de Monero, y en la
   tienda cree una billetera de solo lectura con su dirección principal, su clave
   privada de vista y la altura de restauración. La clave de gasto nunca va al servidor.
   Elija cuántas confirmaciones pedir (recomendado: al menos 1; 10 para montos altos).
   Devoluciones: a mano, desde su billetera.
7. **Tipo de cambio.** BTCPay debe poder convertir pesos dominicanos (DOP) y cualquier
   otra moneda en la que usted facture. En la tienda de BTCPay, revise las reglas de
   cambio y compruebe con la vista previa que obtiene un valor para BTC_DOP (y USDT_DOP,
   XMR_DOP si los usa). La prueba de conexión lo comprueba.
8. **Conectar.** En este sistema: Facturación › Configuración › Proveedores de pago ›
   BTCPay. Escriba la dirección de BTCPay, guarde, pulse «Conectar BTCPay Server», elija
   la tienda y autorice. Vuelva y pulse «Probar conexión». Corrija lo que salga en rojo.
9. **Monedas y lugares.** En la pestaña «Monedas», elija qué monedas acepta y dónde. En
   el punto de venta, use solo monedas rápidas (Lightning, USDT en Tron o Polygon).
10. **Tiempos.** Tiempo para pagar: 15 minutos es lo habitual. Vigilar pagos tardíos: 24
    horas. Confirmaciones: «Normal» salvo para montos altos.
11. **Decisiones legales y fiscales.** Elija una opción en cada una. El sistema muestra
    las fuentes de cada opción. No es asesoría legal: consulte a su contador o abogado.
12. **Pago de prueba.** Con el proveedor en modo de prueba y una tienda BTCPay en una
    red de prueba, haga un pago pequeño desde la tienda en línea y compruebe que el
    pedido se confirma. Luego active el proveedor.
13. **Día a día.** Revise «Revisiones de pagos en cripto» y «Reembolsos en cripto» en
    Facturación. Nunca marque una factura como pagada en BTCPay para confirmar un
    pedido: use la revisión en este sistema.

## 11. Quotations and shop orders (M4, `sale_payment_btcpay`)

- **R101.** **Places.** On the sale portal (`/my/orders/<id>`) and the shop's payment
  step (which reuses the sale portal's payment values), the order passed as
  `sale_order_id` gives the place by R16: `shop` when it has a website (M9), else
  `quotation` (M4). A shop order paid later from the portal therefore stays `shop` (our
  design). M4 does not depend on `website_sale`; M9 adds the `shop` rule.
- **R102.** **No second payment while one confirms.** While a BTCPay transaction linked
  to a sale order is `pending`, the order is not "to be paid" (extension of
  `sale.order._has_to_be_paid`): the portal hides the pay button and shows «Ya recibimos
  un pago en cripto para este pedido y la red lo está confirmando. No necesita pagar de
  nuevo.», and `/my/orders/<id>/transaction` refuses a new transaction with «Este pedido
  tiene un pago en cripto en confirmación.» Transactions in `draft` do not block (the
  customer may still change method; R8 and R30 keep each BTCPay invoice tied to its own
  transaction).
- **R103.** **Cancelling an order that has a crypto payment confirming** posts in its
  chatter «Este pedido tiene un pago en cripto en confirmación ({referencia}). Si se
  confirma, se creará una revisión para devolverlo o aplicarlo.» The cancellation goes
  on; R58 handles the payment when it is done.
- **R104.** **Down payments.** A down payment chosen in the portal
  (`prepayment_percent`) is one transaction for that amount; when it is fully paid it
  confirms the order (Community). This is not a partial payment in the sense of R34 and
  R48: R34 is about a transaction that received less than its own amount.

## 12. Bookings sold in the shop (M5, `website_sale_resource_booking_payment_hold`)

M5 does not depend on BTCPay; it is generic for any provider whose payments take time.

- **R105.** **Setting.** On every payment provider: «Mantener reservas mientras se
  confirma el pago (horas)» (`booking_hold_hours`), integer, default 0. On install, and
  when a provider with `code = 'btcpayserver'` is created, the value is 24 (our design:
  BTCPay's default monitoring window). M5 compares the code as text and needs no BTCPay
  module.
- **R106.** **Fresh hold when payment starts.** When a transaction is created for a shop
  order whose lines have held bookings (`expiration` set), each such booking's
  expiration becomes the later of its current value and now + the product's booking
  timeout (`resource_booking_timeout` hours).
- **R107.** **Longer hold while the payment confirms.** When that transaction becomes
  `pending` and its provider's `booking_hold_hours` > 0, each such booking's expiration
  becomes the later of its current value and now + `booking_hold_hours`.
- **R108.** **No change on failure.** When the transaction is cancelled or in error, M5
  changes nothing; the existing cron releases the bookings when their expiration passes.
- **R109.** **Payment after release.** When the order is confirmed and one of its
  bookings was cancelled in the meantime, M5 posts in the order's chatter and creates an
  activity for the order's salesperson (or, without one, the booking type's responsible
  user) «El pago llegó, pero la reserva {reserva} ya se había liberado. Reprograme la
  cita con el cliente o devuélvale el pago.» The order stays confirmed.

## 13. Point of sale and self-order (M6, `pos_online_payment_btcpay`)

- **R110.** **Places.** On `/pos/pay/<order_id>` the POS order gives the place by R16:
  `self_order` when its `source` is `mobile` or `kiosk`, else `pos`. The coins offered
  are those allowed at that place (default R12: not Bitcoin on-chain, not USDT on
  Ethereum, not Monero).
- **R111.** **Customer's phone while the payment confirms.** For a BTCPay transaction in
  `pending`, `/pos/pay/confirmation` shows «Pago recibido. Esperando la confirmación de
  la red…» and reloads itself every 5 seconds until the transaction is done (Community's
  success page), cancelled or in error (R41 texts), instead of Community's error page.
- **R112.** **Till while the payment confirms.** When a BTCPay transaction of a POS
  order becomes `pending`, M6 sends the POS the same bus notification Community sends on
  done, with a flag; the waiting popup then shows «El cliente pagó en {moneda};
  esperando confirmación de la red.» It goes on waiting as before.
- **R113.** **Self-order.** A pending BTCPay transaction is reported to the kiosk as
  `progress`, not `fail`.
- **R114.** **Payment window.** When the transaction is cancelled because the BTCPay
  invoice expired unpaid, the customer's phone shows the R41 text and the till popup
  shows «El pago en cripto venció sin recibir dinero.»
- **R115.** **Orphan payments.** When a BTCPay transaction linked to a POS order (or
  created for one that was deleted, R16 stores the place) becomes done, or one of its
  reviews is credited, and the order is gone, cancelled, already paid in full, or its
  session is not open, M6 does not add the payment to the order and creates an `orphan`
  review «Pago sin pedido abierto en el punto de venta». The money is then refunded
  (R88) or applied by staff by hand. Community's `_process_pos_online_payment` runs only
  when none of these holds.
- **R116.** **Slow coins at the counter.** If an administrator adds Bitcoin, USDT
  (Ethereum) or Monero to place `pos` or `self_order`, the coins tab shows «{moneda}
  puede tardar más de 10 minutos en confirmarse; no es adecuada para cobrar en caja.» (a
  warning, not a block).
- **R117.** **Texts.** The POS pay page shows the coin lines of R10 and the notice of
  R72.
- **R118.** **Refunds.** As R93.
- **R119.** **No other change.** M6 changes nothing for other providers, and nothing in
  Community's provider list of a POS online payment method beyond R110.

## 14. Contracts paid by link (M7, `contract_payment_link`; M8, `website_sale_contract_payment_link`)

Saved-method charging (`contract_payment_token`) needs a token, which crypto does not
have. Instead, a contract can be paid by a link sent with each period's invoice. M7
reuses the attempt records, the hold, the follow-up crons and the stop rule of
`contract_payment_token` (spec `specs/contract_recurring_revenue.md`, sections C–F).
"CRR R*n*" refers to that spec. M7 has no crypto code and works for any provider that
can pay an invoice in the portal.

- **R120.** **Field.** On contract templates and contracts: «Enviar enlace de pago con
  cada factura» (`charge_by_link`, boolean). A contract takes the template's value when
  created and when its template changes, as `charge_automatically` does. Both true on
  the same record raises «Elija cobrar con el método de pago guardado o enviar un enlace
  de pago, no ambos.»
- **R121.** **Queue.** The scheduled invoicing (`_charge_queue_scheduled`) queues an
  attempt with origin `scheduled` for each customer invoice of a contract with
  `charge_by_link`, as it does for `charge_automatically`.
- **R122.** **Send.** The hourly charge cron handles a link attempt with the existing
  preparation rules (invoice posted if draft; cancelled invoice → `cancelled` with
  reason `invoice_cancelled`; nothing due → `cancelled` with reason `nothing_due`;
  contract on hold → `not_attempted` with reason `on_hold`), then, instead of charging a
  token, emails the invoice's partner «Su factura {número} está lista para pagar» with
  the invoice PDF attached and the link from `account.move._get_portal_payment_link()`
  (Community; amount and access token signed), and sets the attempt's new outcome
  `link_sent` «Enlace enviado» with `date_sent`.
- **R123.** **Paying.** The link opens the invoice in the portal, where every provider
  compatible with the invoice is offered; BTCPay coins appear if allowed at place
  `contract` (R16).
- **R124.** **Outcome.** When the invoice of a `link_sent` attempt has no residual left,
  or a done transaction is linked to it, the attempt becomes `paid` with `date_outcome`;
  a pending transaction linked to it makes it `pending`, and the existing pending
  reminder (CRR R33, 5 days) applies.
- **R125.** **Reminders.** Company settings «Recordatorios del enlace de pago (días
  después del envío)»: two integers, defaults 3 and 7. On each, if the invoice still has
  a residual and no transaction is pending, the partner gets «Recordatorio: su factura
  {número} sigue pendiente de pago» with the same link; each reminder is sent once per
  attempt.
- **R126.** **Unpaid.** Company setting «Considerar impaga la factura después de
  (días)», default 15. When the invoice of a `link_sent` attempt still has a residual
  that many days after `date_sent`, the attempt becomes `unpaid` «Sin pagar» and the
  contract `charge_failing`; `_charge_failing_attempts` (which today keeps last
  `declined` attempts on unpaid invoices, CRR R29) also keeps last `unpaid` attempts, so
  the stop rule of CRR R35 (`contract_charge_stop_days`) applies to them.
- **R127.** **Hold.** A contract on hold (`charge_on_hold`) gets no link and no
  reminder.
- **R128.** **By hand.** The contract form has «Enviar enlace de pago» for its posted
  invoices with a residual; it queues an attempt with origin `manual`.
- **R129.** **Portal.** The contract's portal page shows «Forma de pago: enlace con cada
  factura» and its open invoices, each with a «Pagar» button.
- **R130.** **Switching.** Changing `charge_by_link` or `charge_automatically` applies
  to invoices created after the change; queued attempts keep their mode.
- **R131.** **Saved method kept.** A contract in link mode keeps its saved payment
  method, if any, unused.
- **R132.** **Shop checkout without a saved method (M8).** `_is_tokenization_required`
  (website_sale_contract) returns false when every contract product in the cart has a
  template with `charge_by_link` and none with `charge_automatically`; so redirect
  providers, BTCPay included, are offered.
- **R133.** **Contracts created at checkout (M8)** take `charge_by_link` from their
  template, and the message about a missing saved payment method is not posted for them.
- **R134.** **Texts (M8).** The product page and the cart line of such a product show
  «Pagará cada periodo con un enlace que le enviaremos por correo.»
- **R135.** **First invoice (M8).** The checkout transaction pays the first invoice, as
  `website_sale_contract` already does. With a crypto payment that is still confirming,
  the contract is created only when the transaction is done (existing behaviour).

## 15. Acceptance tests

Each module's tests run with only that module and its dependencies installed, as
`run-tests` does. Each test names the R-numbers it covers. Tests that need Community's
demo or wire-transfer provider, or a module that is not a dependency, live in a
test-only module that is in no profile, following `contract_payment_token_demo_test`:
`payment_btcpay_coins_contract_test` (M1 with OCA `contract`, for place `contract`) and
`website_sale_contract_payment_link_demo_test` (M8 with `payment_custom`).

### 15.1 Common data and the fake BTCPay

Unless a test says otherwise:

- Clock frozen at **2026-12-01 12:00:00 UTC** (Unix `1796126400`). Users' time zone
  `America/Santo_Domingo`.
- Company **C1** "Demo Company", country Dominican Republic, currency DOP. USD active,
  Odoo rate 1 USD = 60.00 DOP.
- Users: **admin** (Settings administrator and billing administrator); **acc**
  (`account.group_account_manager`); **billing** (`account.group_account_invoice` only);
  **U1** portal user of P1.
- Contacts: **P1** "Ana Pérez", `ana@ejemplo.test`, tax id `X0000001` (fictional);
  **P2** "Luis Gómez", `luis@ejemplo.test`, no tax id.
- Journal **Banco** (bank, DOP).
- Provider **B1**: name "BTCPay", `code` `btcpayserver`, state `test`, company C1,
  journal Banco, `btcpay_location` `https://btcpay.ejemplo.test`, `btcpay_store_id`
  `STORE1`, `btcpay_api_key` `TEST-API-KEY-0001`, `btcpay_webhook_id` `WH1`,
  `btcpay_webhook_secret` `test-webhook-secret`; coins linked: Bitcoin, Bitcoin
  Lightning, USDT (Tron), Monero, with the default places of R12 and no bounds; payment
  window 15, monitoring 24 hours, confirmations `MediumSpeed`, late payments `review`,
  buyer data off, review responsible **acc**. Store snapshot read at 11:30: `BTC-CHAIN`,
  `BTC-LN`, `USDT-TRON`, `XMR-CHAIN`.
- Policy choices for C1 (only where a test says "with choices"): identification `none`,
  notice `show`, refund basis `document_amount`, network fee `btcpay`, all by admin at
  11:00.
- Invoice **F1**: customer P1, one line DOP 2,000.00 + ITBIS 18 % = **DOP 2,360.00**,
  posted, number `INV/2026/00001`. Invoice **F2**: P1, **USD 100.00**, posted. Invoice
  **F3**: P2, **DOP 500.00**, posted. Invoice **F4**: P1, **DOP 1,180.00**, posted.
- Sale order **S1** (M4 tests): P1, total **DOP 5,900.00** (5,000.00 + ITBIS), state
  `sent`, `require_payment` true, `prepayment_percent` 1.0, no website.
- Rates in the fake: `BTC_DOP` 5,900,000.00; `USDT_DOP` 59.00; `XMR_DOP` 11,800.00;
  `BTC_USD` 100,000.00; `USDT_USD` 1.00; `XMR_USD` 200.00. So F1 = 0.0004 BTC = 40 USDT
  = 0.2 XMR, and F4 = 0.1 XMR.
- **Fake BTCPay**: `requests.request` called by the Greenfield client is patched. The
  fake records method, URL, headers and JSON body of each call, keeps the invoices it
  created, and answers by the published schemas (sources file, section 4). Any URL the
  test does not foresee fails the test. No test opens a network connection. Default
  answers:
  - `POST /api/v1/stores/STORE1/invoices` → 200 with `id` `INV1`, `INV2`… per call,
    `storeId` `STORE1`, `amount` and `currency` and `metadata` and `checkout` as sent,
    `status` `New`, `additionalStatus` `None`, `paidAmount` `"0.00"`, `checkoutLink`
    `https://btcpay.ejemplo.test/i/INV1`, `createdTime` `1796126400`, `expirationTime`
    `1796127300` (+15 min), `monitoringExpiration` `1796212800` (+24 h).
  - `GET` of an invoice, under `/api/v1/stores/STORE1/invoices/{id}` or
    `/api/v1/invoices/{id}` → the stored invoice, with the `status`, `additionalStatus`
    and `paidAmount` the test sets.
  - `GET …/invoices/{id}/payment-methods` → one entry per method sent in
    `checkout.paymentMethods`, e.g.
    `{"paymentMethodId": "BTC-CHAIN", "currency": "BTC", "rate": "5900000.00", "amount": "0.00040000", "paymentMethodPaid": <paid>, "totalPaid": <paid>, "due": <amount − paid>, "paymentMethodFee": "0.00000000", "payments": [...]}`
    with `<paid>` set by the test (default `"0"`).
  - `GET /api/v1/stores/STORE1/payment-methods?onlyEnabled=true` →
    `[{"paymentMethodId": "BTC-CHAIN", "enabled": true}, {"paymentMethodId": "BTC-LN", "enabled": true}, {"paymentMethodId": "USDT-TRON", "enabled": true}, {"paymentMethodId": "XMR-CHAIN", "enabled": true}]`.
  - `GET /api/v1/stores/STORE1/rates?currencyPair=<P>` →
    `[{"currencyPair": "<P>", "rate": "<rate above>", "errors": []}]`; for a pair
    without a rate above, `"rate": null` and `"errors": ["No rate available"]`.
  - `POST …/invoices/{id}/refund` →
    `{"id": "PP1", "viewLink": "https://btcpay.ejemplo.test/pull-payments/PP1", …}`
    (PP2… per call).
  - `GET /api/v1/health` → `{"synchronized": true}`; `GET /api/v1/server/info` →
    `{"version": "2.5.1", "fullySynched": true, "supportedPaymentMethods": ["BTC-CHAIN", "BTC-LN", "BTC-LNURL", "USDT-TRON", "XMR-CHAIN"], "syncStatus": [{"paymentMethodId": "BTC-CHAIN", "available": true}, {"paymentMethodId": "XMR-CHAIN", "available": true}]}`;
    `GET /api/v1/api-keys/current` → the six permissions of A1 suffixed `:STORE1`;
    `GET /api/v1/stores/STORE1` →
    `{"id": "STORE1", "name": "Tienda Demo", "networkFeeMode": "MultiplePaymentsOnly", "paymentTolerance": 0, "speedPolicy": "MediumSpeed", "invoiceExpiration": 900, "monitoringExpiration": 86400}`;
    `GET /api/v1/stores/STORE1/webhooks/WH1` →
    `{"id": "WH1", "enabled": true, "url": "<web.base.url>/payment/btcpay/webhook", "authorizedEvents": {"everything": false, "specificEvents": [the base's nine events]}}`.
- **Webhook helper** `W(type, invoice, delivery="D<n>", original=<same>)`: POST to
  `/payment/btcpay/webhook` the compact UTF-8 JSON
  `{"deliveryId": <delivery>, "webhookId": "WH1", "originalDeliveryId": <original>, "isRedelivery": <delivery != original>, "type": <type>, "timestamp": 1796126400, "storeId": "STORE1", "invoiceId": <invoice>}`
  with header
  `BTCPay-Sig: sha256=<hex HMAC-SHA256 of the body bytes with key test-webhook-secret>`.
- **Pay helper** `pay(document, coin)`: as the document's customer, create the
  transaction through the document's page route with the coin as payment method, then
  POST `/btcpay/checkout` with its reference. The transaction's reference is written `T`
  below.

### 15.2 Coins and places (M1)

1. **(R1, R13, R79)** After install, eight coins exist with the codes, BTCPay method ids
   and refund routes of section 3.1; `btcpay_usdt_bsc` is archived; each has
   `support_refund` `partial` and `support_tokenization` false. The eight places of R13
   exist with their Spanish names.
2. **(R7)** On a database with the base and a BTCPay provider B0 linked to the generic
   method, installing M1 leaves B0 linked to Bitcoin and Bitcoin Lightning only. Calling
   M1's uninstall hook links the generic method back.
3. **(R2)** Linking Community's payment method `card` to B1 raises «Este proveedor solo
   acepta monedas de BTCPay.»
4. **(R3, R12)** Linking USDT (Ethereum) to B1 creates its availability row with places
   `shop`, `quotation`, `invoice`, `link`, `donation`, `contract` and no bounds;
   unlinking it archives the row. User **acc** cannot write the row (AccessError).
   **(R18)** Before unlinking, B1's «Monedas» tab lists that row with «Activa en BTCPay»
   unticked (`USDT-ETHEREUM` is not in the snapshot) and «Tipo de cambio» 59.00
   (`USDT_DOP`).
5. **(R11, R14)** As U1, the payment form of F1 (`/my/invoices/<F1>`) offers, for B1,
   Bitcoin, Bitcoin Lightning, USDT (Tron) and Monero. After removing `invoice` from
   Monero's places, the same page offers the first three only.
6. **(R4)** With a snapshot read at 11:30 that lacks `XMR-CHAIN`, F1's form does not
   offer Monero. With a snapshot read at 09:00 (3 hours old) that lacks it, Monero is
   offered and the provider form shows «La lista de monedas activas en BTCPay no se ha
   actualizado desde 01/12/2026 05:00» (local time).
7. **(R5)** The fake answers `XMR_DOP` with an error: F1's form (DOP) does not offer
   Monero; F2's form (USD) offers it (`XMR_USD` = 200.00). Rendering F1's form a second
   time at 12:05 makes no new rates call (fake count unchanged); at 12:11 it makes one.
8. **(R6)** Bitcoin's row has minimum DOP 1,000.00: F1 (2,360.00) offers Bitcoin, F3
   (500.00) does not. F2 (USD 100.00 = DOP 6,000.00) offers it; with maximum DOP
   5,000.00, F2 does not.
9. **(R10)** F1's form HTML contains, under Bitcoin, «Se confirma en la red de Bitcoin
   (normalmente entre 10 y 60 minutos). El tipo de cambio se mantiene 15 minutos.» and,
   under USDT (Tron), «USDT en la red Tron. Envíe solo desde esa red.»
10. **(R15, R16)** Transactions created with `pay()` get the place: F1 → `invoice`; a
    payment link `/payment/pay` for P1, DOP 100.00, no document → `link`; the place
    function called with no document and no donation flag answers `link`. In the
    test-only module with OCA `contract`: an invoice whose line has `contract_line_id` →
    `contract`.
11. **(R17)** After Monero loses place `invoice`, creating a Monero transaction for F1
    through `/invoice/transaction/<F1>` answers «Esta moneda no está disponible para
    este pago.» and no transaction exists.
12. **(R8, R26–R29, R75)** `pay(F1, Bitcoin)`: the fake recorded one POST whose body has
    `amount` 2360.00 (as a decimal string), `currency` `DOP`, `metadata` exactly
    `{"orderId": T, "itemDesc": "INV/2026/00001"}`, and `checkout` with `paymentMethods`
    `["BTC-CHAIN"]`, `defaultPaymentMethod` `BTC-CHAIN`, `expirationMinutes` 15,
    `monitoringMinutes` 1440, `speedPolicy` `MediumSpeed`, `paymentTolerance` 0, the
    base's `redirectURL` and `redirectAutomatically` true.
13. **(R8)** `pay(F1, Bitcoin Lightning)` sends `paymentMethods` `["BTC-LN"]` (the
    snapshot has no `BTC-LNURL`); with `BTC-LNURL` added to the snapshot,
    `["BTC-LN", "BTC-LNURL"]`.
14. **(R25)** With buyer data on, `metadata` also has `buyerName` "Ana Pérez" and
    `buyerEmail` "ana@ejemplo.test".
15. **(R9)** Create the Monero transaction for F1, then remove `invoice` from Monero's
    places, then POST `/btcpay/checkout`: the fake recorded no POST; the transaction is
    in `error` with «Esta moneda ya no está disponible para este pago. Vuelva atrás y
    elija otra forma de pago.»
16. **(R30)** `pay(F1, Bitcoin)` creates INV1. POSTing `/btcpay/checkout` again
    redirects to INV1's link without a new POST. When the fake's INV1 shows
    `checkout.paymentMethods` `["BTC-CHAIN", "BTC-LN"]`, a new checkout creates INV2.
17. **(R7, R8, R10, R47)** With the generic method linked to B1 again, F1's form shows
    under it «Monedas aceptadas: Bitcoin, Bitcoin Lightning, USDT (Tron), Monero.», and
    paying with it sends `paymentMethods`
    `["BTC-CHAIN", "BTC-LN", "USDT-TRON", "XMR-CHAIN"]`. When the fake reports
    `BTC-CHAIN` paid 0.0003 and `XMR-CHAIN` paid 0.05 (DOP 1,770.00 and 590.00), T keeps
    `BTC-CHAIN` as its method, its form lists `XMR-CHAIN` as well, and the refund route
    of T is `manual`.
18. **(R20)** A second provider of Community's code `none`, in test state, with method
    `card`, is offered on F1's form whatever the coin places are.
19. **(R21–R23)** Payment window 4 or 121 and monitoring 0 or 169 are refused on save.
    With confirmations «Normal», the form shows «Bitcoin: 1 confirmación · USDT: 6
    bloques · USDT (Liquid): 1 confirmación · Monero: según el ajuste de la tienda en
    BTCPay · Lightning: al instante»; with «Máxima seguridad», «Bitcoin: 6
    confirmaciones · USDT: 20 bloques…».

### 15.3 Links and donations (M1)

20. **(R14, R16)** A payment link built by Community's link wizard for F1 opens the
    invoice portal page and offers the coins of place `invoice`; a link from the generic
    wizard with no document offers those of place `link`.
21. **(R16, R43)** With `website_payment` installed (test-only module), `/donation/pay`
    offers the coins of place `donation`; a donation transaction is placed `donation`;
    when it goes `pending → done`, the donor gets both Community's thank-you email and
    «Pago confirmado».

### 15.4 Outcomes on F1 (M1)

Each test starts with `pay(F1, Bitcoin)` (INV1) unless it says otherwise.

22. **(R32, R41)** Fake INV1 `Processing`/`None`, `paidAmount` 2360.00;
    `W(InvoiceProcessing, INV1)` → T is `pending` with «Pago recibido en Bitcoin.
    Esperando confirmaciones de la red.»; the status page values for T contain
    «Recibimos su pago en Bitcoin. La red lo está confirmando; esto puede tardar hasta
    una hora.»
23. **(R33, R42, R45)** Then INV1 `Settled`/`None`, payment-methods `BTC-CHAIN` paid
    `0.00040000`; `W(InvoiceSettled, INV1)` → T `done`; an `ir.cron.trigger` for
    `payment.cron_post_process_payment_tx` at 12:00 exists. After post-processing, an
    `account.payment` of DOP 2,360.00 on Banco is posted and F1 is paid. T shows method
    `BTC-CHAIN`, crypto `BTC`, rate 5,900,000.00, due 0.0004, paid 0.0004, fee 0.
    **(R49)** In a second run with `paymentMethodFee` 0.00001000, T shows that fee and
    the booked payment is still DOP 2,360.00.
24. **(R43)** In test 23, P1 received one email «Pago confirmado» mentioning
    `INV/2026/00001`. If INV1 goes straight from `New` to `Settled` (no pending step),
    no such email is sent.
25. **(R34, R48, R51, R57)** INV1 `Expired`/`PaidPartial`, `paidAmount` 1475.00,
    `BTC-CHAIN` paid 0.00025; `W(InvoiceExpired, INV1)` → T `cancel` with «Pago
    incompleto: se recibió RD$ 1,475.00 de RD$ 2,360.00.»; one review `underpaid`,
    `open`, expected 2,360.00, received 1,475.00, difference 885.00; an activity
    «Revisar pago en cripto» for acc; P1 got «Estamos revisando su pago»; F1's residual
    is 2,360.00.
26. **(R52, R60, R69)** acc clicks «Acreditar lo recibido» on that review → a
    transaction `T-C1` of DOP 1,475.00, done, linked to F1 and to the review, with no
    BTCPay invoice id; after post-processing F1's residual is 885.00; the review is
    `credited`; billing cannot click the button (AccessError); a second credit on the
    same review is refused.
27. **(R35, R24)** `W(InvoiceExpired, INV1)` with `Expired`/`None` → T `cancel`, no
    review. Then INV1 `Expired`/`PaidLate`, `paidAmount` 2360.00;
    `W(InvoicePaymentSettled, INV1, delivery="D2")` → one review `late`, T stays
    `cancel`, F1 unpaid. Same with late payments `credit`: `T-C1` of DOP 2,360.00 is
    done, the review is `credited` with «Acreditado automáticamente según la
    configuración del proveedor.», F1 is paid after post-processing.
28. **(R36, R41)** INV1 `Settled`/`PaidOver`, `paidAmount` 2655.00 → T done for
    2,360.00, review `overpaid` with difference 295.00; the status values for T contain
    «Recibimos RD$ 295.00 más de lo debido».
29. **(R37, R53)** INV1 `Settled`/`Marked`, `paidAmount` 0.00 → T `pending`, review
    `marked`, F1 unpaid. «Aceptar» → T done and F1 paid after post-processing. In a
    second run, «Rechazar» → T `cancel`, review `closed`. **(R54)** On another open
    review, «Cerrar sin acción» without a note is refused; with the note «Cliente pagó
    en efectivo» the review is `closed`.
30. **(R38)** After test 22 (T pending), INV1 `Invalid`/`None`, `paidAmount` 2360.00 → T
    `error` with «El pago no se confirmó en la red.», review `unconfirmed`. With
    `paidAmount` 0.00 → T `error`, no review.
31. **(R39)** After test 23 (T done), INV1 `Invalid`/`Marked` → T stays done, review
    `reversed` «BTCPay cambió esta factura a Inválida después de confirmarse el pago.»
32. **(R50, R65)** INV1 `Settled`/`None` with `paidAmount` 2300.00 → T not done, review
    `underpaid`, its chatter says the paid amount is short. Second case: `paidAmount`
    2360.00 but payment-methods shows `XMR-CHAIN` paid → T not done, review `marked`.
33. **(R55)** T `pending` (test 22). The daily cron at 2026-12-03 11:59 UTC does
    nothing; at 2026-12-03 12:00:01 (one day after `monitoringExpiration`) it creates a
    review `unconfirmed` and sets T `error`; F1's `_has_to_be_paid()` is true again.
34. **(R56)** Two deliveries with different `originalDeliveryId` for INV1
    `Expired`/`PaidPartial`, first with `paidAmount` 1475.00, then 1770.00 → one open
    review whose received value is 1,770.00.
35. **(R58)** F1 is paid in full by a bank payment; then INV1 `Settled`/`None` → T done,
    after post-processing an `account.payment` of 2,360.00 exists as customer credit,
    and a review `document_closed`.
36. **(R31)** INV1 with `status` `Weird` → T `error` with «Estado de BTCPay desconocido:
    Weird.»
37. **(R44, R46)** T's form (test 25) shows «Vencida» / «Pago incompleto» and a link
    `https://btcpay.ejemplo.test/invoices/INV1`.
38. **(R59)** With three reviews: an `underpaid` one credited as in test 26, an
    `underpaid` one not credited as in test 25, and the `overpaid` one of test 28, the
    filter «Dinero recibido sin registrar» shows the last two only.

### 15.5 Security (M1)

39. **(R61)** A body of 70,000 bytes → HTTP 413; the fake recorded no call.
40. **(A4, R62)** After `pay(F1, Bitcoin)` (INV1, fake status `Settled`), the exact body
    `{"deliveryId":"D1","webhookId":"WH1","originalDeliveryId":"D1","isRedelivery":false,"type":"InvoiceSettled","timestamp":1796126400,"storeId":"STORE1","invoiceId":"INV1","metadata":{"orderId":"S00001-1"},"manuallyMarked":false,"overPaid":false}`
    with header
    `BTCPay-Sig: sha256=8bf5e6d816139673165f97a40056636c3e95e249d66c98dfdcc5c5bcb848218d`
    is accepted (HTTP 200) and logged; with the last hex digit changed it is refused
    (HTTP 400). Sent again unchanged → HTTP 200 and the fake recorded no second `GET` of
    INV1. Sent with `deliveryId` `D2`, `originalDeliveryId` `D1`, `isRedelivery` true →
    same: no processing.
41. **(R62)** The fake answers the invoice `GET` with HTTP 500 → the webhook does not
    answer 2xx and no delivery-log row exists; after the fake is fixed, the same body is
    processed.
42. **(R63, R64)** After test 23 (T done), the body of test 22's `InvoiceProcessing` is
    sent again under a new `originalDeliveryId` → T stays done, no review. A body whose
    extra keys say `"status": "Settled"` while the fake invoice is `New` leaves T draft.
43. **(R66)** billing and acc reading `btcpay_api_key` of B1 get an AccessError; admin's
    form shows «Termina en …0001».
44. **(R67)** With the fake answering 500 to `GET /api/v1/stores/STORE1` and logs
    captured at DEBUG for `odoo.addons`, running the connection test writes no line
    containing `TEST-API-KEY-0001` or `test-webhook-secret`.
45. **(R68)** admin changes the API key and the payment window from 15 to 20 → two
    change-log rows: «Clave de API» «(cambiado)» → «(cambiado)», and «Tiempo para pagar
    (minutos)» 15 → 20, user admin, 12:00. admin cannot delete them.
46. **(R70)** A draft Bitcoin transaction for F1 created at 2026-11-30 11:59 UTC → POST
    `/btcpay/checkout` shows «Este intento de pago venció. Vuelva a la página de pago.»
    and the fake recorded no POST.

### 15.6 Policy choices (M2)

47. **(R77, R78)** Without choices, setting B1 to `enabled` raises «Antes de activar los
    pagos con cripto, elija una opción en: Identificación del cliente en pagos con
    cripto, Aviso sobre criptomonedas, Base de los reembolsos de pagos aceptados,
    Comisión de red cobrada al cliente.» In test mode F1's form shows «Modo de prueba:
    faltan decisiones de configuración».
48. **(R71)** "With choices", identification `threshold` DOP 2,000.00: F1 for P1 (has a
    tax id) offers the coins; an invoice like F1 for P2 shows «Para pagos con cripto de
    más de RD$ 2,000.00 necesitamos su nombre completo y su cédula o RNC.» and no coin;
    F3 (P2, DOP 500.00) offers the coins.
49. **(R72)** Notice `show`: F1's form contains the default notice text; `hide`: it does
    not.
50. **(R73)** `document_amount` → B1's `btcpay_refund_variant` is `Fiat` and read-only;
    a new choice `crypto_amount` → `RateThen`.
51. **(R76)** Two successive choices for the notice → two rows; the current one is the
    latest; both show admin and their time; the change log of B1 has two rows.

### 15.7 Refunds (M3)

T1 is a done Bitcoin transaction for F1 (test 23). T2 is a done Monero transaction for
F4 (DOP 1,180.00, 0.1 XMR paid). Choices as in 15.1.

52. **(R80)** Full refund of T1's payment with Community's wizard → the fake recorded
    `POST …/invoices/INV1/refund` with body
    `{"refundVariant": "Fiat", "payoutMethods": ["BTC-CHAIN"]}`; the refund transaction
    is `pending`; P1 got «Reclame su reembolso» containing
    `https://btcpay.ejemplo.test/pull-payments/PP1`. The refund wizard shows the route
    «BTCPay (el cliente reclama con un enlace)» (R79). A signed `PayoutUpdated` webhook
    with `pullPaymentId` `PP1`, `payoutState` `Completed` sets it done (base).
53. **(R80)** For a done Lightning transaction for F1, a partial refund of DOP 1,000.00
    sends
    `{"refundVariant": "Custom", "customAmount": "1000.0", "customCurrency": "DOP", "payoutMethods": ["BTC-LN"]}`
    (amount as a decimal string).
54. **(R80, R84)** Refund of T2 → no call to the fake; one task `waiting_address`, coin
    Monero, amount DOP 1,180.00; refund transaction `pending` «Reembolso manual:
    esperando la dirección del cliente.»; P1 got «Indíquenos dónde devolverle su dinero»
    with the task's portal link.
55. **(R82)** That link with a wrong token → 404. With the right one, the page shows
    "Monero" and «Si la dirección es de otra red, el dinero se pierde». Two different
    addresses → «Las direcciones no coinciden.» The address
    `4AdUndXHHZ6cfufTMvppY6JwXNouMBzSkbLYfpAV5Usx3skxNgYeYTRj5UzqtReoS44qo9mtmXCqY45DJ852K5Jv2684Rge`
    twice with the box ticked → task `ready`, page «Gracias…». A new visit shows
    `4AdUnd…2684Rge` and no form. **(R83)** acc then changes the address on the task;
    the task records acc and 12:00, and the chatter keeps the old address.
56. **(R81)** Address checks: Monero — the address of test 55 is valid; the same with
    its last character changed to `f` is invalid; the integrated address
    `4LL9oSLmtpccfufTMvppY6JwXNouMBzSkbLYfpAV5Usx3skxNgYeYTRj5UzqtReoS44qo9mtmXCqY45DJ852K5Jv2bYXZKKQePHES9khPK`
    is valid; a 94-character string is invalid. Tron —
    `TNPeeaaFB7K9cmo4uQpcU32zGK8G1NYqeL` is valid; with its last character changed to
    `M` it is invalid. EVM — `0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed` is valid, its
    all-lowercase form is valid, and with the first `a` after `0x5` upper-cased
    (`0x5AAeb6…`) it is invalid. (Sources of these examples: sources file, section 4.)
57. **(R85)** On T2's task with basis `document_amount` and fake `XMR_DOP` 11,800.00,
    the suggested amount is 0.100000000000 XMR. With basis `crypto_amount` and a partial
    refund of DOP 590.00, it is 0.050000000000 XMR.
58. **(R86, R89, R91)** billing cannot record the send (AccessError). The task form
    shows the Monero help texts of R91. acc records the send: amount 0.1, network id
    `1f` × 32, key `2e` × 32 → task `done`; refund transaction done; after
    post-processing an outgoing payment of DOP 1,180.00 is posted; P1 got «Le enviamos
    su reembolso» containing the network id and the key.
59. **(R87)** A second «Registrar envío» on the same task → «Este reembolso ya se
    registró como enviado.» Another Monero task recorded with network id `1f` × 32 →
    «Esa transacción ya se registró en el reembolso CRF/2026/00001.»; a USDT (Tron) task
    with the same id is accepted. A new refund of T2 while its task is `ready` → «Ya hay
    un reembolso en curso para este pago.»
60. **(R87)** Cancelling the task with the note «Cliente pidió nota de crédito» cancels
    the refund transaction; T2's refundable amount is DOP 1,180.00 again.
61. **(R88)** From test 25's `underpaid` review (Bitcoin), «Devolver lo recibido» → the
    fake recorded `{"refundVariant": "RateThen", "payoutMethods": ["BTC-CHAIN"]}`;
    review `refunding`; no refund transaction exists; a `PayoutUpdated` `Completed` for
    that pull payment closes the review. For an `underpaid` Monero review with 0.15 XMR
    received → a task whose crypto amount is 0.15 and cannot be edited. From test 28's
    `overpaid` review, «Devolver el exceso» sends `"refundVariant": "OverpaidAmount"`.
62. **(R92)** The fake answers the refund POST of T1 with HTTP 422 → a manual task is
    created and the refund transaction's message is «BTCPay no pudo crear el reembolso;
    se creó un reembolso manual.»
63. **(R90)** A task `waiting_address` since 2026-12-01: the cron on 2026-12-04 sends
    one reminder; on 2026-12-11 a second; on 2026-12-31 it creates the activity «El
    cliente no ha indicado dónde devolverle el dinero».

### 15.8 Setup (M2)

64. **(R96, R100)** "With choices", with the fake's defaults and `networkFeeMode`
    `Never`, the connection test shows C1–C12 «Correcto», stores the time 12:00 and the
    user admin; the fake recorded only `GET` calls (no invoice, no refund).
65. **(R96, R97)** The fake raises a connection error for every call → C2 «Error» with a
    message containing `btcpay.ejemplo.test`; C3–C11 «No comprobado».
66. **(R96)** `GET /api/v1/api-keys/current` answers 401 → C3 «La clave de API no es
    válida o fue borrada. Conecte BTCPay de nuevo.»
67. **(R96)** Server info `version` `1.13.7` → C6 Error «Se necesita BTCPay Server 2.0 o
    posterior (tiene 1.13.7).»; with `XMR-CHAIN` `available` false → «Monero: el nodo o
    la billetera de BTCPay no está disponible.»
68. **(R96)** `web.base.url` `http://localhost:8069` → C8 Error.
69. **(R96, R4)** Store methods without `XMR-CHAIN` and server info without it → «El
    complemento de Monero no está instalado en BTCPay.»; the store snapshot is refreshed
    (time 12:00).
70. **(R96, R5)** `BTC_DOP` answered with an error → C10 Error naming `BTC_DOP`.
71. **(R74, R96)** Network fee `never` and the store's `networkFeeMode`
    `MultiplePaymentsOnly` → C11 Error «La tienda cobra comisión de red al cliente, pero
    usted eligió no cobrarla…».
72. **(R97)** After test 64 and a done test-mode transaction of B1, checklist steps 1–7
    are marked and step 8 is not.
73. **(R99)** With Monero linked, the coins tab shows «Monero usa una sola billetera
    para todo el servidor BTCPay…».

### 15.9 Quotations and shop orders (M4, M9)

74. **(R101)** S1's portal form offers the coins of place `quotation`; a transaction for
    S1 is placed `quotation`.
75. **(R102)** With a Bitcoin transaction for S1 `pending`, `S1._has_to_be_paid()` is
    false, the portal page shows «Ya recibimos un pago en cripto para este pedido…», and
    POST `/my/orders/<S1>/transaction` answers «Este pedido tiene un pago en cripto en
    confirmación.» With the transaction in `draft`, both are allowed.
76. **(R103, R58)** Cancelling S1 while its transaction is pending posts the chatter
    text of R103; when INV1 then settles, the transaction is done and a review
    `document_closed` exists.
77. **(R104)** S1 with `prepayment_percent` 0.3: the portal asks DOP 1,770.00; that
    transaction settles → S1 is confirmed; no review.
78. **(R34, R48, R52)** S1's full payment (DOP 5,900.00) ends `Expired`/`PaidPartial`
    with `paidAmount` 2950.00 → S1 stays `sent`; crediting the review creates `T-C1` of
    DOP 2,950.00, done; S1 is still not confirmed; the portal asks DOP 2,950.00.
79. **(R101, M9)** With `website_sale` (M9): a shop order with a website is placed
    `shop`; with Bitcoin Lightning removed from place `shop`, `/shop/payment` does not
    offer it, while S1's portal page still does.

### 15.10 Point of sale (M6)

POS config "Caja 1" in C1 with an online payment method linked to B1, session open; POS
order **PO1** of DOP 590.00 waiting for online payment.

80. **(R110, R117, R119)** `/pos/pay/<PO1>` offers Bitcoin Lightning and USDT (Tron),
    not Bitcoin and not Monero, with the lines of R10; the transaction is placed `pos`.
    A second provider of code `none` linked to the POS method is offered as before.
81. **(R111)** With PO1's transaction `pending`, `/pos/pay/confirmation` contains «Pago
    recibido. Esperando la confirmación de la red…» and reloads every 5 seconds; once
    done it shows Community's success page. **(R114)** If instead the transaction is
    cancelled (INV `Expired`/`None`), the page shows the cancel text of R41 and the till
    popup «El pago en cripto venció sin recibir dinero.»
82. **(R112)** When the transaction becomes `pending`, a bus message
    `ONLINE_PAYMENTS_NOTIFICATION` for "Caja 1" is sent with the pending flag.
83. **(R113)** For a self-order PO2 (`source` `kiosk`, with
    `pos_online_payment_self_order`), the pending transaction is notified as `progress`.
84. **(R115)** The session of PO1 is closed, then the transaction settles → no
    `pos.payment` is added to PO1 and a review `orphan` exists. Same when PO1 was
    deleted.
85. **(R116)** Adding Monero to place `pos` shows «Monero puede tardar más de 10 minutos
    en confirmarse; no es adecuada para cobrar en caja.»

### 15.11 Bookings (M5)

A shop order **W1** with one bookable line (product booking timeout 1 hour) whose
booking was held at 11:30 (expiration 12:30); a provider **D1** in test state.

86. **(R105)** A new provider has `booking_hold_hours` 0; M5's default function returns
    24 for the code `btcpayserver`.
87. **(R106)** A transaction for W1 created at 12:00 → the booking's expiration is
    13:00.
88. **(R107)** With D1's `booking_hold_hours` 24, the transaction becomes `pending` at
    12:10 → expiration 2026-12-02 12:10.
89. **(R108)** The transaction is cancelled → expiration unchanged.
90. **(R109)** With `booking_hold_hours` 0, the booking cron at 13:01 releases the
    booking; the transaction is done at 13:30 → W1 is confirmed, its chatter and an
    activity say «El pago llegó, pero la reserva {reserva} ya se había liberado…».

### 15.12 Contracts paid by link (M7, M8)

Contract template **CT1** monthly with `charge_by_link`; contract **K1** for P1 from
CT1, one line DOP 1,000.00 + ITBIS, next invoice 2026-12-01.

91. **(R120)** Setting both `charge_by_link` and `charge_automatically` on CT1 raises
    «Elija cobrar con el método de pago guardado o enviar un enlace de pago, no ambos.»
92. **(R121, R122)** The scheduled invoicing on 2026-12-01 creates and posts K1's
    invoice (DOP 1,180.00) and queues an attempt `scheduled`; the charge cron sends P1
    «Su factura {número} está lista para pagar» with the invoice PDF and the URL
    returned by `_get_portal_payment_link()`; the attempt is `link_sent`, sent 12:00.
    **(R123)** As U1, that URL opens the invoice's portal page with the pay form.
93. **(R124)** A done transaction linked to that invoice → the attempt is `paid`. In a
    second run, a pending one → `pending`.
94. **(R125)** Unpaid: on 2026-12-04 the partner gets «Recordatorio: su factura {número}
    sigue pendiente de pago»; on 2026-12-08 a second; with a pending transaction on
    2026-12-04, none.
95. **(R126)** Unpaid on 2026-12-16 → attempt `unpaid`, K1 `charge_failing`. With the
    company's stop days 10, the follow-up cron on 2026-12-26 terminates K1 with the
    reason of `contract_payment_token`.
96. **(R127)** K1 on hold → no email; attempt `not_attempted`, reason `on_hold`.
97. **(R128, R129)** «Enviar enlace de pago» on K1 queues an attempt with origin
    `manual`. K1's portal page shows «Forma de pago: enlace con cada factura» and the
    open invoice with «Pagar».
98. **(R130, R131)** K1 has a saved token; switching K1 to `charge_automatically` on
    2026-12-10 keeps the queued link attempt in link mode, and the next scheduled
    invoice (2027-01-01) is charged to the token. Switching back to link mode leaves the
    token on K1.
99. **(R132)** (M8, test-only module with `payment_custom`) A cart with a product of
    template CT1 → `_is_tokenization_required()` is false and the wire-transfer provider
    is offered; with a product of an auto-charged template in the same cart, it is true.
100.  **(R133, R134, R135)** The product page of CT1's product shows «Pagará cada
      periodo con un enlace que le enviaremos por correo.» That checkout, done → a
      contract with `charge_by_link`, its first invoice paid, and no message about a
      missing saved payment method.

### 15.13 Browser tours (HttpCase)

101. **(R10, R40, R41; M1)** As U1, open F1 in the portal, see the four coin options
     with their lines, choose Bitcoin and pay. The fake's `checkoutLink` points to the
     local `/payment/btcpay/return`. The test then sets INV1 `Processing` and sends the
     webhook. The tour reaches F1's page (not a "please wait" page) and sees the pending
     text of R41.
102. **(R40, R41; M9)** As a visitor, buy a product in the shop with Bitcoin Lightning;
     after the pending webhook the tour reaches `/shop/confirmation` with the pending
     text.
103. **(R82; M3)** As P1 with the link of test 54, enter the Monero address twice, tick
     the box, submit, see «Gracias. Le avisaremos cuando enviemos su reembolso.»
104. **(R96, R98; M2)** As admin, open B1, click «Probar conexión», see the twelve rows;
     click «Guía» and see the heading «Qué necesita».
105. **(R132; M8)** As U1, buy a link-paid contract product and pay with wire transfer
     without being asked to save a payment method.

### 15.14 Install

106. Each module installs on a fresh database with only its dependencies, and its tests
     pass there. M1's uninstall hook restores the generic method (test 2).

R19, R93, R94, R95 and R118 state scope or rely on Community behaviour unchanged; they
have no test of their own.

## 16. Data

In our own terms; technical names are suggestions for the implementer, prefixed as the
modules are.

| Model (module)                                | Extends / new                      | What it keeps                                                                                                                                                                                                                                              |
| --------------------------------------------- | ---------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `payment.method` (M1)                         | extends                            | For coins: BTCPay method ids (list), crypto code for rates (`BTC`, `USDT`, `XMR`), network label, refund route (`btcpay`/`manual`), address rule (`monero`, `tron`, `evm`, `liquid`), typical wait text (R10).                                             |
| `payment.provider` (M1, M2, M5)               | extends                            | R21–R25 settings; review responsible; store snapshot (method ids, read at); notice text (M2); connection-test results (check, result, message, time, user) (M2); `booking_hold_hours` (M5, every provider).                                                |
| `payment.btcpay.place` (M1)                   | new                                | Code, name (R13).                                                                                                                                                                                                                                          |
| `payment.btcpay.coin.availability` (M1)       | new                                | Provider, coin, places (many2many), minimum, maximum (company currency), sequence, active. Unique per provider and coin.                                                                                                                                   |
| `payment.btcpay.rate.cache` (M1)              | new                                | Provider, currency pair, rate or error, read at (R5).                                                                                                                                                                                                      |
| `payment.transaction` (M1)                    | extends                            | Place; R45 facts (BTCPay status, additional status, received value, expiration, monitoring end, method id, crypto code, rate, crypto due, crypto paid, network fee, payments as JSON); credited-from review; links to reviews and refund tasks (computed). |
| `payment.btcpay.review` (M1)                  | new, `mail.thread`, activities     | R51.                                                                                                                                                                                                                                                       |
| `payment.btcpay.delivery` (M1)                | new                                | R62.                                                                                                                                                                                                                                                       |
| `payment.btcpay.audit` (M1)                   | new                                | R68.                                                                                                                                                                                                                                                       |
| `payment.btcpay.policy.choice` (M2)           | new                                | R76.                                                                                                                                                                                                                                                       |
| `payment.btcpay.refund.task` (M3)             | new, `mail.thread`, `portal.mixin` | R84; unique network transaction id per coin; one task per refund transaction; one open task per review.                                                                                                                                                    |
| `contract.template`, `contract.contract` (M7) | extends                            | `charge_by_link`.                                                                                                                                                                                                                                          |
| `res.company` (M7)                            | extends                            | Two reminder days (3, 7) and the unpaid days (15), with settings fields.                                                                                                                                                                                   |
| `contract.charge.attempt` (M7)                | extends                            | Outcomes `link_sent`, `unpaid`; the two reminders' sent flags.                                                                                                                                                                                             |

Crons (our design): store snapshot, hourly (M1); stuck pending payments R55, daily (M1);
delivery-log cleanup, daily (M1); refund reminders R90, daily (M3); link reminders and
unpaid check R125–R126 run inside `contract_payment_token`'s daily follow-up (M7).

Mail templates (Spanish, our words): «Pago confirmado» (R43), «Estamos revisando su
pago» (R57), «Reclame su reembolso» (R80), «Indíquenos dónde devolverle su dinero»
(R80), recordatorio de dirección (R90), «Le enviamos su reembolso» (R86), «Su factura
{número} está lista para pagar» (R122), «Recordatorio: su factura {número} sigue
pendiente de pago» (R125).

Menus: Facturación › Clientes › «Revisiones de pagos en cripto» and «Reembolsos en
cripto»; Ajustes › «Pagos con cripto» › «Decisiones legales y fiscales».

## 17. Out of scope

- Holding event seats, stock or other resources while a payment confirms (only shop
  bookings, M5). A sold-out event ends as a `document_closed` review.
- Choosing coins per customer or per document (R19).
- Showing a crypto amount on Odoo's own pages: BTCPay's checkout page shows it.
- Saved crypto payment methods and automatic pulls: they do not exist in BTCPay.
- Booking crypto holdings, conversion, gains and losses, and the tax value of crypto
  received: the parallel accounting spec (section 2.3).
- Sending USDT or Monero refunds automatically: BTCPay's wallets for them cannot send.
- BTCPay's own point of sale, payment requests and crowdfunding apps.
- A second person approving refunds before they are sent.
- USDT over Lightning (Taproot Assets): no BTCPay plugin was found on 2026-12-31.
- BTCPay Server versions before 2.0.
- The e-CF payment-form code (`FormaPago`) for crypto: `l10n_do_ecf` does not emit
  `TablaFormasPago` yet (question Q10).

## 18. Integrations

BTCPay Server Greenfield API v1, as published in the OpenAPI files of
github.com/btcpayserver/btcpayserver (master `564add3`, identical to tag v2.5.1 for the
files used) and at https://docs.btcpayserver.org/API/Greenfield/v1/. Calls used by our
modules, beyond the base's (permission in brackets; all are within the six permissions
the base requests):

| Call                                                            | Used by      | Permission                                      |
| --------------------------------------------------------------- | ------------ | ----------------------------------------------- |
| `GET /api/v1/stores/{storeId}/payment-methods?onlyEnabled=true` | R4, C9       | `btcpay.store.canviewstoresettings`             |
| `GET /api/v1/stores/{storeId}/rates?currencyPair=…`             | R5, R85, C10 | `btcpay.store.canviewstoresettings`             |
| `GET /api/v1/invoices/{invoiceId}/payment-methods`              | R45, R50     | `btcpay.store.canviewinvoices`                  |
| `POST /api/v1/invoices/{invoiceId}/refund`                      | R80, R88     | `btcpay.store.cancreatenonapprovedpullpayments` |
| `GET /api/v1/stores/{storeId}`                                  | C5, C11      | `btcpay.store.canviewstoresettings`             |
| `GET /api/v1/server/info`                                       | C6           | any valid key                                   |
| `GET /api/v1/health`                                            | C2           | none                                            |
| `GET /api/v1/stores/{storeId}/webhooks/{webhookId}`             | C7           | `btcpay.store.webhooks.canmodifywebhooks`       |

Store-scoped invoice paths (`/api/v1/stores/{storeId}/invoices/{invoiceId}…`) remain
valid in BTCPay 2.x as legacy routes; the implementer may use either.

Plugins: Tether USDt (github.com/btcpayserver-tether/BTCPayServer.Plugins.USDt) and
Monero (github.com/btcpay-monero/btcpayserver-monero-plugin), both MIT; nothing of
theirs is installed in Odoo, only their method ids are used.

## Open questions

The questions, each with the default this spec uses so implementation can start, are in
`.fleet/questions.md` (posted on issue #216):

- **Q1** licence of the BTCPay-dependent modules and the `licences.md` row for GPL-3:
  default GPL-3, row added by the port issue.
- **Q2** a settlement marked by hand in BTCPay never confirms by itself (R37): default
  yes.
- **Q3** late full payments: default `review` (R24).
- **Q4** USDT on BNB Smart Chain shipped archived: default yes.
- **Q5** USDT on Liquid offered: default yes (shipped active, not linked by default).
- **Q6** bookings held 24 hours for BTCPay providers (R105): default yes.
- **Q7** a checkout older than 24 hours refused (R70): default yes.
- **Q8** test-only companion modules for tests that need non-dependencies (15): default
  yes.
- **Q9** place detection kept in M1, not shared with Binance Pay yet: default yes.
- **Q10** e-CF `FormaPago` code for crypto, once `l10n_do_ecf` emits it: default a new
  policy choice between 8 «Otras formas de pago» and 6 «Permuta», specified then.
- **Q11** the FATF statement that merchants are not virtual-asset providers was read
  only in a secondary source: default not shown as a source in R71.
- **Q12** shop place in a ninth small module `website_sale_payment_btcpay` (M9): default
  yes.
