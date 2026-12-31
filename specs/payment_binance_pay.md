---
module:
  payment_binance_merchant, payment_binance_merchant_places_test,
  l10n_do_payment_binance_merchant
status: ready
spec_session: cc91b2f0-6a90-406d-a5cf-9d8f9cafb434
date: 2026-12-31
---

# Binance Pay as an online payment provider for businesses with a Binance merchant account

## Purpose

Some businesses already sell to customers who hold crypto in Binance, and they already
have a Binance Pay merchant account. They want those customers to pay a web shop order,
a quotation, an invoice, a payment link, an event ticket, a donation or a point-of-sale
order with Binance Pay. The payment should be confirmed in the suite the same way a card
payment is, and refunded from the suite too.

This spec adds Binance Pay to Community 19.0's `payment` framework as a **redirect
provider**. It is a module of our own: no code is copied from any other Binance Pay
module. It covers Binance's merchant API (orders, checkout, signatures, webhooks, query,
close, refunds), the places that take online payments, currencies (including DOP), who
can use Binance, and the states of a payment.

Users are:

- the **administrator**, who connects the merchant account and makes the setup
  decisions;
- the **accountant**, who reviews payments and issues refunds;
- the **customer**, who pays from a Binance account (app, QR code or web).

The spec file keeps the name the issue gave it (`payment_binance_pay.md`). The module is
called `payment_binance_merchant`, because a proprietary module on the Odoo app store
already uses the technical name `payment_binance_pay` for 19.0 (see the sources file,
§5). Q1 asks the maintainer to confirm.

## Terms

| Term                 | Meaning here                                                                                                                                                    |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Binance order        | What Binance's Create Order call makes. It has Binance's id (`prepayId`) and our id (`merchantTradeNo`).                                                        |
| Trade number         | The `merchantTradeNo` we send: letters and digits only, at most 32 characters (R30).                                                                            |
| Document currency    | The currency of the document being paid (sale order, invoice, POS order, payment link). The Odoo transaction is always in this currency.                        |
| Order currency       | The crypto currency the Binance order is held in (`currency` in Binance's answers), for example USDT. Binance credits the merchant in this currency.            |
| Binance-priced order | An order sent with `fiatAmount` and `fiatCurrency`. Binance converts the price to USDT or USDC at its own market rate (R22).                                    |
| Crypto-priced order  | An order sent with `orderAmount` and `currency`, where the amount is already in a crypto currency (R22, R23).                                                   |
| Webhook              | A signed POST that Binance sends to our server when an order or a refund reaches a final state.                                                                 |
| Platform certificate | The RSA public key Binance uses to sign webhooks. There is an old one (being retired) and a new one (R52).                                                      |
| Setup decision       | A choice the business makes at setup on a question that the law or Binance's rules leave open. It records the option, its sources, who chose it and when (R15). |
| Eligibility notice   | The text and data shown at setup about who may use Binance: Binance's list of prohibited countries with its date, and the merchant requirements (R10).          |
| Fake Binance         | The test double used in automated tests: it answers like Binance's published API, and signs webhooks with a key made at test time. Tests never call Binance.    |
| (our design)         | A behaviour that no allowed source fixes. We chose it.                                                                                                          |

## Assumptions about related work

These specs and ports are being written or built at the same time. This spec does not
depend on any of them being finished. It assumes:

- **A1. BTCPay Server provider port (`payment_btcpayserver`).** It is a separate
  provider with its own code. Both can be installed together. Nothing is shared.
- **A2. Crypto coins and places to pay with BTCPay.** That spec may add crypto
  currencies (for example `USDT`, `BTC`) as `res.currency` records with 8 decimals. This
  module never creates crypto currencies. If such a currency exists and is active, R22
  and R23 use it. The list of places in R100 is the same list that spec uses for BTCPay.
  If the two lists differ, the later spec should align with the earlier merged one.
- **A3. "Charge" action on opportunities, quotations and contacts.** It reaches this
  provider only through the standard flows: a payment link (`payment.link.wizard` and
  `/payment/pay`) or the portal pages of documents. It may show the QR code and app link
  of a pending Binance order, using the fields in "Data" and the payment page of R80.
- **A4. Holding or converting received crypto, and its accounting.** That spec decides
  the journal this provider posts to, its currency, how the commission is booked, and
  whether received crypto is converted (Binance's Convert API, see "Integrations", is
  only available to merchants on Binance's allow-list). Until it lands, the standard
  Community behaviour applies: the payment is posted in the document currency to the
  provider's journal. This module stores the crypto facts the other spec needs (order
  currency, crypto amount, commission, the coins the customer paid with, and the implied
  rate). **Constraint for A4:** the provider's journal must have no currency or the
  company currency. Otherwise `pos_online_payment` refuses the provider
  (`pos_online_payment/models/pos_payment_method.py:43-55`).
- **A5. The Binance Pay spec** is this document.

## Behaviour

Requirements are grouped by implementation step (see "Steps and parallel work"). Each
requirement names its step: **S1** core provider, **S2** refunds, **S3** own payment
page, **S4** places tests, **S5** Dominican setup.

### A. Provider record and credentials (S1)

- **R1.** Installing `payment_binance_merchant` adds a payment provider with code
  `binance_merchant` and the name "Binance Pay". Community 19.0 ships no provider card
  for Binance, so the module creates the full `payment.provider` record, plus one
  payment method with code `binance_merchant`, named "Binance Pay". Uninstalling resets
  the provider in the standard way (`reset_payment_provider`). The provider's and
  method's images are our own, made for this module and listed in `ATTRIBUTION.md`. They
  are not Binance's logo (our design).
- **R2.** The provider form has a "Binance Pay" credentials group:
  - API key (sent as the `BinancePay-Certificate-SN` header);
  - secret key, shown as a password field.

  Both are required when the state is enabled or test, are readable only by system
  administrators, and are not copied when the provider is duplicated. Their values never
  appear in logs: the module adds both, and the `BinancePay-Signature` header, to the
  payment logger's sensitive keys.

- **R3.** The provider has a **trade-number prefix**: 1 to 6 letters or digits. It
  defaults to the first 4 characters of the database's `database.uuid` with hyphens
  removed, in upper case. Two databases that share one merchant account (production and
  a copy, say) therefore send different trade numbers (our design). Any other value is
  refused with a Spanish message (strings table, M1).
- **R4.** The provider has an **API URL**, `https://bpay.binanceapi.com` by default. It
  is shown only in developer mode and must start with `https://` (our design). Binance
  publishes no sandbox (Appendix A.10), so the test state uses the same API and real
  money moves. The provider form says so in test state (M23).
- **R5.** A **"Probar conexión"** button sends a signed Query New Certificate request
  (`POST /binancepay/openapi/certificates-new`, body `{}`, our design). It reports one
  of these, using the codes in Appendix A.6:
  - success: how many certificates came back, and whether Binance has enabled the new
    certificate (the list is not empty);
  - `400002`: the secret key is wrong;
  - `400004`: the API key is wrong, or the key has an IP restriction that excludes this
    server, whose outgoing address the message cannot know;
  - `400003`: the server clock is off. Binance accepts a request only within 1 second of
    its own time. The message shows the server's UTC time;
  - a network error or timeout: Binance could not be reached.

  A successful test also refreshes the certificate store (R53).

- **R6.** The provider supports neither saving payment methods, nor manual capture, nor
  express checkout. In S1 it supports no refunds (`none`); S2 changes that to full and
  partial (`partial`). So it never appears where the base framework requires saving a
  payment method (R101).
- **R7.** On install, the payment method `binance_merchant` is linked to the provider
  and is enabled when the provider leaves the disabled state
  (`_get_default_payment_method_codes`).
- **R8.** A neutralized database (`data/neutralize.sql`) clears both keys and the
  certificate store. Community's own neutralization disables the provider unless it is
  in test.

### B. Who can use Binance: eligibility notice (S1)

- **R10.** The provider form shows an **eligibility notice** whenever the provider is
  not disabled. It is built from data the administrator can edit, installed with these
  values:
  - **Prohibited list.** Binance's list of prohibited countries, dated **5 January
    2026** and checked on 31 December 2026, with the link
    `https://www.binance.com/en/legal/list-of-prohibited-countries`. It has three
    categories:
    - (i) located in, incorporated in, resident of, citizen of, or operating in: United
      States;
    - (ii) located, incorporated or resident: Canada, Netherlands;
    - (iii) located, incorporated or resident: Cuba, North Korea, Iran, Crimea, and the
      so-called Donetsk and Luhansk People's Republics.

    The data holds the countries that exist as `res.country` (US, CA, NL, CU, KP, IR),
    the regions as text, the list date, the date it was checked, the link, and the
    address of the PDF read for this spec (sources file §3).

  - **Merchant requirements** (Binance's merchant application page, updated 17 December
    2025). These are:
    - a Binance entity account;
    - an approved merchant application as a direct merchant;
    - entity (KYB) verification;
    - the Binance Pay agreement signed in Binance's merchant portal;
    - one merchant account per person.

    Applications that do not meet regulatory requirements are rejected. The page also
    states restrictions on unauthorised stablecoins for EEA users.

  - **API keys.** They are made in the merchant portal under Developers → API → API
    Keys. The secret must be saved when it is shown, because the portal only shows it
    masked afterwards. A refund needs the key to have the refund (payment processing)
    permission (FAQ, code `400606`).

  The notice states that Binance may change the list without notice, and that Binance,
  not this module, decides who may pay or be paid.

- **R11.** If the company's country is one of the countries in the stored list, the
  notice adds a warning naming the country and the list date (strings table, M2). It is
  a warning only: nothing is blocked (our design, as the issue asks).
- **R12.** The provider cannot be moved to **enabled** until an administrator records
  the **eligibility acknowledgement** (setup decision `binance_eligibility`, R15). This
  says that the business holds an approved Binance merchant account and has read the
  notice. The test state does not need it. When the stored list date changes, the
  acknowledgement is asked for again before the next move to enabled. A provider already
  enabled stays enabled and shows a banner (M3) (our design).
- **R13.** A button, **"Excluir países de la lista"**, fills the provider's available
  countries with every `res.country` except those on the stored list. It is optional and
  never runs by itself. The administrator can edit the result. Each use is recorded as a
  setup decision `binance_country_filter` with the option `applied` (our design).
- **R14.** Apart from R13, customer-country filtering is Community's own: the provider's
  available countries.

### C. Setup decisions (S1, used by S5)

- **R15.** The module adds a **setup decision** record. Its fields are:
  - provider and company;
  - topic key;
  - chosen option key and option label;
  - the option's sources (text with URLs);
  - the user who chose it, and when;
  - whether a later decision replaced it.

  Decisions cannot be edited or deleted by anyone, administrators included. Choosing
  again creates a new record and marks the earlier one replaced. The provider form lists
  them in a "Decisiones" tab, newest first (our design).

- **R16.** A decision is made through a small form. It lists every option of the topic
  with its sources, and no option is preselected. Topics are declared in code as a key,
  a Spanish title, and options (key, label, sources). S1 declares:
  - `binance_eligibility`, with the single option `confirmed`;
  - `binance_country_filter`, with the single option `applied`.

  S5 adds the Dominican topic (R110). The same mechanism is meant for other providers
  later, but they are out of scope here.

### D. Currencies (S1)

- **R20.** The provider's supported currencies (`_get_supported_currencies`) are the
  `res.currency` records whose code is in either of two lists:
  - **Binance's fiat list.** This is a snapshot of Binance's public fiat currency list,
    taken 31 December 2026 (Appendix A.9), plus any codes in the provider field "Monedas
    fiat adicionales". That field is a comma-separated list of upper-case ISO codes. It
    lets the business add a currency that Binance adds later without a code change (our
    design).
  - **Crypto order currencies.** These come from the provider field "Criptomonedas del
    pedido", default `USDT,USDC,BNB,BTC` (the codes Binance's Create Order page names).

  As in Community, the computed available currencies stay editable, so the business can
  narrow them. A currency that Binance drops is handled by narrowing that list, or by
  the error in R33.

- **R21.** **DOP.** DOP is on Binance's fiat list (snapshot 31 December 2026). A DOP
  document can therefore be paid. Binance converts the DOP price to the order currency
  at its own market rate (R22). DOP is inactive in a fresh Community database
  (`base/data/res_currency_data.xml:831-840`). Like any currency, it must be active
  before a payment link in DOP works (`payment/controllers/portal.py:106-109`).
- **R22.** **Pricing mode**, a provider field with two values:
  - **"Binance convierte la moneda del documento"** (`binance`, the default). The order
    is sent with `fiatAmount` (the document amount, at the document currency's decimals)
    and `fiatCurrency` (the document currency's code). Binance sets the order currency
    to USDT, or to USDC if USDT is not available on the merchant account, and converts
    at its market rate. The business does not choose the rate. The resulting `currency`
    and `totalFee` are stored (R33).
  - **"Convertir aquí a una criptomoneda"** (`local_rate`). The business picks a crypto
    `res.currency` (required in this mode; it must be one of the "Criptomonedas del
    pedido"). The document amount is converted with the suite's own rate for that
    currency on the transaction date. It is rounded half-up to 8 decimals and sent as
    `orderAmount` with `currency`. The business's own rate applies, and Binance does no
    price conversion. This mode needs A2's crypto currency and a rate for it. Without
    them, creating the order fails with message M10 and the transaction goes to error.

  This is the conversion choice that Binance's API leaves to the merchant (the "on
  Binance or in Odoo" choice). What happens after money is received (holding, or
  converting to another coin) is A4's spec.

- **R23.** A document whose currency is itself a crypto order currency (for example a
  USDT invoice, possible only with A2) is always sent with `orderAmount` and `currency`
  equal to the document's, whatever the pricing mode.
- **R24.** **Coins the customer may pay with.** The provider field "Monedas de pago
  permitidas" is a comma-separated list of upper-case codes, or empty. When it is set,
  it is sent as `supportPayCurrency`. When it is empty, nothing is sent and Binance
  allows every coin it supports. The field must match `^[A-Z0-9]+(,[A-Z0-9]+)*$` and
  hold at most 1024 characters (M4). When the customer pays in a coin other than the
  order currency, Binance converts. Its `paymentInstructions` (coin, amount, price) are
  stored on the transaction (R61).
- **R25.** The settlement currency is the order currency that Binance returns. It is
  shown on the transaction. Nothing in Binance's public API lets a merchant change the
  settlement currency for an order, apart from choosing `currency` itself (R22, R23).
  Converting the balance afterwards is out of scope (A4).

### E. Paying: creating the Binance order (S1)

- **R30.** **Trade number.** Take the transaction reference and remove every character
  that is not an ASCII letter or digit. Truncate the result to
  `32 − len(prefix) − 1 − len(str(transaction id))` characters. The trade number is the
  prefix, then the truncated reference, then the letter `Z`, then the transaction's
  database id. For example: prefix `OES1`, reference `S00042`, id 17 gives
  `OES1S00042Z17`. The value is stored on the transaction and is unique per provider (a
  database constraint). Because the id after the last `Z` is digits only, two
  transactions never produce the same trade number (our design).
- **R31.** When the customer confirms payment with Binance Pay, the module sends Create
  Order v3 (`POST /binancepay/openapi/v3/order`) with these fields, in this order (our
  design for every value; Binance's rules are in Appendix A.3):

  | Field                                                        | Value                                                                                                                                                                                                                                                                                                                         |
  | ------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `env.terminalType`                                           | `WEB`. The hosted page adapts to the device, so no other value is needed.                                                                                                                                                                                                                                                     |
  | `merchantTradeNo`                                            | R30                                                                                                                                                                                                                                                                                                                           |
  | `fiatAmount` + `fiatCurrency`, or `orderAmount` + `currency` | R22, R23                                                                                                                                                                                                                                                                                                                      |
  | `description`                                                | `<company name>: <transaction reference>`, cleaned (below), at most 256 characters                                                                                                                                                                                                                                            |
  | `goodsDetails`                                               | One element: `goodsType` from the provider field "Tipo de bienes" (`01` physical, default; `02` digital); `goodsCategory` from "Categoría de bienes" (default `Z000`); `referenceGoodsId` = the transaction reference, cleaned; `goodsName` = `Pedido <reference>` (`Pago <reference>` when no sale order is linked), cleaned |
  | `supportPayCurrency`                                         | R24, only if set                                                                                                                                                                                                                                                                                                              |
  | `returnUrl`, `cancelUrl`                                     | Both `<base URL>/payment/binance_merchant/return?ref=<trade number>`. Binance allows only one query parameter, and the total must be at most 256 characters.                                                                                                                                                                  |
  | `passThroughInfo`                                            | the transaction reference, at most 512 characters                                                                                                                                                                                                                                                                             |
  | `webhookUrl`                                                 | `<base URL>/payment/binance_merchant/webhook`. Sending it per order means the business does not have to set a webhook URL in Binance's portal. At most 256 characters.                                                                                                                                                        |

  To **clean** a text, remove `\`, `"`, control characters and every character outside
  the Basic Multilingual Plane (emoji). Binance forbids these in `goodsName`. The module
  then truncates to the field's limit. No buyer or shipping data is sent: Binance does
  not require it, so none is shared (our design).

  `orderExpireTime` is **not** sent, so Binance's default of 1 hour applies. The public
  page does not say whether the field is a duration or an absolute time (Q2). The real
  expiry is taken from the answer's `expireTime`.

- **R32.** **Serialising and signing.** The body is serialised once, as compact JSON (no
  spaces) and UTF-8 without escaping non-ASCII characters. Amounts are written as JSON
  numbers with exactly the decimals used (the document currency's decimals for
  `fiatAmount`, 8 for crypto). The headers are:
  - `Content-Type: application/json`;
  - `BinancePay-Timestamp`: current Unix time in milliseconds;
  - `BinancePay-Nonce`: 32 random ASCII letters `a–zA–Z` from a cryptographic random
    source;
  - `BinancePay-Certificate-SN`: the API key;
  - `BinancePay-Signature`: upper-case hex HMAC-SHA512, keyed with the secret key, over
    `timestamp + "\n" + nonce + "\n" + body + "\n"`.

  The bytes signed are exactly the bytes sent. Every call in this spec is signed this
  way (Appendix A.2, vectors in Appendix B).

- **R33.** **Answer.** If the HTTP status is 200, `status` is `SUCCESS` and `code` is
  `000000`, the module stores these from `data` on the transaction:
  - `prepayId`, as the transaction's provider reference;
  - `checkoutUrl`, `qrContent`, `qrcodeLink`, `deeplink`, `universalUrl`;
  - `expireTime` (milliseconds, stored as a UTC datetime);
  - `currency` and `totalFee`, stored as the order currency and the order amount, a
    decimal with 8 places;
  - `fiatCurrency` and `fiatAmount`, when present.

  The transaction then goes to **pending** with message M5. Any other answer moves the
  transaction to **error**:
  - a known `code` gets its Spanish message from Appendix A.6;
  - an unknown code gets M6 with the code and Binance's `errorMessage`;
  - a network error or timeout gets M7.

  The customer sees the message on the payment form (the base class adds the state to
  the processing values). Every call is logged with the secrets masked.

- **R34.** **Redirect.** The redirect form is an HTML form with method GET whose action
  is `checkoutUrl`. If `checkoutUrl` has a query string, each of its parameters becomes
  a hidden input, because a GET form drops the action's query string (our design). With
  S3's "own page" setting, the form goes to the page of R80 instead.
- **R35.** **One open Binance order per document.** Before creating a Binance order, the
  module looks for earlier transactions of the same provider. They must be pending, have
  a provider reference, and pay the same sale orders, invoices or POS order. For each
  one it sends Close Order (`POST /binancepay/openapi/order/close`, body
  `{"merchantTradeNo": …}`).
  - `SUCCESS` with `data` true: the earlier transaction stays pending until the
    `PAY_CLOSED` webhook or a query moves it to cancelled.
  - Code `400204` (a payment is already under way): the new transaction goes to error
    with message M8, and no new order is created.
  - `400202` (order not found) or any other failure: the module logs it and goes on.

  This avoids two open orders that could both be paid (our design). A transaction with
  no linked document (a free-amount payment link) is not checked.

### F. Return from Binance (S1)

- **R40.** Binance sends the customer, after paying or giving up, to
  `GET /payment/binance_merchant/return?ref=<trade number>`. The route is public and
  CSRF-free. It finds the transaction by trade number.
  - If the transaction is pending, the module queries the order (R62) and processes the
    result as it would a webhook (§H). It skips the query if the last one for this
    transaction was less than 10 seconds ago.
  - It then redirects to `/payment/status`, which Community polls until the state is
    final.
  - An unknown `ref` redirects to `/payment/status` too, and says nothing about whether
    the reference exists.

  Binance's return URL carries no status, so the query is the only check here (our
  design).

### G. Webhooks (S1)

- **R50.** Route: `POST /payment/binance_merchant/webhook`, type `http`,
  `auth='public'`, `csrf=False`. It reads the **raw body bytes** and checks the
  signature before it parses any JSON.
- **R51.** Header names are matched case-insensitively. The module reads:
  - `BinancePay-Timestamp`, `BinancePay-Nonce`;
  - `BinancePay-Signature`, `BinancePay-Certificate-SN` (old);
  - `BinancePay-Signature-New`, `BinancePay-Certificate-SN-New` (new).
- **R52.** **Choosing the signature.**
  - If `BinancePay-Signature-New` and `BinancePay-Certificate-SN-New` are present, the
    module verifies the new signature with the new certificate whose `certSerial` equals
    the header. If that fails, the webhook is **rejected**. There is no fall-back to the
    old signature (Binance's rule).
  - If the new headers are absent and the store already holds new certificates, Binance
    has enabled them, so the webhook is rejected (our design: once they are on, only
    they count).
  - Otherwise the module verifies the old `BinancePay-Signature` with the old
    certificate (Query Certificate, `POST /binancepay/openapi/certificates`,
    deprecated).
  - Verification is RSA PKCS#1 v1.5 with SHA-256, over the bytes
    `timestamp + "\n" + nonce + "\n" + raw body + "\n"`, with the signature
    Base64-decoded.
- **R53.** **Certificate store.** Each provider keeps a store: a map from serial to PEM
  for the new certificates, the same for the old ones, and the time of the last refresh.
  - To find a key, the module looks in the stores of every enabled or test
    `binance_merchant` provider, because platform certificates are the same for all
    merchants.
  - **Unknown serial.** If the last refresh was less than 60 seconds ago, the webhook is
    rejected with no API call. Otherwise the module refreshes once, through the first
    such provider by sequence, and looks again.
  - A daily scheduled action, "Actualizar certificados de Binance", refreshes every
    store.
  - A webhook never makes more than one refresh.
  - Keys are never hard-coded, and serials are never matched by position in a list
    (Binance's rules).
  - An answer whose `data` is a single object rather than a list is accepted as a list
    of one (our design, because the old API's answer shape is not shown).
- **R54.** The module does not reject a webhook for its age. Binance retries a failed
  webhook up to 6 times, and the public pages do not say whether a retry carries a new
  timestamp. A replayed genuine webhook changes nothing, because processing is
  idempotent (§H) (our design).
- **R55.** **Answer to Binance.** The answer is always HTTP 200 with
  `Content-Type: application/json`.
  - `{"returnCode":"SUCCESS","returnMessage":null}` when the webhook was processed, was
    already processed, or names an order this database does not know. An unknown order
    is logged at warning level and changes nothing.
  - `{"returnCode":"FAIL","returnMessage":"<reason>"}` when the signature is invalid or
    cannot be checked, the body is not JSON, or a temporary error happened (for example
    a database lock), so that Binance retries.

  Binance documents that it retries on `FAIL` (our design, Q3).

- **R56.** **Parsing.** The body is a JSON object.
  - Its `data` member is a JSON **string** that is parsed again. An object is accepted
    too.
  - Decimals are parsed as exact decimals, never as binary floats.
  - The prepay id is read from `bizIdStr`; `bizId` is used only if `bizIdStr` is
    missing. `bizId` can exceed 64 bits.
  - In refund webhooks, `refundInfo` is accepted as an object or a JSON string.
  - Unknown members are ignored.
- **R57.** **Matching.**
  - `bizType` `PAY`: match on `data.merchantTradeNo` and provider code. If the stored
    provider reference differs from `bizIdStr`, nothing changes, the mismatch is logged,
    and the answer is `SUCCESS`.
  - `bizType` `PAY_REFUND`: see R75.

  `_process` is called only on a transaction that was found. With
  `pos_online_payment_self_order` installed, `_process` on an empty recordset raises an
  error (`pos_online_payment_self_order/models/payment_transaction.py:21-33`).

### H. Payment states (S1)

- **R60.** **Status mapping.** Every source of status (webhook, query from the return
  route, scheduled query, manual query) goes through one function. "Done", "Cancelled"
  and "Error" are the Community states `done`, `cancel` and `error`.

  | Binance says                                          | Transaction becomes          | Message |
  | ----------------------------------------------------- | ---------------------------- | ------- |
  | webhook `PAY_SUCCESS`; query `PAID`                   | done, after the check in R61 | —       |
  | query `REFUNDING`, `REFUNDED`, `FULL_REFUNDED`        | done, if not already (R61)   | —       |
  | webhook `PAY_CLOSED`; query `CANCELED`                | cancelled                    | M11     |
  | query `EXPIRED`                                       | cancelled                    | M12     |
  | query `ERROR`; webhook `PAY_FAIL` (direct debit only) | error                        | M13     |
  | query `INITIAL`, `PENDING`                            | stays pending                | —       |
  | anything else                                         | unchanged; logged            | —       |

- **R61.** **Amount and currency check** before a transaction goes to done. The
  notification's `totalFee` and `currency` (or the query's `orderAmount` and `currency`)
  must equal the order amount and order currency stored in R33, compared as decimals to
  8 places.
  - For a crypto-priced document (R23), the order amount must also equal the transaction
    amount.
  - If either differs, the transaction goes to **error** with M14 (expected and received
    values), and the documents are not marked paid. The money is in the merchant's
    Binance balance, so the business acts on it by hand.

  When the check passes, the module stores:
  - `transactionId`, `transactTime` and `commission`;
  - `payMethod`;
  - `paymentInstructions` as a list of (coin, amount, price) lines;
  - the **implied rate**, defined as document amount ÷ order amount, rounded half-up to
    8 decimals, for Binance-priced orders.

  (In the code, `_extract_amount_data` returns `None` for this provider, and the check
  is done in `_apply_updates`. The base check compares with the transaction's own
  currency, which is not the order currency.)

- **R62.** **Query** uses Query Order v2 (`POST /binancepay/openapi/v2/order/query`,
  body `{"merchantTradeNo": <trade number>}`). The module stores the time of the last
  query and its outcome (Binance status, or the error text).
- **R63.** **Duplicates.** If a transaction is already done with the same prepay id, a
  second `PAY_SUCCESS` (or `PAID`) changes nothing. Likewise, a second `PAY_CLOSED` on a
  cancelled transaction changes nothing. Both are answered `SUCCESS`.
- **R64.** **Out of order.**
  - A `PAY_CLOSED` or `CANCELED` arriving for a transaction that is already done changes
    nothing. It is logged, and the answer is `SUCCESS`.
  - A `PAY_SUCCESS` for a **cancelled** transaction is first confirmed by a query. If
    the query also says `PAID` (or a refund status) and R61 passes, the transaction goes
    to done anyway (`_set_done` with `extra_allowed_states=('cancel',)`), because money
    was received. It gets message M15, which warns of a possible double payment, and a
    note is posted on each linked document. If the query says anything else, nothing
    changes (our design, Q4).
  - Error → done is allowed by Community (a late success) and needs nothing extra.
- **R65.** **Scheduled query.** "Consultar pedidos pendientes de Binance" runs every 10
  minutes (our design). It takes `binance_merchant` transactions that:
  - are pending;
  - have a provider reference;
  - were created more than 2 minutes ago;
  - were last queried more than 5 minutes ago.

  It processes at most 100 per run, oldest first, and commits after each one. HTTP 429
  or 5xx stops the run, which carries on at the next one.
  - A transaction whose `expireTime` passed more than 25 hours ago is queried at most
    once a day.
  - Seven days after `expireTime` with no final status, it goes to **error** with M16
    (our design).

  Binance's pages give no rate limit. These figures keep the load low (our design).

- **R66.** **Buttons** on a Binance transaction, for accountants and administrators:
  - "Consultar en Binance" runs R62 now;
  - "Cerrar en Binance" sends Close Order and shows the answer.

  The final state then comes from the webhook or the next query.

### I. Refunds (S2)

- **R70.** In S2 the provider's refund support becomes **full and partial** (`partial`).
  Refunds use Community's standard flow: the "Refund" button on the payment creates a
  child transaction with operation `refund` and a negative amount in the document
  currency.
- **R71.** `_send_refund_request` sends Refund (`POST /binancepay/openapi/order/refund`)
  with these fields:
  - `refundRequestId`: prefix + `R` + child transaction id, at most 64 characters,
    stored on the child;
  - `prepayId`: the source transaction's provider reference;
  - `refundAmount`: in the **order currency**;
  - `refundReason`: `Reembolso <child reference>`, cleaned, at most 256 characters;
  - `webhookUrl`.

  The refund amount is worked out as follows:
  - **Full refund** (the child amount equals what is left to refund): the stored order
    amount minus the total already refunded on Binance (the last `refundedAmount` known,
    or else the sum of the done refund children's crypto amounts).
  - **Partial refund:** order amount × child amount ÷ document amount, rounded **down**
    to 8 decimals. This keeps the share the business chose; for a Binance-priced order
    it uses the original implied rate, not today's (our design). For example:
    19.18699187 USDT × 295.00 ÷ 1180.00 = 4.79674796.

  The crypto amount is stored on the child.

- **R72.** **Refund answer.** If `status` is `SUCCESS`, the module stores `refundId`,
  `refundedAmount`, `refundCommission` and `remainingAttempts`, then uses
  `refundStatus`:
  - `REFUNDED` or `REFUND_SUCCESS`: the child goes to done;
  - `INITIAL`, `PENDING` or `REFUND_PENDING`: the child goes to pending;
  - `CANCELLED` or `REFUND_FAIL`: the child goes to error with M17.

  `duplicateRequest = "Y"` is treated like the first answer.

  If `status` is `FAIL`, the child goes to error with the code's message (Appendix A.6,
  `400601`–`400612`).

- **R73.** **Attempts.** Binance allows at most 10 refunds per order. When
  `remainingAttempts` is 1, Binance refunds everything left, whatever amount is asked.
  - When the source transaction's stored `remainingAttempts` is 1, the module refuses a
    partial refund with M18. A full refund is still allowed.
  - When it is 0, every refund is refused with M19.

  Until the first refund answer arrives, the remaining attempts are unknown and no check
  applies.

- **R74.** The refund amount the customer receives is in the order currency. Binance's
  pages say a refund is made in the settlement crypto. The suite records the refund in
  the document currency (the child transaction's amount). The crypto figures are on the
  child for A4.
- **R75.** **Refund webhooks** (`bizType` `PAY_REFUND`) are matched by
  `refundInfo.refundRequestId` to a child transaction.
  - `REFUND_SUCCESS`: the child goes to done, after checking that `refundAmount` equals
    the stored crypto amount. If it differs, the child goes to error with M14.
  - `REFUND_REJECTED`: the child goes to error with M17.

  Duplicates and out-of-order webhooks follow R63 and R64. An unknown `refundRequestId`
  (a refund made in Binance's portal) changes nothing and is answered `SUCCESS`.
  Importing refunds made outside the suite is out of scope.

- **R76.** The scheduled query of R65 also takes pending refund children. It uses Query
  Refund (`POST /binancepay/openapi/order/refund/query`, body `{"refundRequestId": …}`)
  and maps `REFUND_SUCCESS` to done, `REFUND_FAIL` to error (M17), and `REFUND_PENDING`
  to unchanged.

### J. Own payment page with QR code and app link (S3)

- **R80.** A provider field, **"Pantalla de pago"**, has two values:
  - **"Página de Binance"** (default): R34;
  - **"Página propia con código QR"**.

  With the second, the redirect goes to
  `GET /payment/binance_merchant/pay/<trade number>?access_token=<token>`. The token is
  `payment_utils.generate_access_token(<transaction reference>)`; a wrong or missing
  token gives 404. The page shows:
  - the amount in the document currency, and the order amount and currency (for example
    "RD$ 1,180.00 — 19.18699187 USDT" in `es_DO`, which uses a decimal point);
  - a QR code of `qrContent`, made on our server with Community's barcode route. It is
    not the image at `qrcodeLink`, so the customer's browser does not load an image from
    Binance before they choose to pay (our design);
  - a button "Abrir la app de Binance" linking to `universalUrl` (and `deeplink` if
    `universalUrl` is empty);
  - a link "Pagar en la web de Binance" to `checkoutUrl`;
  - a countdown to `expireTime`.

  The page checks the transaction state every 5 seconds through a small public JSON
  route that answers only `{"state": …}` for a valid token. When the state is final it
  goes to `/payment/status`. When the countdown ends it shows M20 and a link back to the
  document.

- **R81.** On a phone, the same page shows the app button first and the QR code second.
  The choice is made in CSS by screen width, not by user-agent sniffing (our design).

### K. Places that take online payments (S4)

- **R100.** Binance Pay is offered and completes (fake Binance, webhook `PAY_SUCCESS`)
  at every Community 19.0 place that uses the payment form, provided the document
  currency is supported (R20) and the provider is published:

  | Place                                               | Module                               | Route / document                                                                                               |
  | --------------------------------------------------- | ------------------------------------ | -------------------------------------------------------------------------------------------------------------- |
  | Web shop checkout                                   | `website_sale`                       | `/shop/payment`; on done, the sale order is confirmed                                                          |
  | Event tickets                                       | `website_event_sale`                 | through the shop checkout                                                                                      |
  | Quotation paid in the portal (full or down payment) | `sale`                               | `/my/orders/<id>`; on done, the quotation is confirmed                                                         |
  | Invoice paid in the portal                          | `account_payment`                    | `/my/invoices/<id>`, `/my/invoices/overdue`; on done, an `account.payment` is posted on the provider's journal |
  | Payment link for an invoice or a sale order         | `account_payment`, `sale`, `payment` | link from `payment.link.wizard` → document portal page, or `/payment/pay`                                      |
  | Free-amount payment link                            | `payment`, `website_payment`         | `/payment/pay`                                                                                                 |
  | Donation                                            | `website_payment`                    | `/donation/pay`                                                                                                |
  | POS online payment                                  | `pos_online_payment`                 | `/pos/pay/<pos_order_id>`; on done, a `pos.payment` is created                                                 |
  | POS self-order (kiosk or phone)                     | `pos_online_payment_self_order`      | same, through the self-order flow                                                                              |

  In this repository, the Dominican checkout of `l10n_do_ecf_website_sale` creates no
  transaction until the fiscal receipt type is chosen. After that, Binance Pay works as
  in the shop. The test module checks this with that module installed.

- **R101.** Binance Pay is **not** offered where a saved payment method is needed:
  - a cart that `website_sale_contract` marks as needing a saved payment method;
  - the "Payment method" choice of `contract_payment_token`, which lists only tokens of
    providers that allow saving;
  - `/my/payment_method`;
  - express checkout.

  This follows from R6. No code is needed, but the test module checks it.

- **R102.** **Known interaction, documented in USAGE.md (S4):**
  - `website_sale_resource_booking` holds a booking for 1 hour by default, which is also
    the Binance order's lifetime. A customer who pays late can lose the booking while
    the order is still payable. The business should keep the booking hold longer than
    the payment window.
  - POS online payment needs the journal currency to be empty or the POS currency (A4).

### L. Dominican setup (S5, `l10n_do_payment_binance_merchant`)

This module is installed automatically with `payment_binance_merchant` and
`l10n_do_dgii_formats`. Its licence is LGPL-3: both dependencies are LGPL-3.

- **R110.** **Setup decision `do_dgii_payment_method`.** How the journal of a Binance
  Pay provider is reported in DGII's 607 payment columns (and 606, though this provider
  only receives money). The options are neutral and in a fixed order, and none is
  preselected:
  1. **"Otras formas de venta"** (`other`). This is 607 field 23. It reads crypto as a
     means of payment that DGII's columns do not list. Sources:
     - DGII's 607 format, field 23, as recorded in `specs/l10n_do_dgii_formats.md`
       Appendix B;
     - DGII's letters of 10 October 2023 and 16 September 2024, which say crypto is not
       legal tender and is not a currency under the exchange regime.
  2. **"Permuta"** (`barter`). This is 607 field 22. It reads goods exchanged for an
     asset that is not money as a barter. Sources: the same two DGII letters, and field
     22 of the format.
  3. **"Cheque/transferencia/depósito"** (`bank`). This is 607 field 18. It reads the
     Binance balance as an account the money is deposited into. Source:
     `l10n_do_dgii_formats` R41, which gives every bank-type journal this default (a
     design choice of ours, not an official rule).

  The choice writes the journal's `l10n_do_dgii_payment_method`. It is recorded as a
  setup decision (R15).

- **R111.** For a company whose country is DO, the Binance provider cannot be moved to
  **enabled** until `do_dgii_payment_method` is decided **for its current journal**
  (M21). Changing the provider's journal asks again. Changing the decision later creates
  a new record and shows M22: reports already filed are not changed.
- **R112.** **Dominican notice** (editable, shown for DO companies next to the
  eligibility notice). It states these clear, official facts in our own words, each with
  its source:
  - The Dominican peso is the only legal tender. Crypto assets are not legal tender, are
    not regulated or supervised, are not foreign currency under the exchange regime, and
    are not guaranteed as a means of payment. Sources: Constitution arts. 228–230; Ley
    183-02 art. 24; Banco Central communiqués of 27 June 2017 and 30 September 2021;
    Reglamento de Sistemas de Pago art. 11 lit. v (Junta Monetaria resolution JM
    210129-02, 29 January 2021). All are as cited in the two DGII letters.
  - DGII's position: when crypto received in a wallet is converted into money, the gain
    is taxable income under Código Tributario arts. 267, 268, 296 and 297. Sources: DGII
    letters of 10 October 2023 and 16 September 2024 (sources file §4).

  The notice says the business remains responsible for its own legal and tax treatment.
  It does not block anything. How received crypto is booked is A4's spec.

- **R113.** e-CF: `l10n_do_ecf` does not emit `FormaPago` in this version (its spec,
  data table row `TablaFormasPago/FormaPago`). Nothing changes there. If a later version
  emits it, that spec should reuse the `do_dgii_payment_method` decision for codes 6
  (barter) or 8 (other). That is noted here, not built.

### M. Translations (all steps)

- **R120.** Every user-visible string is written in English in the code and translated
  to Spanish in `i18n/es.po` with the texts in the strings table below. The test suites
  check them by switching the user to `es_ES` or `es_DO` where a message is shown.

## Strings (English source → Spanish)

Our own wording.

| Id  | English source                                                                                                                                     | Spanish                                                                                                                                                 |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M1  | The order prefix must have 1 to 6 letters or digits.                                                                                               | El prefijo de pedidos debe tener entre 1 y 6 letras o dígitos.                                                                                          |
| M2  | Your company's country (%(country)s) is on Binance's list of prohibited countries dated %(date)s. Check with Binance before you use this provider. | El país de su empresa (%(country)s) figura en la lista de países prohibidos de Binance del %(date)s. Consulte con Binance antes de usar este proveedor. |
| M3  | Binance's list of prohibited countries has changed. Confirm Binance's requirements again.                                                          | La lista de países prohibidos de Binance cambió. Vuelva a confirmar los requisitos de Binance.                                                          |
| M4  | List the coins as upper-case codes separated by commas, for example USDT,BTC.                                                                      | Indique las monedas en mayúsculas y separadas por comas, por ejemplo USDT,BTC.                                                                          |
| M5  | Waiting for the payment in Binance.                                                                                                                | Esperando el pago en Binance.                                                                                                                           |
| M6  | Binance rejected the order (code %(code)s): %(message)s                                                                                            | Binance rechazó el pedido (código %(code)s): %(message)s                                                                                                |
| M7  | Binance could not be reached. Try again in a few minutes.                                                                                          | No se pudo contactar con Binance. Inténtelo de nuevo en unos minutos.                                                                                   |
| M8  | A Binance payment for this document is already under way. Wait a few minutes and check the document again.                                         | Ya hay un pago con Binance en curso para este documento. Espere unos minutos y revise el documento.                                                     |
| M10 | No rate is available to convert %(from)s to %(to)s.                                                                                                | No hay tasa disponible para convertir %(from)s a %(to)s.                                                                                                |
| M11 | The order was closed in Binance.                                                                                                                   | El pedido se cerró en Binance.                                                                                                                          |
| M12 | The order expired in Binance without being paid.                                                                                                   | El pedido venció en Binance sin pagarse.                                                                                                                |
| M13 | Binance reported an error on this order.                                                                                                           | Binance informó un error en este pedido.                                                                                                                |
| M14 | The amount or currency confirmed by Binance does not match: expected %(expected)s, received %(received)s.                                          | El importe o la moneda que confirmó Binance no coincide: se esperaba %(expected)s y se recibió %(received)s.                                            |
| M15 | Binance confirmed a payment for an order that had been closed. Check whether the customer paid twice.                                              | Binance confirmó un pago de un pedido que estaba cerrado. Revise si el cliente pagó dos veces.                                                          |
| M16 | Binance has not confirmed the final status of this order. Check it in Binance.                                                                     | Binance no ha confirmado el estado final de este pedido. Revíselo en Binance.                                                                           |
| M17 | Binance did not make the refund.                                                                                                                   | Binance no realizó el reembolso.                                                                                                                        |
| M18 | Binance will refund the whole remaining amount on the next refund of this order, so only a full refund is possible.                                | En el próximo reembolso de este pedido Binance devolverá todo el saldo restante, por lo que solo se permite un reembolso total.                         |
| M19 | This order has no refunds left in Binance.                                                                                                         | Este pedido ya no admite más reembolsos en Binance.                                                                                                     |
| M20 | The time to pay this order has ended. Go back to the document to try again.                                                                        | Se acabó el tiempo para pagar este pedido. Vuelva al documento para intentarlo de nuevo.                                                                |
| M21 | Choose how this journal is reported to DGII before you enable Binance Pay.                                                                         | Elija cómo se informa este diario a la DGII antes de activar Binance Pay.                                                                               |
| M22 | The new choice applies from now on. Reports already filed are not changed.                                                                         | La nueva elección se aplica desde ahora. Los reportes ya presentados no cambian.                                                                        |
| M23 | Binance has no test environment: payments made in test state are real.                                                                             | Binance no tiene un entorno de pruebas: los pagos hechos en modo de prueba son reales.                                                                  |

Error-code messages are in Appendix A.6. Field labels and button names are in the
Spanish column of "Data".

## Data

All new fields use the `binance_` prefix. Labels are given in Spanish (the English
source is the obvious equivalent).

**`payment.provider`** (extends), only for code `binance_merchant`:

| Field                            | Type                             | Label                         | Notes                                                  |
| -------------------------------- | -------------------------------- | ----------------------------- | ------------------------------------------------------ |
| `binance_api_key`                | Char                             | Clave de API                  | R2, system group                                       |
| `binance_secret_key`             | Char (password)                  | Clave secreta                 | R2, system group                                       |
| `binance_trade_prefix`           | Char(6)                          | Prefijo de pedidos            | R3                                                     |
| `binance_api_url`                | Char                             | URL de la API                 | R4, developer mode                                     |
| `binance_pricing_mode`           | Selection `binance`/`local_rate` | Precio del pedido en Binance  | R22                                                    |
| `binance_order_currency_id`      | Many2one `res.currency`          | Criptomoneda del pedido       | R22, required for `local_rate`                         |
| `binance_crypto_codes`           | Char                             | Criptomonedas del pedido      | R20, default `USDT,USDC,BNB,BTC`                       |
| `binance_extra_fiat_codes`       | Char                             | Monedas fiat adicionales      | R20                                                    |
| `binance_pay_codes`              | Char                             | Monedas de pago permitidas    | R24                                                    |
| `binance_goods_type`             | Selection `01`/`02`              | Tipo de bienes                | R31 ("Bienes físicos", "Bienes o servicios digitales") |
| `binance_goods_category`         | Selection of the 17 codes        | Categoría de bienes           | R31, Appendix A.3, default `Z000` ("Otros")            |
| `binance_checkout_page`          | Selection `binance`/`own`        | Pantalla de pago              | R80 (S3)                                               |
| `binance_cert_new`               | Json (serial → PEM)              | —                             | R53, not shown                                         |
| `binance_cert_old`               | Json (serial → PEM)              | —                             | R53, not shown                                         |
| `binance_cert_refreshed_at`      | Datetime                         | Certificados actualizados el  | R53, developer mode                                    |
| `binance_prohibited_country_ids` | Many2many `res.country`          | Países prohibidos por Binance | R10, editable by administrators                        |
| `binance_prohibited_regions`     | Char                             | Regiones prohibidas           | R10                                                    |
| `binance_prohibited_list_date`   | Date                             | Fecha de la lista de Binance  | R10, default 2026-01-05                                |
| `binance_prohibited_checked_on`  | Date                             | Lista revisada el             | R10, default 2026-12-31                                |
| `binance_prohibited_list_url`    | Char                             | Enlace a la lista             | R10                                                    |
| `binance_prohibited_pdf_url`     | Char                             | Documento de la lista         | R10                                                    |
| `binance_eligibility_note`       | Html (translatable)              | Requisitos de Binance         | R10                                                    |

The prohibited-list fields are on the provider so that each company's provider can be
kept up to date on its own (our design).

**`payment.transaction`** (extends):

| Field                                                                                                        | Type                               | Label                         | Notes             |
| ------------------------------------------------------------------------------------------------------------ | ---------------------------------- | ----------------------------- | ----------------- |
| `binance_trade_no`                                                                                           | Char(32), unique per provider      | Número de pedido en Binance   | R30               |
| (`provider_reference`)                                                                                       | existing                           | —                             | holds `prepayId`  |
| `binance_order_currency`                                                                                     | Char                               | Moneda del pedido en Binance  | R33               |
| `binance_order_amount`                                                                                       | Numeric(30,8)                      | Importe del pedido en Binance | R33               |
| `binance_fiat_currency`, `binance_fiat_amount`                                                               | Char, Numeric(30,8)                | Moneda y monto fiat           | R33               |
| `binance_checkout_url`, `binance_qr_content`, `binance_qr_link`, `binance_deeplink`, `binance_universal_url` | Char                               | —                             | R33, R80          |
| `binance_expire_at`                                                                                          | Datetime                           | Vence el                      | R33               |
| `binance_status`                                                                                             | Char                               | Estado en Binance             | R62               |
| `binance_last_query_at`, `binance_last_query_result`                                                         | Datetime, Char                     | Última consulta, Resultado    | R62, R65          |
| `binance_transaction_id`                                                                                     | Char                               | Id. de transacción en Binance | R61               |
| `binance_transact_time`                                                                                      | Datetime                           | Pagado el (Binance)           | R61               |
| `binance_commission`                                                                                         | Numeric(30,8)                      | Comisión de Binance           | R61, R72          |
| `binance_pay_method`                                                                                         | Char                               | Medio en Binance              | R61               |
| `binance_paid_with`                                                                                          | Json list of {coin, amount, price} | Pagado con                    | R61, R24          |
| `binance_implied_rate`                                                                                       | Numeric(30,8)                      | Tasa implícita                | R61               |
| `binance_refund_request_id`                                                                                  | Char(64)                           | Id. de reembolso enviado      | R71 (child)       |
| `binance_refund_id`                                                                                          | Char                               | Id. de reembolso en Binance   | R72 (child)       |
| `binance_refunded_total`                                                                                     | Numeric(30,8)                      | Total reembolsado en Binance  | R71, R72 (source) |
| `binance_remaining_attempts`                                                                                 | Integer, empty = unknown           | Reembolsos restantes          | R73 (source)      |

**New model: setup decision** (`payment.provider.decision`, R15): `provider_id`,
`company_id`, `topic` (Char), `option` (Char), `option_label` (Char, translated at
creation), `sources` (Text), `user_id`, `decided_at` (Datetime), `superseded_by_id`
(Many2one self), `journal_id` (Many2one, set by S5). It has no write or unlink access
for anyone; records are created only through the decision form.

**Scheduled actions:** "Consultar pedidos pendientes de Binance" every 10 minutes (R65,
R76); "Actualizar certificados de Binance" daily (R53).

**Routes:** `/payment/binance_merchant/return` (GET),
`/payment/binance_merchant/webhook` (POST), `/payment/binance_merchant/pay/<trade_no>`
(GET, S3), `/payment/binance_merchant/state/<trade_no>` (JSON, S3).

## Acceptance tests

Shared fixtures (all fictional):

- **Company** "Panadería Ficticia del Caribe", country DO, currency DOP (active),
  website base URL `https://tienda.example.do`.
- **Provider** `binance_merchant`, state test, published:
  - API key `PUBKEYFICTICIA0000000000000000001`;
  - secret `k3vq9xw2mzt7rbn4ydh8csj5pfla6ge0uoi1qwertyzxcvbnmasdfghjklpoiuyt`;
  - prefix `OES1`.
- **Customer** "Ana Ficticia Pérez", country DO, email `ana@example.do`.
- **Product** "Pan de agua (docena)", 1,000.00 DOP plus ITBIS 18%. One unit gives a
  total of **1,180.00 DOP**.
- **Fake Binance** patches the HTTP layer and answers as in Appendix A. Unless a test
  says otherwise, Create Order answers:
  - `prepayId` `390000000000000017`, `currency` `USDT`, `totalFee` `"19.18699187"`;
  - `fiatCurrency` `DOP`, `fiatAmount` `"1180"`;
  - `checkoutUrl` `https://pay.binance.com/en/checkout/ficticio01`, `qrContent`
    `https://app.binance.com/qr/dplkficticio01`;
  - `deeplink` `bnc://app.binance.com/payment/secpay?tempToken=FICTICIO`, `universalUrl`
    `https://app.binance.com/payment/secpay?linkToken=FICTICIO`;
  - `expireTime` = now + 3,600,000 ms.
- **Webhook key.** Webhooks are signed with an RSA-2048 key made at test time. The
  certificate store holds its public key under the new serial
  `A1B2C3D4E5F60718293A4B5C6D7E8F90`.

Test numbers are in brackets; the R-numbers each covers come first.

1. (R32) [signing] For each vector H1–H4 in Appendix B, signing the given body with the
   fixture secret, timestamp and nonce gives exactly the given upper-case hex. Changing
   one byte of the body changes the result.
2. (R52) [verify] Each vector W1–W3 in Appendix B verifies with the Appendix B public
   key. W1's signature does **not** verify over W1's body with `19.18699187` changed to
   `19.18699188`. Binance's own example (Appendix A.8) verifies with Binance's published
   key.
3. (R51) [headers] The Appendix B public key is in the store under the fixture serial.
   W1 is posted with its signature in `BinancePay-Signature-New`, the serial in
   `BinancePay-Certificate-SN-New`, and every header name in lower case
   (`binancepay-signature-new`…). The answer is `SUCCESS` (its order is unknown to the
   test database), not `FAIL`. With one byte of the body changed, the answer is `FAIL`.
4. (R30) [trade number] With prefix `OES1`:
   - reference `S00042`, id 17 → `OES1S00042Z17`;
   - `INV/2026/00017-1`, id 123456 → `OES1INV2026000171Z123456`;
   - `Order 00012-003-0004`, id 9 → `OES1Order000120030004Z9`;
   - `Pedido de evento muy largo número 0001-2`, id 4242 →
     `OES1PedidodeeventomuylargonZ4242` (32 characters).

   Prefix `OES-1` is refused with M1.

5. (R31–R34) [create, DOP] A sale order S00042 for 1,180.00 DOP is paid with Binance
   Pay.
   - The request body sent equals H1 except `merchantTradeNo`, `returnUrl` and
     `cancelUrl`, which use the real transaction id.
   - The transaction is pending with M5, provider reference `390000000000000017`, order
     amount 19.18699187 USDT and fiat 1180 DOP.
   - The redirect form is a GET form to
     `https://pay.binance.com/en/checkout/ficticio01`.
6. (R20) [currency filter] A sale order in ISK (not on the list, and the code not added
   by the business) does not offer Binance Pay. After `ISK` is added to "Monedas fiat
   adicionales", it does.
7. (R22) [own rate] The pricing mode is `local_rate`, and a USDT currency with 8
   decimals exists with 1 USDT = 61.50 DOP on the transaction date. A 1,180.00 DOP order
   sends `"orderAmount":19.18699187,"currency":"USDT"` and no fiat fields. With no USDT
   rate, the transaction goes to error with M10.
8. (R24) [pay coins] "Monedas de pago permitidas" = `USDT,BNB` sends
   `"supportPayCurrency":"USDT,BNB"`. `usdt;bnb` is refused with M4.
9. (R33) [create errors] Create Order answers `{"status":"FAIL","code":"400201",…}`. The
   transaction goes to error with the Spanish message for 400201 (Appendix A.6). A
   timeout gives M7.
10. (R50–R57, R60, R61) [paid] Test 5's transaction gets a W1-shaped webhook (its real
    trade number) signed with the test key under the fixture serial.
    - The answer is HTTP 200 `{"returnCode":"SUCCESS","returnMessage":null}`.
    - The transaction is done, with transaction id `M_P_900000000000000001`, commission
      0.19186992, paid with [USDT 19.18699187 at 1], and implied rate 61.50000000.
11. (R61) [amount mismatch] As 10, with `totalFee` 19.00000000: the transaction goes to
    error with M14, which names "19.18699187 USDT" and "19.00000000 USDT". With
    `currency` `USDC`, error again.
12. (R63) [duplicate] Test 10's webhook is sent twice. The second answer is `SUCCESS`,
    and the transaction and its payment are unchanged (one `account.payment` in S4).
13. (R60) [closed] A pending transaction gets a W2-shaped `PAY_CLOSED`: cancelled, M11.
14. (R64) [closed after paid] A done transaction gets `PAY_CLOSED`: still done; answer
    `SUCCESS`.
15. (R64) [paid after cancel] A transaction cancelled by a query answering `EXPIRED`
    gets `PAY_SUCCESS`, and the confirming query answers `PAID` with matching amounts.
    It becomes done with M15. If the query answers `EXPIRED`, it stays cancelled.
16. (R55, R57) [unknown order] A validly signed `PAY_SUCCESS` for trade number
    `OES1NOEXISTEZ1` gets `SUCCESS`, and nothing changes.
17. (R52, R55) [bad signature] W1 with a signature from another test key gets
    `{"returnCode":"FAIL",…}`. The transaction is unchanged.
18. (R53) [unknown serial]
    - A webhook with serial `FFFF…` (32 F), with the store refreshed 30 seconds ago,
      gets `FAIL` and no certificate call.
    - With the store refreshed 2 hours ago, exactly one call to `certificates-new` is
      made. Its answer contains the serial, and the webhook is processed.
19. (R52) [new certificate on] The store holds a new certificate. A webhook carrying
    only the old headers gets `FAIL`.
20. (R40) [return] With a pending transaction,
    `GET /payment/binance_merchant/return?ref=<trade no>` queries the order. The fake
    answers `PAID` with matching amounts, the transaction is done, and the response
    redirects to `/payment/status`. A second return within 10 seconds makes no query. An
    unknown ref redirects to `/payment/status`.
21. (R65) [scheduled query] Three pending transactions were created 10 minutes ago. Fake
    query answers `EXPIRED`, `INITIAL`, and a timeout. Results: cancelled (M12),
    pending, and pending with the error stored. A transaction 8 days past `expireTime`,
    still `INITIAL`, goes to error with M16.
22. (R35) [one open order] Sale order S00043 has a pending Binance transaction. The
    customer pays again.
    - Close Order is sent for the old trade number, and a new order is created.
    - When the close answer is `{"status":"FAIL","code":"400204"}`, no new order is
      created and the new transaction is in error with M8.
23. (R5) [connection test] The fake answers in turn: success with one certificate,
    `400002`, `400004`, `400003`, and a timeout. Each gives the message in R5, in
    Spanish.
24. (R10–R12, R15, R16) [eligibility]
    - With company country US, the provider form shows M2 with "Estados Unidos" and
      "05/01/2026".
    - Moving to enabled without the acknowledgement is refused. After the administrator
      "Admin Ficticio" confirms, one decision record exists with topic
      `binance_eligibility`, option `confirmed`, that user and the time.
    - Changing the list date to 2027-02-01 shows M3. The next move to enabled asks
      again; the old record is marked replaced.
    - Nothing is blocked in test state.
25. (R13) [country filter] "Excluir países de la lista" leaves US, CA, NL, CU, KP and IR
    out of the available countries and records decision `binance_country_filter`.
26. (R2, R8) [secrets] After a create-order call, the log has no secret key and no
    `BinancePay-Signature` value. After neutralization, both keys and the certificate
    store are empty.
27. (R70–R72) [full refund, S2] The done transaction from test 10 (1,180.00 DOP;
    19.18699187 USDT) is refunded in full.
    - The request has `refundAmount` 19.18699187.
    - The fake answers `refundStatus` `REFUNDED` and `remainingAttempts` 9.
    - The child is done at −1,180.00 DOP, and the source stores 9 attempts.
28. (R71, R75) [partial refund, S2] Refunding 295.00 DOP sends the H4 body, with the
    real ids. The fake answers `PENDING`, so the child is pending. A W3-shaped
    `REFUND_SUCCESS` then makes it done. A second W3 changes nothing.
29. (R73) [attempts, S2] With stored `remainingAttempts` 1, a refund of 100.00 DOP is
    refused with M18, and a full refund is sent. With 0, both are refused with M19.
30. (R72) [refund errors, S2] Answers `400611` and `400610` put the child in error with
    their Spanish messages (Appendix A.6).
31. (R76) [refund query, S2] A pending refund child is queried, and `REFUND_FAIL` puts
    it in error with M17.
32. (R80, R81) [own page, S3] With "Página propia con código QR", paying S00042 goes to
    `/payment/binance_merchant/pay/<trade no>?access_token=…`. The page shows
    "19.18699187 USDT", an `<img>` whose source is our barcode route for
    `https://app.binance.com/qr/dplkficticio01`, a link to the universal URL, and a link
    to the checkout URL. A wrong token gives 404. A tour waits until the fake webhook
    marks the transaction done, then lands on `/payment/status`.
33. (R100) [places, S4] A browser tour for each row of the R100 table. Each starts at
    the route given, picks Binance Pay, follows the redirect to the fake checkout (a
    local test page standing in for `checkoutUrl`), and the test then posts a signed
    `PAY_SUCCESS`. Results:
    - the shop order and the portal quotation are confirmed;
    - the portal invoice has one posted payment of 1,180.00 DOP on the provider's
      journal;
    - the payment link and the donation create done transactions of the amount shown;
    - the POS order gets a `pos.payment`;
    - the event ticket's sale order is confirmed;
    - with `l10n_do_ecf_website_sale`, the fiscal receipt step comes before the payment
      step.
34. (R101) [not offered, S4] Binance Pay is absent:
    - from a `website_sale_contract` cart holding an auto-charge contract product;
    - from `/my/payment_method`;
    - from `contract_payment_token`'s choice of saved methods.
35. (R110, R111) [DGII choice, S5] In a DO company, enabling the provider is refused
    with M21. The decision form shows the three options with their sources and none
    selected.
    - Choosing "Otras formas de venta" sets the journal's DGII payment method to `other`
      and records the decision with user and time; enabling then works.
    - Choosing "Permuta" later sets `barter`, shows M22, and marks the first decision
      replaced.
    - A company with country US is not asked.
36. (R112) [DR notice, S5] A DO company's provider form shows the notice with its six
    sources. The notice is absent for a US company.
37. (R120) [Spanish] With the user language `es_DO`, tests 9, 11, 13 and 24 show the
    exact Spanish texts in the strings table.

## Integrations

**Binance Pay merchant API**, public documentation at
`https://developers.binance.com/en/docs/products/binance-pay-merchant/introduction`,
read 31 December 2026. Appendix A is everything an implementer needs from it. Endpoints
used: create order v3, query order v2, close order, refund, query refund, query new
certificate, query certificate (deprecated). Endpoints **not** used:

- direct debit and pre-authorisation (allow-listed merchants only);
- payouts, profit sharing, sub-merchants, C2C;
- Convert (`/binancepay/openapi/otc-portal/*`, allow-listed only; for A4);
- balance and report downloads (for A4).

**Community 19.0 `payment` framework**: the hooks listed in the sources file §1.

## Steps and parallel work

| Step | Module                                 | Content                                                                                                                | Needs     | Can run in parallel with |
| ---- | -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- | --------- | ------------------------ |
| S1   | `payment_binance_merchant`             | R1–R66, R120: provider, signing, orders, return, webhooks, states, scheduled query, eligibility, decisions, currencies | —         | nothing (base of all)    |
| S2   | `payment_binance_merchant`             | R70–R76: refunds                                                                                                       | S1 merged | S3, S4, S5               |
| S3   | `payment_binance_merchant`             | R80–R81: own page with QR code and app link                                                                            | S1 merged | S2, S4, S5               |
| S4   | `payment_binance_merchant_places_test` | R100–R102: tours at every place, USAGE notes                                                                           | S1 merged | S2, S3, S5               |
| S5   | `l10n_do_payment_binance_merchant`     | R110–R113: DGII choice and Dominican notice                                                                            | S1 merged | S2, S3, S4               |

S2 and S3 both touch the provider form view and `i18n/es.po` of the same module. Whoever
merges second rebases; the overlap is small. S4 is a test-only module (like
`website_sale_contract_demo_test`) because it needs `website_sale`, `sale`,
`account_payment`, `website_payment`, `website_event_sale`, `pos_online_payment`,
`pos_online_payment_self_order`, `website_sale_contract` and `l10n_do_ecf_website_sale`.
The provider itself depends on `payment` only.

`payment_binance_merchant` and `l10n_do_payment_binance_merchant` are LGPL-3: they
depend only on LGPL-3 modules (`payment`, `l10n_do_dgii_formats`). The test-only module
of S4 is **AGPL-3**: it depends on `website_sale_contract` and `contract_payment_token`,
whose manifests say AGPL-3 (checked at `eb9efda`). Its PR must say so
(`standards/licences.md`). The provider does not depend on it, so the provider's licence
is unaffected. No new Python library is needed: `requests`, `cryptography` and the QR
route are already in Community.

Each implementation PR adds its module to `docs/module-names.md`:

- `payment_binance_merchant`: "Binance Pay for merchants: orders, webhooks, states,
  refunds and an optional QR page, on the Community payment framework."
- `payment_binance_merchant_places_test`: "Test-only: Binance Pay at every place that
  takes online payments."
- `l10n_do_payment_binance_merchant`: "Dominican setup for Binance Pay: DGII payment
  column choice and official notices."

## Out of scope

- Saving a customer's Binance account for later charges (Binance's direct debit is
  allow-listed and needs its own spec). Subscriptions and contracts therefore cannot use
  Binance Pay.
- Channel-partner merchants (`subMerchantId`), payouts, profit sharing, C2C transfers,
  mini-programs, the merchant's static QR code, and decrypting `payerDetail`
  (allow-listed).
- Booking received crypto, the commission, conversion and exchange differences (A4).
- Importing refunds or payments made directly in Binance's portal.
- A custom order lifetime (Q2).
- Express checkout and manual capture: Binance has neither.
- Binance's sandbox. Binance's public pages describe none. The merchant site offers a
  "trial account" through its onboarding pages, which were not examined because that
  would mean registering. Test state therefore uses the real API, and real money moves
  (R4 and USAGE.md say so). Automated tests use only the fake.

## Open questions

The questions for the maintainer are in the PR (`.fleet/questions.md`), each with the
default this spec already follows:

- **Q1.** Technical name `payment_binance_merchant` (default) or `payment_binance_pay`.
- **Q2.** `orderExpireTime`: is it a duration or an absolute time? Default: not sent;
  Binance's 1-hour default applies.
- **Q3.** Webhook rejection: HTTP 200 with `FAIL` (default) or an HTTP error status.
- **Q4.** A payment confirmed after its order was closed: mark it done with a warning
  (default) or keep it cancelled for manual handling.
- **Q5.** Binance's published HMAC example does not reproduce with Binance's own
  algorithm (Appendix A.8). Default: our vectors (Appendix B) are the oracle.
- **Q6.** Should the DGII choice (R110) block enabling, as specified (default), or only
  warn?

---

## Appendix A — Binance Pay merchant API, as published (read 2026-12-31)

Field names, paths, codes and values are Binance's. The descriptions are ours. "Doc"
means the page in the sources file §2.

### A.1 Transport

- Host: `https://bpay.binanceapi.com`. Every call in this spec is `POST` with a JSON
  body, UTF-8, `Content-Type: application/json`.
- Every answer has `status` (`"SUCCESS"` or `"FAIL"`), `code` (a string; `"000000"`
  means success), `data` (optional) and `errorMessage` (optional, at most 256
  characters).
- No rate limit is published. Binance's FAQ says a wrong path gives a CloudFront 403
  page. A GET, a missing content type or an empty body can give a system error:
  `{"status":"ERROR","type":"SYS",…}` with a nine-digit `code` and `errorData` "System
  abnormality". Treat any answer whose `status` is not `SUCCESS` as a failure.

### A.2 Request signing

| Header                      | Content                                                                                                                |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `BinancePay-Timestamp`      | Unix time in **milliseconds**. Binance processes a request only within **1 second** of its clock (`400003` otherwise). |
| `BinancePay-Nonce`          | 32 random letters from `a–z`, `A–Z`.                                                                                   |
| `BinancePay-Certificate-SN` | The API key (Binance calls it the "API identity key").                                                                 |
| `BinancePay-Signature`      | `hex(HMAC-SHA512(key = secret, msg = timestamp + "\n" + nonce + "\n" + body + "\n"))`, upper case. `\n` is LF (0x0A).  |

Binance warns that reformatting the JSON after signing breaks the signature, and that
typographic quotes are not straight quotes.

### A.3 Create Order v3: `POST /binancepay/openapi/v3/order`

Request fields this spec uses or must respect:

| Field                             | Type / limit                              | Required                         | Meaning                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| --------------------------------- | ----------------------------------------- | -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `env.terminalType`                | `APP` `WEB` `WAP` `MINI_PROGRAM` `OTHERS` | yes                              | The customer's device type.                                                                                                                                                                                                                                                                                                                                                                                                             |
| `merchantTradeNo`                 | string, ≤32, letters and digits only      | yes                              | Our unique order id.                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `orderAmount`                     | decimal, 8 places, ≥ 0.00000001           | with `currency`                  | Amount in a crypto currency.                                                                                                                                                                                                                                                                                                                                                                                                            |
| `currency`                        | upper case                                | one of `currency`/`fiatCurrency` | Crypto order currency, e.g. `USDT`, `USDC`, `BNB`, `BTC`. `USD` only for merchants onboarded for it. Since 2025-02, `EUR` is no longer accepted here; MiCA users may use `USDC`.                                                                                                                                                                                                                                                        |
| `fiatAmount`                      | decimal, 8 places, ≥ 0.00000001           | with `fiatCurrency`              | Amount in a fiat currency. Binance converts it at the market rate.                                                                                                                                                                                                                                                                                                                                                                      |
| `fiatCurrency`                    | upper case                                | one of `currency`/`fiatCurrency` | Fiat currency from Binance's list (A.9). The order currency becomes USDT, or USDC if USDT is not available.                                                                                                                                                                                                                                                                                                                             |
| `description`                     | string, ≤256                              | yes                              | Shown as the product name and details on the checkout page.                                                                                                                                                                                                                                                                                                                                                                             |
| `goodsDetails[]`                  | list                                      | yes                              | At least one item.                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `goodsDetails[].goodsType`        | `01` physical, `02` virtual               | yes                              |                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `goodsDetails[].goodsCategory`    | 4 characters                              | yes                              | `0000` electronics and computers; `1000` books, music, films; `2000` home, garden, tools; `3000` clothes, shoes, bags; `4000` toys and babies; `5000` cars and accessories; `6000` games and top-ups; `7000` entertainment and collectibles; `8000` jewellery; `9000` home services; `A000` beauty; `B000` pharmacy; `C000` sport and outdoors; `D000` food, groceries, health; `E000` pets; `F000` industry and science; `Z000` other. |
| `goodsDetails[].referenceGoodsId` | string                                    | yes                              | Our goods id.                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `goodsDetails[].goodsName`        | string, ≤256                              | yes                              | No `\`, no `"`, no emoji.                                                                                                                                                                                                                                                                                                                                                                                                               |
| `goodsDetails[].goodsDetail`      | string, ≤256                              | no                               |                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `returnUrl`, `cancelUrl`          | string, ≤256                              | no                               | Must start with `http`. At most one query parameter.                                                                                                                                                                                                                                                                                                                                                                                    |
| `orderExpireTime`                 | long, milliseconds                        | no                               | Default 1 hour, maximum 15 days. Not sent by this spec (Q2).                                                                                                                                                                                                                                                                                                                                                                            |
| `supportPayCurrency`              | string, ≤1024                             | no                               | Comma-separated coins the payer may use. Default: all.                                                                                                                                                                                                                                                                                                                                                                                  |
| `passThroughInfo`                 | string, ≤512                              | no                               | Returned unchanged in Query Order and the payment webhook.                                                                                                                                                                                                                                                                                                                                                                              |
| `webhookUrl`                      | string, ≤256, http(s)                     | no                               | Overrides the webhook URL set in the merchant portal, for this order.                                                                                                                                                                                                                                                                                                                                                                   |

Also defined but not used: `merchant.subMerchantId`, `env.osType`, `env.orderClientIp`,
`env.cookieId`, `shipping.*`, `buyer.*`, `appId`, `universalUrlAttach`,
`directDebitContract.*`, `orderTags.ifProfitSharing`, `voucherCode`, `qrCodeReferId`.

Answer `data`:

| Field          | Type        | Meaning                        |
| -------------- | ----------- | ------------------------------ |
| `prepayId`     | string ≤19  | Binance's order id             |
| `terminalType` | string      | As sent                        |
| `expireTime`   | long (ms)   | When the order expires         |
| `qrcodeLink`   | string ≤256 | Link to a QR image             |
| `qrContent`    | string ≤256 | Text to encode in a QR code    |
| `checkoutUrl`  | string ≤256 | Binance's hosted checkout page |
| `deeplink`     | string ≤256 | Opens the Binance app          |
| `universalUrl` | string ≤512 | Universal link to pay          |
| `currency`     | string      | Order currency                 |
| `totalFee`     | decimal (8) | Order amount in `currency`     |
| `fiatCurrency` | string      | Only for fiat-priced orders    |
| `fiatAmount`   | decimal (8) | Only for fiat-priced orders    |

Sample answer for a fiat-priced order (Binance's, with its values): `currency` `USDT`,
`totalFee` `"12.77377391"`, `fiatCurrency` `HKD`, `fiatAmount` `"100"`, `prepayId`
`"230898625140047872"`, `terminalType` `WEB`, `expireTime` `1685360951988`.

The hosted checkout page adapts to the device: scanning the QR code, opening the app, or
signing in to Binance on the web. By default the link expires after 1 hour. After
payment, the customer is sent back to the merchant's site.

### A.4 Query Order v2: `POST /binancepay/openapi/v2/order/query`

Request: `prepayId` or `merchantTradeNo` (one is enough; `merchantTradeNo` is ignored
when `prepayId` is given). Answer `data`:

- `merchantId`, `prepayId`, `transactionId` (after payment), `merchantTradeNo`;
- `status`: one of `INITIAL`, `PENDING`, `PAID`, `CANCELED`, `ERROR`, `REFUNDING`,
  `REFUNDED`, `FULL_REFUNDED`, `EXPIRED`;
- `currency`, `orderAmount` (string), `openUserId`, `passThroughInfo`, `commission`,
  `transactTime` (ms), `createTime` (ms);
- `paymentInfo`: `payerId`, `payMethod`, `paymentInstructions[]` (each with `currency`,
  `amount`, `price`), `channel`, `subChannel`, and `payerDetail` (allow-listed).

### A.5 Close Order, Refund, Query Refund

- **Close:** `POST /binancepay/openapi/order/close`, with `merchantTradeNo` (≤32) or
  `prepayId` (≤19). `data` is `true` when Binance accepts the request. The result comes
  later as the webhook `PAY_CLOSED`. Error `400204` means the order cannot be closed: it
  is paid, or a payment is in progress. The merchant site adds that orders with no
  payment activity for more than 24 hours are closed automatically. Getting a
  notification for that needs Binance's merchant team.
- **Refund:** `POST /binancepay/openapi/order/refund`.
  - Request: `refundRequestId` (≤64, the same value for a retried request), `prepayId`
    (≤19), `refundAmount` (decimal; partial refunds allowed, and their total cannot
    exceed the order amount), `refundReason` (≤256), `webhookUrl` (≤256).
  - Answer `data`: `refundId` (long), `refundRequestId`, `prepayId`, `orderAmount`,
    `refundedAmount` (total so far, this one included), `refundAmount`,
    `refundedCommission`, `refundCommission`, `remainingAttempts` (int; when it is 1,
    the next refund returns everything left), `payerOpenId`, `refundStatus` (examples
    `INITIAL`, `PENDING`, `CANCELLED`, `REFUNDED`), `duplicateRequest` (`Y`/`N`).
  - Binance's application FAQ says each payment can be refunded up to 10 times.
  - The merchant site says refunds are made in the settlement crypto and reach the
    customer at once.
- **Query Refund:** `POST /binancepay/openapi/order/refund/query`, with
  `refundRequestId`. Answer: as Refund, with `refundStatus` examples `REFUND_SUCCESS`,
  `REFUND_FAIL`, `REFUND_PENDING`.

### A.6 Result codes and our Spanish messages

| Code   | Binance name                             | Spanish message (ours)                                                                             |
| ------ | ---------------------------------------- | -------------------------------------------------------------------------------------------------- |
| 400000 | UNKNOWN_ERROR                            | Binance tuvo un error desconocido. Inténtelo más tarde.                                            |
| 400001 | INVALID_REQUEST                          | Binance no aceptó el formato de la solicitud.                                                      |
| 400002 | INVALID_SIGNATURE                        | La firma no es válida: revise la clave secreta.                                                    |
| 400003 | INVALID_TIMESTAMP                        | El reloj del servidor no está sincronizado con Binance (hora UTC del servidor: %s).                |
| 400004 | INVALID_API_KEY_OR_IP                    | La clave de API no es válida, o su restricción de IP no incluye este servidor.                     |
| 400005 | BAD_API_KEY_FMT                          | La clave de API tiene un formato no válido.                                                        |
| 400006 | BAD_HTTP_METHOD                          | Binance no aceptó el método HTTP.                                                                  |
| 400007 | MEDIA_TYPE_NOT_SUPPORTED                 | Binance no aceptó el tipo de contenido.                                                            |
| 400008 | INVALID_REQUEST_BODY                     | Binance no aceptó el cuerpo de la solicitud.                                                       |
| 400100 | MANDATORY_PARAM_EMPTY_OR_MALFORMED       | Falta un dato obligatorio o está mal formado.                                                      |
| 400101 | INVALID_PARAM_WRONG_LENGTH               | Un dato tiene una longitud o formato no válido.                                                    |
| 400102 | INVALID_PARAM_WRONG_VALUE                | Un dato está fuera del rango permitido (por ejemplo, una moneda que Binance no acepta).            |
| 400103 | INVALID_PARAM_ILLEGAL_CHAR               | Un dato contiene caracteres no permitidos.                                                         |
| 400104 | INVALID_REQUEST_TOO_LARGE                | La solicitud es demasiado grande.                                                                  |
| 400201 | INVALID_MERCHANT_TRADE_NO                | El número de pedido no es válido o ya se usó.                                                      |
| 400202 | ORDER_NOT_FOUND                          | Binance no encuentra el pedido.                                                                    |
| 400203 | INVALID_ACCOUNT_STATUS                   | La cuenta de comerciante no admite esta operación; revise su estado en Binance.                    |
| 400204 | INVALID_ORDER_STATUS                     | El pedido no se puede cerrar porque ya se pagó o hay un pago en curso.                             |
| 400206 | SUB_MERCHANT_INVALID                     | El subcomerciante no existe o no está disponible.                                                  |
| 400601 | PAYMENT_ACCOUNT_NOT_FOUND                | Binance no encuentra la cuenta.                                                                    |
| 400602 | PAYMENT_PAY_ORDER_NOT_FOUND              | Binance no encuentra el pago.                                                                      |
| 400603 | PAYMENT_INVALID_PAY_ORDER_EXPIRED        | El pago ya venció.                                                                                 |
| 400604 | PAYMENT_TRANSACTION_INVALID_OR_NOT_FOUND | La transacción no existe o no es válida.                                                           |
| 400605 | PAYMENT_REFUND_AMOUNT_PRECISION_INVALID  | El importe del reembolso tiene demasiados decimales.                                               |
| 400606 | MERCHANT_REFUND_ACCESS_FORBIDDEN         | La clave de API no tiene permiso para reembolsar. Actívelo en el portal de comerciante de Binance. |
| 400607 | PAYMENT_REFUND_TOO_MANY_TIMES            | Este pedido ya alcanzó el número máximo de reembolsos.                                             |
| 400608 | PAYMENT_REFUND_AMOUNT_INVALID            | El importe del reembolso no es válido.                                                             |
| 400609 | PAYMENT_LAST_REFUND_AMOUNT_INVALID       | El importe del último reembolso no es válido.                                                      |
| 400610 | MERCHANT_REFUND_LIMITATION               | El reembolso supera su límite; un administrador debe aprobarlo en Binance.                         |
| 400611 | PAYMENT_INSUFFICIENT_BALANCE             | No hay saldo suficiente en Binance para el reembolso.                                              |
| 400612 | PAYMENT_PENDING                          | El pago todavía se está procesando; inténtelo más tarde.                                           |

### A.7 Webhooks

- **Headers:**
  - `BinancePay-Timestamp` (ms) and `BinancePay-Nonce` (32 letters);
  - `BinancePay-Certificate-SN` and `BinancePay-Signature`: deprecated, to be retired
    "soon", with no date published;
  - `BinancePay-Certificate-SN-New` (32 upper-case hex) and `BinancePay-Signature-New`:
    sent once Binance enables the new certificate for the merchant. Binance does this
    for every merchant, and no application is needed.

  Header names are case-insensitive.

- **Verification:**
  - Payload: `timestamp + "\n" + nonce + "\n" + body + "\n"`, UTF-8.
  - Signature: Base64-decoded; RSA with SHA-256 (Binance's samples use `RSADigestSigner`
    with `SHA256Digest` and PHP `openssl_verify(…, OPENSSL_ALGO_SHA256)`, which is
    PKCS#1 v1.5).
  - If the new signature is present and fails, the webhook must be rejected, with no
    fall-back.
- **New certificates:** `POST /binancepay/openapi/certificates-new`, signed and with no
  parameters.
  - `data` is a list of `{certSerial, certPublic}` (PEM). It is empty until the new
    certificate is enabled, and may hold several during a change. Order has no meaning.
  - Rules for using it:
    - cache it as serial → key;
    - never pick a key by position;
    - for an unknown serial, refresh at most once a minute;
    - never call it once per webhook;
    - refresh at least daily;
    - never hard-code the key.
- **Old certificate:** `POST /binancepay/openapi/certificates`, deprecated, answering
  `certSerial`, `certPublic`.
- **Payment webhook body:**
  - `bizType` `"PAY"`, `bizId` (long), `bizIdStr` (string), `bizStatus` (`PAY_SUCCESS`,
    `PAY_CLOSED`; `PAY_FAIL` for direct debit only);
  - `data`: a JSON **string** with `merchantTradeNo`, `productType`, `productName`,
    `transactTime`, `tradeType` (`WEB`, `APP`, `WAP`, `MINI_PROGRAM`, `PAYMENT_LINK`,
    `OTHERS`), `totalFee`, `currency`, `transactionId`, `openUserId`, `passThroughInfo`,
    `commission`, and `paymentInfo` (`payMethod`, `paymentInstructions[]` with
    `currency`/`amount`/`price`, `channel`, `subChannel`, `payerDetail`).
- **Refund webhook body:**
  - `bizType` `"PAY_REFUND"`, `bizId`/`bizIdStr` (the prepay id), `bizStatus`
    (`REFUND_SUCCESS`, `REFUND_REJECTED`);
  - `data`: a JSON string with `merchantTradeNo`, `productType`, `productName`,
    `tradeType`, `totalFee`, `currency`, `openUserId`, and `refundInfo`.
    - The table lists `refundInfo` as a string; Binance's sample has an object.
    - Its members: `refundRequestId`, `prepayId`, `orderAmount`, `refundedAmount`,
      `refundAmount`, `refundedCommission`, `refundCommission`, `remainingAttempts`,
      `payerOpenId`, `duplicateRequest`.
- **Answer:** HTTP 200 with `{"returnCode":"SUCCESS","returnMessage":null}`. With
  `"FAIL"`, Binance retries. A failed delivery is retried **up to 6 times**.
- Binance's FAQ warns that `bizId` exceeds JavaScript's safe integer range, so the body
  should be handled as text.

### A.8 Binance's published examples (FAQ)

- **RSA (webhook).** Timestamp `1611232922428`, nonce
  `5RhaTrZPhknNv0kDSA2UQ67cPMVNS4sA`. The body is the compact JSON in the FAQ: sha256 of
  its UTF-8 bytes is `675781a83b5af920b02c92dd98085835b2e1efd3ad22dfca9c2d8861a6627b2a`.
  With the 1024-bit public key printed in the FAQ, the signature
  `VtniwOFAi4oBKFnvHhY6UZ+wPARf7+yWVbE61Hc7JVdRgqKJ40Yk9k5Gb2Y0S0VLUYOOOhUNUsD7R8GDEr6WH84sAEf8bXa1xYMiyjgeGleTg1MxRJCtrHcxMeMCEXPWmKTeLhn6O+cdvDGq4ZpcTTiQnEvk5xHPcxFrBT637zg=`
  **verifies** (checked in this spec session with `cryptography`). Tests may embed this
  example as a second oracle. The body and key are in the sources file §2.
- **HMAC (request).** Timestamp `1611232922428`, the same nonce, secret
  `uahr4nhailyq55yubuhuncnprfac73bcbz2qfafsevic1jruwunioxtoaozy122f`, and the compact
  body in the FAQ. The FAQ gives the signature `253B9241C7331C0F…89FD9F`. HMAC-SHA512
  over the documented payload gives
  `C1F7A336D5E6A100DD31F41669895D99C24A3A4D4F96DB6389761CB2CDD37FA2F6D106A24DB048B4989005E85EADEA392CD866902736D3D276BDC44C49DD00FC`
  instead. No variant tried matched Binance's value: pretty-printed body, no final LF,
  CRLF, SHA-256. **Do not use Binance's HMAC example as an oracle** (Q5). Our H vectors
  follow the documented algorithm.

### A.9 Fiat currencies (`fiatCurrency`), snapshot

Binance's Create Order page links a public list. Read 31 December 2026 (sha256 in the
sources file), it has 107 entries, with `USD` three times. The distinct codes are:

`AED AFN ALL AOA ARS AUD AZN BAM BDT BHD BIF BND BOB BRL BSD BWP BZD CAD CDF CHF CLP CNY COP CRC CVE DJF DOP DZD EGP ERN EUR GBP GHS GMD GNF GTQ HKD HNL HTG IDR INR IQD JMD JOD JPY KES KGS KHR KMF KWD KYD KZT LAK LBP LKR LRD LYD MAD MDL MGA MKD MMK MNT MRU MWK MXN MZN NAD NIO NPR NZD OMR PAB PEN PGK PHP PKR PYG QAR RSD RUB RWF SAR SDG SGD SOS THB TJS TMT TND TRY TTD TWD TZS UAH UGX USD UZS VES VND XAF XOF YER ZAR ZMW`

The snapshot is a module constant with this date in a comment. R20's extra codes cover
later additions.

### A.10 Test facilities

- Binance's API pages describe **no sandbox**; the only host is production.
- The merchant site's getting-started page offers a "trial account" for testing through
  its onboarding page. It was not opened further, because that needs registration.
- The FAQ's examples (A.8) are the only published test data.

## Appendix B — Our signature vectors (throwaway keys)

Made on 31 December 2026 in this spec session. The HMAC secret is the fixture's, which
is fictional. The RSA key was generated for this purpose. Its private half was never
written to disk and is gone, so the vectors can only be **verified**. Tests that need to
**sign** webhooks make their own key at test time (standards/testing.md §6). Every body
below is exact: compact JSON, UTF-8. The `\"` in W bodies are literal backslash and
quote characters inside the `data` string.

**HMAC-SHA512 requests**, secret
`k3vq9xw2mzt7rbn4ydh8csj5pfla6ge0uoi1qwertyzxcvbnmasdfghjklpoiuyt`:

```text
H1 create order (fiat DOP)
timestamp: 1798700000000
nonce:     AbCdEfGhIjKlMnOpQrStUvWxYzAbCdEf
body:      {"env":{"terminalType":"WEB"},"merchantTradeNo":"OES1S00042Z17","fiatAmount":1180.00,"fiatCurrency":"DOP","description":"Panadería Ficticia del Caribe: S00042","goodsDetails":[{"goodsType":"01","goodsCategory":"Z000","referenceGoodsId":"S00042","goodsName":"Pedido S00042"}],"returnUrl":"https://tienda.example.do/payment/binance_merchant/return?ref=OES1S00042Z17","cancelUrl":"https://tienda.example.do/payment/binance_merchant/return?ref=OES1S00042Z17","passThroughInfo":"S00042","webhookUrl":"https://tienda.example.do/payment/binance_merchant/webhook"}
body sha256: ff2de325b9093e33ff75a917490929ff04ac1b54f7fa18585dc4fcbcc971f8ba
signature: F9006753B19FE789BE25DADE91B8E54A5A38FB7A128705D11D16EDD12263F45F90F24295EFAECCF28D2CB249BCFAF2C369A350D02CAA0C9757EE7BCBFEAEA8C5

H2 query order
timestamp: 1798700060000
nonce:     ZyXwVuTsRqPoNmLkJiHgFeDcBaZyXwVu
body:      {"merchantTradeNo":"OES1S00042Z17"}
body sha256: 423967b50b5a4a25d5230c74f7d39a9ea2f25374be9b288f2f65abb876875e8e
signature: B36439D68ACAECD98AE64081334EE145C70B9F1A39E527CAFEE1AE219D434EC90EE005F6887EAC650D26370019AA79D9AC03CB72D75D937D40B26E886677F03B

H3 query new certificates (empty object)
timestamp: 1798700120000
nonce:     QwErTyUiOpAsDfGhJkLzXcVbNmQwErTy
body:      {}
body sha256: 44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a
signature: FB0C5DCBD78032AF027122F351F46E3199E425268948628542DFE58DAFB56D05DF7DF0DABE1B15F29EA4EDCF08CD380C56E621B18095EE3283856EA61BEB59E1

H4 partial refund
timestamp: 1798700600000
nonce:     LkJhGfDsAzXcVbNmQwErTyUiOpLkJhGf
body:      {"refundRequestId":"OES1R21","prepayId":"390000000000000017","refundAmount":4.79674796,"refundReason":"Reembolso R-S00042","webhookUrl":"https://tienda.example.do/payment/binance_merchant/webhook"}
body sha256: a725bee6fc5cf9eb4024ef7a1a36aff55555cb4ba6f529c795aa05ded5e3b09a
signature: 0CE9B6608A8C8430EFDFBC17ECA5EAE3E0EE29FE058DB2A5384DEA8F194EFEFE538BD1D3DE9D277192DC97454E334313E3F38D1F30271FA7765E6EDAAE7559FE
```

H1's `description` contains `í` (UTF-8 `C3 AD`). A signer that escapes it as `\u00ed`
gets a different signature, which is the point of including it.

**RSA-SHA256 webhooks.** Public key:

```text
-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAnbFKiVpTBBsD0Uce09E4
IY7TUmeeW1REFiyILSJ8EpZEqaKGC8oDNpu7ASj1hBQRzflgAd4sg8KAlGbebHPf
xEkUqRwXhRgxsoKDVr86/NEl2ER4taCtx05MO6u/I4MSlCSJTxHg+uz3EG5vU5y/
GWEAufcYJDaO9LwC5MfMRz0tCq9keY4VYYSrMElVuVUSpDA0CGtepcjVkRkgjNfY
mXnNwInk4hiPbGgalkNTQnJRmY7IsQ0m53IfATLti+Bd391uP8Xh8ukjDn+ELBug
cQlXB7FKsoZyCbnp7Y23pTg78WU0D838ProdDsMJ1zzRi1gkb9YtbRo5vCXBVbWX
6QIDAQAB
-----END PUBLIC KEY-----
```

```text
W1 PAY_SUCCESS
timestamp: 1798700300000
nonce:     MnBvCxZlKjHgFdSaPoIuYtReWqMnBvCx
body:      {"bizType":"PAY","data":"{\"merchantTradeNo\":\"OES1S00042Z17\",\"productType\":\"Others\",\"productName\":\"Pedido S00042\",\"transactTime\":1798700290000,\"tradeType\":\"WEB\",\"totalFee\":19.18699187,\"currency\":\"USDT\",\"transactionId\":\"M_P_900000000000000001\",\"openUserId\":\"f1c2a3b4c5d6e7f8a9b0c1d2e3f4a5b6\",\"commission\":0.19186992,\"paymentInfo\":{\"payMethod\":\"funding\",\"paymentInstructions\":[{\"currency\":\"USDT\",\"amount\":19.18699187,\"price\":1}],\"channel\":\"DEFAULT\"}}","bizIdStr":"390000000000000017","bizId":390000000000000017,"bizStatus":"PAY_SUCCESS"}
body sha256: 811529346124576b8d7792c7d10604b99aab1b214a12802f3246d29831c89dd9
signature: IQby0hCJjZ7DLiJxhxjLt3qI3XpDSuIgIcuFH8whcJH7KA02GJClrjub4Z+27KocTn27RII6G2We8U5qpfjb1Ciu1Rde/fMeYiJt+N6D1Lubtjeym+w2JKqM/bXcfrZTKDvkwbkek5sp+SQdViJnvqqAiusG3lxfxyFHyxfLVzL7k29BVSsKUUhxNTDc1B0qXY9FTZSaDXmNy+mb5cFlLRSPx8nf2UrXm0iT57AngRA2jp324cRXz4VSBtBd2f4I1C8ssFxaPMxrHUVywcWhVOvShyKF73vVf1T9X6czANXVXxhlmw2PG9MsO84jg2Airx4LEEDewKf2c1KBdDOk1g==

W2 PAY_CLOSED
timestamp: 1798700400000
nonce:     PlOkMiJnUhBygVtFcRdXeSzWaQpLoKmI
body:      {"bizType":"PAY","data":"{\"merchantTradeNo\":\"OES1S00043Z18\",\"productType\":\"Others\",\"productName\":\"Pedido S00043\",\"transactTime\":1798700390000,\"tradeType\":\"WEB\",\"totalFee\":8.50000000,\"currency\":\"USDT\",\"commission\":0}","bizIdStr":"390000000000000018","bizId":390000000000000018,"bizStatus":"PAY_CLOSED"}
body sha256: 0627ef3e5a20e4e06dc4e27ac345db166f39452ede788edb58307276fe9a9357
signature: aO17XZqJVA5qC7vlJJRSpFZEFvMngGdQ9eFgsez8IyoaaXDOvY220yxGh+AwF76ozMNA4pIqhYZO3MUwbIqOuLtMHmYSjHRLl9VzXpvPTqMcLhPtIM33PoPFB00Nf/wKmEi7+MAIVbNtD+C1R4gJEl/vUvRovVjlWS0nNtsedzDB45UOAf9e0hYp3QTODgA1K37cLkeFNVf4mSpswrXN30nnJz4N+7Mv0EvDoO7kUWM/PI/yP+YFACEbx7Dxdod9UlXdjoDnr88ROU4d4w+6ueD6lcZSbtp8ox3byoRKveedy0H85CXw8F3IC3Cqt1/TF/5N6Rfbbl6P3qDx36yskw==

W3 REFUND_SUCCESS
timestamp: 1798700500000
nonce:     QaZwSxEdCrFvTgByHnUjMiKoLpQaZwSx
body:      {"bizType":"PAY_REFUND","data":"{\"merchantTradeNo\":\"OES1S00042Z17\",\"totalFee\":19.18699187,\"transactTime\":1798700490000,\"refundInfo\":{\"orderAmount\":\"19.18699187\",\"duplicateRequest\":\"N\",\"payerOpenId\":\"0a1b2c3d4e5f60718293a4b5c6d7e8f9\",\"prepayId\":\"390000000000000017\",\"refundRequestId\":\"OES1R21\",\"refundedAmount\":\"4.79674796\",\"remainingAttempts\":9,\"refundAmount\":\"4.79674796\"},\"currency\":\"USDT\",\"commission\":0,\"openUserId\":\"f1c2a3b4c5d6e7f8a9b0c1d2e3f4a5b6\",\"productType\":\"Others\",\"productName\":\"Pedido S00042\",\"tradeType\":\"WEB\"}","bizIdStr":"390000000000000017","bizId":390000000000000017,"bizStatus":"REFUND_SUCCESS"}
body sha256: e1ccad415d5788c46c539db93679abc0288ee9206e5beec5c2abba2048d6af3d
signature: eGOYtNm0jcocXeZ7gt3BrWAUCOecv27WVMWZaepjPJHnZhMl1K9bM50C2C8bjMCIr/r7Kh8xnh89SoqmXXRoo1Ub8LzQf9L3VpdZnh+BOTMJ7cPVx13BDwxNc9K+svuIsN3nC1lBObkErKh0XtB1D85XlxU8MAmxTRLH26YVmC30CCsJTYFahb2vbXLhl7WFDwQ+AvNtqEIAatrX1xMklw5I3nr6RUNbZ0zeP2W7hDyZsj7LeVuC8btU1B0MwexlV1gMhil2M6ESUctMb7rFnaab1D6MBesPkCmibTfPD39KTczlHnlwNZ+FfvzFLOvWzm7iEwEvDuXtakxHv3I3dw==
```

Negative case: W1's signature does **not** verify over W1's body with the first
`19.18699187` changed to `19.18699188` (that body's sha256 is
`5222fdbf3d5f049ce72240540b24550b70df7dfade90f18c1aadf807c61bdb1b`).
