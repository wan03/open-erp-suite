---
module:
  account_crypto_ledger, payment_crypto_receipt, account_crypto_conversion,
  account_crypto_conversion_kraken, account_crypto_reconcile,
  payment_btcpayserver_crypto_receipt, payment_binance_pay_crypto_receipt
status: ready
spec_session: 2d682c26-4cca-44dc-b79e-9d915ccb44ed
date: 2026-12-31
---

# Holding or converting received crypto, with its accounting

## Purpose

A business that takes crypto from its customers has to decide, coin by coin, whether it
keeps what it receives or sells it straight away for money, and its books must be right
in both cases. Today a Community 19.0 database can take a crypto payment through a
payment provider, but the payment is booked as if it were money in the document's
currency: nothing records how many coins came in, what they cost, where they are, what
they are worth at the end of the month, or what was gained or lost when they were sold,
spent or refunded.

This spec covers issue #219. It gives the business:

- a sub-ledger of coins by place (own wallet, processor balance, exchange account), with
  lots, cost, carrying amount and tax basis, and the journal entries for every movement
  (section B to D);
- accounting and tax choices that vary by country, made once at setup by the business
  and its accountant, recorded with who chose and when, and never picked silently
  (section C);
- a per-coin choice to hold or to convert, and a small conversion engine with rules,
  limits, a dry-run mode, two-person control and a full log, behind an interface that
  exchange connectors implement (sections E to G);
- a first connector, for Kraken, specified field by field (section H);
- reports and an accountant's file of every movement (section I);
- reconciliation with what BTCPay Server, Binance Pay and the exchange report (section
  J).

Users: the **treasury manager** (decides hold or convert, runs conversions, reconciles),
the **accountant** (chooses the policies with the business, reads the reports, runs the
period-end remeasurement), and the **treasury administrator** (connects exchange
accounts and turns selling on). Salespeople and customers see nothing new.

"(our design)" marks behaviour that no source prescribes and that this spec chose.
"Community" means Odoo Community 19.0 as shipped in the `odoo` 19.0 Python package used
by our test container; where the spec relies on its behaviour it names the file.

## Terms

| Term (English)   | Término en pantalla (es)   | Meaning                                                                                                                                                                                              |
| ---------------- | -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Coin             | Criptoactivo               | A crypto asset the business can hold: BTC, USDT, XMR… One coin is one asset whatever network carries it (USDT on Tron and USDT on Ethereum are the same coin).                                       |
| Network          | Red                        | The chain or layer a movement uses: `bitcoin`, `lightning`, `monero`, `tron`, `ethereum`, `bsc`, `solana`, `polygon`, `internal` (a book transfer inside one provider).                              |
| Atomic unit      | Unidad mínima              | The smallest unit of a coin: 10⁻⁸ BTC (satoshi), 10⁻⁶ USDT, 10⁻¹² XMR (piconero). Quantities are stored as whole numbers of atomic units.                                                            |
| Place            | Ubicación                  | Where coins of one coin are held: an own wallet (BTCPay store wallet, Lightning node), a processor balance (Binance Pay funding wallet), an exchange account (Kraken), or a swap service in transit. |
| Lot              | Lote                       | A quantity of one coin acquired at one time at one place, with its cost, carrying amount, tax basis and acquisition time.                                                                            |
| Movement         | Movimiento                 | One line of the sub-ledger: coins in or out of a place, with value, the lots it used, gain or loss, and the journal entry that books it.                                                             |
| Cost             | Costo                      | Company-currency amount paid for a lot (fair value when it was received).                                                                                                                            |
| Carrying amount  | Valor en libros            | Cost plus or minus remeasurement adjustments still attached to a lot.                                                                                                                                |
| Tax basis        | Base fiscal                | The amount the tax report uses as cost. Equal to cost, except when the tax policy carries the basis over through a crypto-to-crypto swap (R33).                                                      |
| Fair value       | Valor razonable            | Quantity × price of the coin at a time, converted to the company currency, from a recorded price (R14).                                                                                              |
| Remeasurement    | Revaluación de cierre      | The period-end adjustment of carrying amounts to the chosen measurement (R29).                                                                                                                       |
| Policy           | Política contable y fiscal | The set of accounting and tax choices of a company (section C), versioned, each choice with its source, chooser and time.                                                                            |
| Hold / convert   | Mantener / Convertir       | The per-coin choice made by the business for what it receives (R45).                                                                                                                                 |
| Connector        | Conector                   | A module that implements the conversion interface (section F) for one exchange or swap service.                                                                                                      |
| Exchange account | Cuenta de exchange         | One account of the business at an exchange, with its API key, its places and its limits.                                                                                                             |
| Conversion       | Conversión                 | One sale of one coin for a target asset through a connector, from quote to final state.                                                                                                              |
| Dry run          | Simulación                 | A mode in which conversions are quoted and logged, but no order reaches the exchange (R56).                                                                                                          |
| Change request   | Solicitud de cambio        | A pending change to a protected setting that a second person must approve (R62).                                                                                                                     |
| Statement        | Extracto de la fuente      | A set of rows reported by a source (BTCPay, Binance Pay, an exchange) for a place and a time range, to reconcile against movements (section J).                                                      |

---

## A. Modules, order of work and what is assumed of the other issues

### A.1 Modules

| #   | Module                                | What it does                                                                                                                   | `depends`                                                       |
| --- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- |
| M1  | `account_crypto_ledger`               | Coins, places, prices, lots, movements and their journal entries; policies; manual operations; remeasurement; reports; export. | `account`                                                       |
| M2  | `payment_crypto_receipt`              | Turns a done payment transaction paid in crypto into a receipt movement; per-coin hold or convert choice; refunds in crypto.   | `account_payment`, `account_crypto_ledger`                      |
| M3  | `account_crypto_conversion`           | Exchange accounts, the connector interface, conversion rules, limits, dry run, two-person control, the log, the scheduler.     | `account_crypto_ledger`                                         |
| M4  | `account_crypto_conversion_kraken`    | The Kraken connector (section H).                                                                                              | `account_crypto_conversion`                                     |
| M5  | `account_crypto_reconcile`            | Statements from sources (file import and connector pull), matching against movements, differences, balance checks.             | `account_crypto_ledger`                                         |
| M6  | `payment_btcpayserver_crypto_receipt` | Glue: reads what BTCPay reports for a transaction (coin, rate, payments, fees) for M2, and BTCPay rows for M5. Auto-installed. | `payment_btcpayserver`, `payment_crypto_receipt`                |
| M7  | `payment_binance_pay_crypto_receipt`  | Glue: the same for Binance Pay. Auto-installed.                                                                                | the Binance Pay provider module (A.3), `payment_crypto_receipt` |

Common facts (our design unless noted):

- **R1.** Names follow `standards/naming.md`: `<area>_<what>`, none contains "Odoo" or
  equals an Odoo Enterprise app name. No OCA module and no PyPI package
  `odoo-addon-<name>` uses these names (sources file, section 6). Each implementation PR
  adds its line to `docs/module-names.md`.
- **R2.** Licence **LGPL-3** for M1 to M5: they depend on Community only. M6 and M7 take
  the licence that their provider dependency forces (`standards/licences.md`: AGPL-3 if
  the provider module is AGPL-3). Author "open-erp-suite contributors", development
  status Alpha, version `19.0.1.0.0`, `readme/` with DESCRIPTION.md, USAGE.md,
  CONTRIBUTORS.md (and CONFIGURE.md for M1, M3, M4), tests in `tests/`, `CLEANROOM.md`
  naming this spec.
- **R3.** No new Python library. HTTP calls use `requests` (already a Community
  requirement); signatures use `hashlib`, `hmac` and `base64` from the standard library.
  Decimal arithmetic uses the standard `decimal` module (R10).
- **R4.** Every user-visible string is ours, translatable, and has a Spanish (`es`)
  translation shipped in `i18n/es.po`. The Spanish wording of menus, fields, states,
  buttons and messages given in this spec is the wording to ship; English source strings
  are the "Term (English)" column or the English text next to each Spanish string.
- **R5.** No test reaches a real exchange, processor or blockchain. Every HTTP call of
  M3, M4, M5, M6 and M7 goes through one method per module (`_crypto_http_request`) that
  tests replace with a fake server following the published protocol (section K). When
  Odoo runs with `--test-enable`, that method raises instead of opening a connection
  unless a test has replaced it (R89).

### A.2 Order of work and what can run at the same time

| Step | Issue to open                                                                                | Needs merged first                                   | Can run at the same time as |
| ---- | -------------------------------------------------------------------------------------------- | ---------------------------------------------------- | --------------------------- |
| 1    | M1 `account_crypto_ledger` (sections B, C, D, I)                                             | nothing                                              | —                           |
| 2a   | M2 `payment_crypto_receipt` (section E)                                                      | step 1                                               | 2b, 2c                      |
| 2b   | M3 `account_crypto_conversion` (sections F, G)                                               | step 1                                               | 2a, 2c                      |
| 2c   | M5 `account_crypto_reconcile` (section J)                                                    | step 1                                               | 2a, 2b                      |
| 3a   | M4 `account_crypto_conversion_kraken` (section H)                                            | step 2b                                              | 3b, 3c                      |
| 3b   | M6 `payment_btcpayserver_crypto_receipt` (E.4, J.4)                                          | step 2a, step 2c, and the 19.0 port of BTCPay (A.3)  | 3a, 3c                      |
| 3c   | M7 `payment_binance_pay_crypto_receipt` (E.5, J.5)                                           | step 2a, step 2c, and the Binance Pay provider (A.3) | 3a, 3b                      |
| 4    | Next connectors: Gemini, Binance Convert, a swap service for XMR (section H.4, not in scope) | step 2b                                              | —                           |

Step 1 is the only blocker. M4's tests need only M3, so step 3a can start as soon as 2b
is merged. M5 can be written before M6 and M7: its file import (J.3) covers the three
sources without them.

### A.3 What this spec assumes of the related issues

The issue names four pieces of work running at the same time. This spec does not specify
them; it relies on the following, and each glue module is the only place that touches
them.

1. **BTCPay provider port (`payment_btcpayserver` on 19.0).** Assumed: a
   `payment.provider` with code `btcpayserver`; a `payment.transaction` per BTCPay
   invoice, in the document's currency, whose `provider_reference` is the BTCPay invoice
   id; the transaction goes to `done` when BTCPay reports the invoice `Settled`; the
   provider can call BTCPay's Greenfield API with the store's API key through a method
   M6 can reuse. M6 needs, per transaction, the response of
   `GET /api/v1/invoices/{invoiceId}/payment-methods` (section E.4). If the port does
   not keep the store id and API key in a reusable way, M6 adds a read-only call of its
   own with the provider's credentials.
2. **Crypto coins and places to pay with BTCPay (spec in progress).** Assumed: it
   decides which coins and payment methods BTCPay offers (BTC on-chain, BTC Lightning,
   XMR through the Monero plugin, others). This spec only needs each BTCPay payment
   method to map to one coin and one network, which M6 does from the method's `currency`
   and `paymentMethodId` (E.4). Coins it adds beyond BTC, USDT and XMR are added as coin
   records (R6) with no code change.
3. **"Charge" action on opportunities, quotations and contacts (spec in progress).**
   Assumed: it creates ordinary payment transactions linked to invoices or orders. M2
   treats them like any other transaction; nothing here depends on it.
4. **Binance Pay provider (spec in progress).** Assumed: a provider module (its
   technical name is not known yet; this spec calls it "the Binance Pay provider module"
   and M7 depends on it); a `payment.transaction` per Binance Pay order with
   `provider_reference` = `prepayId`; the order query response
   (`POST /binancepay/openapi/v2/order/query`) and the payment notification are
   available to M7 (fields in E.5). Open question Q8 asks for the name.

---

## B. How each coin is represented in the books

### B.1 Options compared

The issue asks to compare three representations. Facts about Community come from its
source (sources file, section 5).

| Option                                                       | What works in Community 19.0                                                                                                                                                                                                             | What does not                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **1. Each coin as a currency** (`res.currency`)              | Journal items carry an amount in the coin (`amount_currency`); a journal and an account can be fixed to the coin; payments in the coin; automatic exchange differences on reconciliation.                                                | The currency code is `Char(size=3)`, so `USDT` cannot be stored. `rounding` is `Float(digits=(12, 6))`: the smallest step is 0.000001, so satoshis (10⁻⁸) and piconeros (10⁻¹²) are lost. Rates are one per **day** (`res.currency.rate.name` is a `Date`), but a coin's price moves within the day and each receipt has its own rate. Community posts exchange differences on reconciliation as if the coin were money; the IFRS Interpretations Committee concluded in 2019 that a crypto holding is not cash and not a financial asset but an intangible asset or inventory, so currency revaluation rules do not fit. No lots, so no FIFO, no specific identification, no holding period. |
| **2. Each coin as a stockable product with lots**            | Lots, quantities by location, inventory valuation on stock moves.                                                                                                                                                                        | Needs the Inventory app and warehouses for money-like assets. Quantities use one database-wide precision (`decimal.precision` "Product Unit", used by `stock.move.product_uom_qty`), shared with every real product, so 8 or 12 decimals for coins would change every product. Receipts from payment providers and sales to exchanges have no stock document to hang on. Remeasurement to fair value is not a Community feature.                                                                                                                                                                                                                                                              |
| **3. A plain account per coin and place, plus a sub-ledger** | Ordinary `account.move` entries in the company currency; accounts and journals the accountant already controls; reconciliation of the provider's outstanding-receipt line with Community's own matching (`account.move.line.reconcile`). | The general ledger does not know quantities; they live in the sub-ledger, which must be kept exactly in step with the entries (R22).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                          |

### B.2 Choice

- **R6.** **Option 3 is used** (our design): each coin is a record of our own coin
  model; each place has a holding account (an ordinary `account.account`); our
  sub-ledger keeps quantities, lots, prices, gains and links; every movement that
  changes a value posts one balanced `account.move` in the company currency, and every
  journal item that touches a holding account is linked to the movement that caused it.
  No coin is ever created as a `res.currency`, and the module refuses to use a holding
  account that has a foreign `currency_id` set (error "La cuenta de un criptoactivo no
  puede tener una moneda: el saldo en unidades se lleva en el submayor." / "A crypto
  holding account cannot have a currency: quantities are kept in the sub-ledger.").
- **R7.** **Holding accounts are not cash.** When a place's holding account has type
  `asset_cash` the form shows a warning (not a block, so the accountant decides): "Según
  la decisión del Comité de Interpretaciones de las NIIF de junio de 2019, una tenencia
  de criptoactivos no es efectivo. Revise el tipo de esta cuenta con su contador." The
  default account type proposed for new holding accounts is `asset_current`.
- **R8.** **Coins ship as data**, editable: BTC (Bitcoin, 8 decimals), USDT (Tether USD,
  6 decimals) and XMR (Monero, 12 decimals), with `noupdate="1"`. The business can add
  coins (code up to 10 characters, upper case letters and digits; decimals 0 to 18).
- **R9.** **Quantities are exact.** A quantity is stored as a whole number of atomic
  units in a `Char` field holding only digits and an optional leading minus sign (Odoo's
  `Integer` is a 32-bit column and its `Float` is read back as a binary float, see
  sources file, section 5). A stored `Float` with digits `(36, 18)` mirrors it for
  display, search and grouping only; no computation reads the mirror.
- **R10.** **Arithmetic** on quantities uses Python integers of atomic units; prices and
  values use `decimal.Decimal` with 28 significant digits; company-currency values are
  rounded half-up to the company currency's rounding when a movement is posted. When a
  lot is split, the part taken gets `round(remaining value × taken / remaining)` and the
  part left keeps the difference; when a lot is emptied, the last part takes all that is
  left, so no residue remains (our design).

---

## C. Policies: the accounting and tax choices of a company

The rules differ by country and by the business's own decisions (the IFRS
Interpretations Committee allows IAS 2 or IAS 38 depending on how the coins are held; US
GAAP since ASU 2023-08 requires fair value through net income for in-scope crypto
assets; the IRS lets the taxpayer identify units and otherwise applies first in, first
out, wallet by wallet since 2025; DGII's published answers tax the gain when crypto is
turned into money). The module therefore never picks a policy silently.

### C.1 The policy record

- **R11.** Each company has **policy versions** (`account.crypto.policy`). A version has
  an effective date and the choices of C.2, each stored with: the option chosen, the
  source the option shows (C.3), the user who chose it, the date and time it was chosen,
  and a free note. Versions are never edited once a movement has been posted under them;
  a change creates a new version from a later date (our design).
- **R12.** **No posting without a policy.** Until a company has a confirmed policy
  version, every action that would post a movement raises "Antes de registrar
  movimientos de criptoactivos, la empresa debe elegir su política contable y fiscal
  (Contabilidad ‣ Configuración ‣ Criptoactivos ‣ Política)." The setup form has no
  preselected option for any choice: each radio starts empty, and "Confirmar política"
  stays disabled until every choice has an option (our design, from the issue).
- **R13.** Confirming a version, or creating a new one, is a protected change (R62):
  with the two-person rule on, it needs a second approver.
- **R14.** **Prices.** Every value that is not a cost already known (a remeasurement, a
  fee paid in coins, a payment to a supplier) uses a **price record**: coin, quote
  currency (a `res.currency`), price, time (UTC, to the second), source (one of:
  processor, exchange fill, exchange ticker, manual) and reference (processor invoice
  id, order id, or the name of the user who typed it). A movement stores the price
  record it used. Prices typed by hand need the treasury manager group.

### C.2 The choices

| #   | Choice (es label)                                                                                   | Options (stored value — es label)                                                                                                                                                                                                                                                                                                                                               | Effect                                                  |
| --- | --------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------- |
| P1  | Método de costo                                                                                     | `fifo` — Primero en entrar, primero en salir; `average` — Costo promedio ponderado; `specific` — Identificación específica                                                                                                                                                                                                                                                      | Which lots and what cost a disposal takes (R24–R26).    |
| P2  | Orden permanente para identificación específica (only when P1 = specific)                           | `fifo` — Más antiguo primero; `lifo` — Más reciente primero; `hifo` — Costo más alto primero; `lofo` — Costo más bajo primero                                                                                                                                                                                                                                                   | Lots used by automatic disposals (R26).                 |
| P3  | Agrupación de lotes                                                                                 | `place` — Por ubicación (billetera o cuenta); `company` — Por empresa (todas las ubicaciones juntas)                                                                                                                                                                                                                                                                            | Which lots a disposal can take (R24).                   |
| P4  | Medición posterior                                                                                  | `cost` — Costo, sin ajustes de cierre; `cost_impairment` — Costo menos deterioro; `revaluation` — Revaluación con superávit en patrimonio; `fair_value_pl` — Valor razonable con cambios en resultados; `inventory_nrv` — Inventario al menor entre costo y valor neto realizable; `broker_fv_less_costs` — Inventario de intermediario a valor razonable menos costos de venta | Period-end entries (R29–R31), carrying amount.          |
| P5  | Revertir deterioros hasta el costo (only for `cost_impairment`)                                     | `yes` — Sí; `no` — No                                                                                                                                                                                                                                                                                                                                                           | R30.                                                    |
| P6  | Costos de venta estimados, % (only for `inventory_nrv`, `broker_fv_less_costs`)                     | a percentage from 0 to 10 with 2 decimals                                                                                                                                                                                                                                                                                                                                       | R30.                                                    |
| P7  | Al vender bajo revaluación, trasladar el superávit a resultados acumulados (only for `revaluation`) | `yes` — Sí; `no` — No                                                                                                                                                                                                                                                                                                                                                           | R31.                                                    |
| P8  | Momento de la ganancia fiscal                                                                       | `each_disposal` — En cada disposición (venta, permuta, pago o comisión); `on_money` — Solo al convertir en dinero                                                                                                                                                                                                                                                               | Tax figures in reports (R33).                           |
| P9  | Clasificación de la ganancia fiscal (label only)                                                    | `capital` — Ganancia de capital; `ordinary` — Renta ordinaria; `undecided` — Sin definir (consultar)                                                                                                                                                                                                                                                                            | Shown on the tax report header; no computation changes. |
| P10 | Días para largo plazo                                                                               | a whole number of days, default proposal **365** shown as a suggestion, not filled in                                                                                                                                                                                                                                                                                           | Holding-period column (R81).                            |
| P11 | Precio de cierre                                                                                    | `connector_ticker` — Precio del exchange a la hora de corte; `manual` — Precio ingresado por el usuario                                                                                                                                                                                                                                                                         | Where remeasurement prices come from (R29).             |
| P12 | Hora de corte                                                                                       | a time of day (default proposal 23:59:59) in the company's time zone                                                                                                                                                                                                                                                                                                            | R29.                                                    |

Every option has a one-line explanation in the form, written in our own words, and the
source of C.3. The accounts each choice needs are on the policy too (C.4).

### C.3 Sources shown with each option

The sources file has the URL, date and hash of each. What each one says, in our words:

- **IFRS Interpretations Committee, agenda decision "Holdings of cryptocurrencies",
  June 2019.** A holding of a cryptocurrency (as defined there) is not cash and not a
  financial asset; it is an intangible asset under IAS 38, unless it is held for sale in
  the ordinary course of business, in which case IAS 2 (inventories) applies; a
  broker-trader may measure at fair value less costs to sell (IAS 2.3(b)). Shown with P4
  options `cost_impairment`, `revaluation`, `inventory_nrv`, `broker_fv_less_costs`. The
  IAS 38 cost and revaluation models and the IAS 2 lower of cost and net realisable
  value rule are standard textbook content (allowed source §1.6), cited by paragraph
  only: IAS 38.74 (cost model), IAS 38.75–87 (revaluation model, active market needed,
  surplus in equity, decreases first against surplus, transfer of surplus on disposal
  allowed), IAS 36 (impairment, reversal up to the amount before impairment), IAS 2.9,
  2.28–2.33 (write-down to net realisable value, reversal limited to the write-down).
- **FASB ASU 2023-08 (Subtopic 350-60), as summarised by the AICPA's Journal of
  Accountancy (July 2024).** For fiscal years starting after 15 December 2024, in-scope
  crypto assets are measured at fair value each period, with changes in net income;
  before, they were indefinite-lived intangible assets at cost less impairment. Shown
  with P4 `fair_value_pl` and `cost_impairment`. (FASB's own site refused our request;
  open question Q11.)
- **IRS, "Frequently asked questions on virtual currency transactions"** (questions 6,
  9, 13, 14–16, 26, 38–41). Receiving crypto for goods or services is income at fair
  market value in US dollars when received, and that value is the basis; selling,
  exchanging or paying with it is a disposal with gain or loss; held more than one year
  is long term; units may be specifically identified, otherwise first in, first out;
  transfers between one's own wallets are not taxable. Shown with P1, P2, P8
  `each_disposal`, P10.
- **IRS, Notice 2014-21.** Virtual currency is property for US federal tax purposes.
  Shown with P8 `each_disposal`.
- **IRS, Rev. Proc. 2024-28.** From 1 January 2025, basis is allocated wallet by wallet
  (account by account), with standing orders for specific identification. Shown with P2
  and P3 `place`.
- **DGII, consultas técnicas of October 2021 (G. L. 2692), October 2023 (G. L. 3667) and
  September 2024 (G. L. 4217).** Crypto assets are not legal tender and not foreign
  currency under the Dominican exchange regime (citing the Constitution, arts. 228–230,
  and Ley 183-02, art. 24, and the Banco Central's notices of 2017 and 2021); when the
  amounts in the wallet are converted into money recognised in the country, the income
  is taxable under arts. 267, 268 and 297 (and 296) of the Código Tributario; there is
  no specific register or form. Shown with P8 `on_money` and P9 `ordinary`.
- **Ley 30-26 (18 June 2026) and the published draft of its regulation (art. 18).** The
  draft regulation defines "bienes digitales y criptoactivos" for art. 289 of the Código
  Tributario (capital assets), which the law amended according to the secondary sources
  in the sources file. We could not read the law's own text (a scanned PDF); shown with
  P9 `capital` with the note "verifique el texto oficial" (open question Q10).
- **"Not prescribed by the sources above."** Shown with P4 `cost` and P3 `company`:
  allowed because some businesses' accountants use it, and the business takes the
  choice.

### C.4 Accounts on the policy

- **R15.** The policy names these accounts (all required before confirming, except those
  its P4 option does not use): realised gain (type `income_other`), realised loss
  (`expense_other`), fees paid in coins (`expense`), remeasurement adjustment (a
  contra-asset account, `asset_current` or `asset_non_current`), remeasurement loss
  (`expense_other`), remeasurement gain or reversal (`income_other`), revaluation
  surplus (`equity`, only `revaluation`), retained earnings for the surplus transfer
  (`equity`, only when P7 = yes), crypto refund difference (R47), network-fee surcharge
  income (R43), and the journal for crypto entries (type `general`, our default name
  "Criptoactivos", code `CRIP`). One set per company; a place may override the holding
  account only (R16).

---

## D. Sub-ledger: places, lots, movements and their entries (M1)

### D.1 Places and lots

- **R16.** A **place** has: name, company, coin, kind (`own_wallet` — Billetera propia,
  `processor` — Saldo en procesador de pagos, `exchange` — Cuenta en exchange, `swap` —
  Servicio de intercambio), network, a public reference (address, account label or store
  id; never a secret), holding account, active flag. A place holds one coin. Its balance
  is the sum of its posted movements' quantities and is never negative (R22).
- **R17.** A **lot** has: place, coin, acquisition time, original quantity, remaining
  quantity, cost and remaining cost, carrying adjustment (remaining), revaluation
  surplus (remaining, only `revaluation`), tax basis and remaining tax basis, origin
  movement, parent lot (when it came from a transfer or a split), state (`open`,
  `closed`). Lots are created only by movements; nobody edits them by hand.
- **R18.** **Transfers keep lots.** Moving coins between two places of the same company
  (own wallet to exchange, for example) is not a disposal: each lot used at the source
  gives a lot at the destination with the same acquisition time, cost, carrying
  adjustment and tax basis in proportion, and a parent link (IRS question 38: transfers
  between one's own wallets are not taxable). A journal entry moves the carrying amount
  between the two holding accounts only when they differ.

### D.2 Movements

- **R19.** A **movement** has: company, place, coin, kind, time (UTC), quantity (signed,
  atomic units), price record, fair value (company currency), cost released, carrying
  adjustment released, tax basis released, book gain or loss, tax gain or loss (R33),
  fee quantity and fee value, counterpart partner, linked document (invoice, bill,
  payment transaction, conversion), external references (txid, processor invoice id,
  order id, ledger id), lot allocations, journal entry, state (`draft` — Borrador,
  `posted` — Registrado, `cancelled` — Anulado), reconciliation status (J).
- **R20.** **Kinds** (stored value — es label): `receipt` — Cobro recibido, `purchase` —
  Compra, `conversion_in` — Entrada por conversión, `transfer_in` — Entrada por
  traslado, `transfer_out` — Salida por traslado, `conversion_out` — Salida por
  conversión, `network_fee` — Comisión de red, `processor_fee` — Comisión del
  procesador, `exchange_fee` — Comisión del exchange, `refund` — Devolución a cliente,
  `supplier_payment` — Pago a proveedor, `other_out` — Otra salida, `remeasurement` —
  Revaluación de cierre, `opening` — Saldo inicial.
- **R21.** Posting a movement posts its journal entry in the same transaction.
  Cancelling a posted movement is only possible while no later movement used its lots;
  it reverses the entry with Community's reversal (`account.move._reverse_moves`) and
  restores the lots (our design).
- **R22.** **Sub-ledger and ledger stay equal.** For every place and every date, the sum
  of the lots' remaining carrying amounts equals the balance of the journal items linked
  to that place's movements on its holding account plus the remeasurement adjustment
  items linked to the same place. Posting refuses a movement that would make a place's
  quantity negative ("No hay suficiente saldo de {coin} en {place}: disponible {x},
  requerido {y}."). A check action "Verificar submayor" lists every place where
  quantities or amounts differ, and a test asserts it is empty after each acceptance
  test.
- **R23.** **Lock dates.** A movement is dated on its time converted to the company's
  time zone; Community's lock dates apply to its entry as to any other entry.

### D.3 Which lots a disposal uses

- **R24.** A disposal (any kind ending in `_out`, any fee, `refund`, `supplier_payment`,
  `other_out`) takes lots from the pool P3 defines: the place's open lots (`place`) or
  all open lots of the coin in the company (`company`). P3 `company` can be confirmed
  only when all places of each coin use the same holding account; the coins still leave
  the movement's place, lots become company-wide (a lot keeps the place where it was
  acquired for information), and R22 compares quantities per place and amounts per coin
  (our design).
- **R25.** P1 = `fifo`: lots by acquisition time, oldest first. P1 = `average`: lots are
  still consumed oldest first (so acquisition times and holding periods stay known), but
  the cost released is
  `round(pool remaining cost × quantity / pool remaining quantity)`, and after the
  disposal each remaining lot's cost is set to its quantity × the new pool average, the
  newest lot taking the rounding difference; the same for tax basis and carrying
  adjustment.
- **R26.** P1 = `specific`: a disposal made by a person shows the open lots and the user
  picks quantities per lot (the total must equal the movement's quantity); a disposal
  made by the system (conversion, fee taken by a network or exchange, refund made from a
  wizard without picking) follows the standing order P2. The choice made is stored on
  the movement's lot allocations.
- **R27.** **Gain.** Book gain or loss = net proceeds (fair value received less fees
  that reduce the proceeds) − carrying amount released. A gain is posted to the realised
  gain account, a loss to the realised loss account. A fee paid in coins is itself a
  disposal: its fair value is the fee expense and its carrying amount is released, the
  difference being a gain or loss (our design, consistent with the IRS answers on paying
  with crypto and with derecognition under IAS 38). A fee paid in another coin (gas in
  TRX for a USDT transfer on Tron, for example) is a separate fee movement at that
  coin's place. When a disposal uses several lots, its proceeds are split between the
  lot allocations in proportion to quantity (the last allocation taking the rounding
  difference), and each allocation's gain is its share less its carrying amount
  released; the entry posts the total.

### D.4 Journal entries

All examples use the same fictional company and accounts. They are the oracle for tests
1 to 12. Company **Tienda Ejemplo SRL**, company currency DOP, time zone
America/Santo_Domingo. Community rates for USD (DOP per USD): 60.00 on 2027-01-10, 61.00
on 2027-01-15, 62.00 on 2027-01-31 (each applies until the next one).

| Code    | Account (es)                                | Type                |
| ------- | ------------------------------------------- | ------------------- |
| 1102.01 | Cuentas por cobrar clientes                 | `asset_receivable`  |
| 1103.01 | Banco Ejemplo USD                           | `asset_cash`        |
| 1106.01 | Fondos en exchange – USD (currency USD)     | `asset_current`     |
| 1109.01 | Cobros pendientes de conciliar              | `asset_current`     |
| 1105.01 | Criptoactivos BTC – billetera propia        | `asset_current`     |
| 1105.02 | Criptoactivos BTC – en exchange             | `asset_current`     |
| 1105.03 | Criptoactivos USDT – Binance Pay            | `asset_current`     |
| 1105.04 | Criptoactivos XMR – billetera propia        | `asset_current`     |
| 1105.90 | Ajuste de medición de criptoactivos         | `asset_current`     |
| 2101.01 | Cuentas por pagar proveedores               | `liability_payable` |
| 2109.01 | Pagos pendientes de conciliar               | `liability_current` |
| 3501.01 | Superávit por revaluación de criptoactivos  | `equity`            |
| 3502.01 | Resultados acumulados                       | `equity`            |
| 4201.01 | Ganancia realizada en criptoactivos         | `income_other`      |
| 4201.02 | Ganancia por medición de criptoactivos      | `income_other`      |
| 4201.03 | Recargo por comisión de red cobrado         | `income_other`      |
| 4201.04 | Diferencia en devoluciones en criptoactivos | `income_other`      |
| 6201.01 | Pérdida realizada en criptoactivos          | `expense_other`     |
| 6201.02 | Comisiones de red, procesador y exchange    | `expense`           |
| 6201.03 | Pérdida por medición de criptoactivos       | `expense_other`     |

Places: **P-BTC-W** "Billetera BTCPay – BTC" (own wallet, network bitcoin, account
1105.01); **P-BTC-X** "Kraken – BTC" (exchange, account 1105.02); **P-USDT-B** "Binance
Pay – USDT" (processor, network internal, account 1105.03); **P-XMR-W** "Billetera
BTCPay – XMR" (own wallet, network monero, account 1105.04). The USD balance at the
exchange is not crypto: it is a Community journal of type `bank`, currency USD, named
"Kraken – USD", default account 1106.01 (R52).

Policy for D.4 unless an example says otherwise: P1 `fifo`, P3 `place`, P4 `cost`, P8
`each_disposal`.

**W1. Receipt to hold (BTCPay, BTC).** Invoice FAC/2027/00001 to "Cliente Ejemplo A",
USD 100.00, dated 2027-01-10 (receivable DOP 6,000.00). Paid on 2027-01-15 at 14:00 UTC
through BTCPay: rate BTC→USD 50,000.00, 0.00200000 BTC received at P-BTC-W.

Community (unchanged, `account_payment/models/payment_transaction.py::_create_payment`)
creates and reconciles the payment in USD at the day's rate:

| Account | Debit    | Credit   | Amount in currency |
| ------- | -------- | -------- | ------------------ |
| 1109.01 | 6,100.00 |          | USD 100.00         |
| 1102.01 |          | 6,100.00 | USD −100.00        |

and Community's own exchange difference of DOP 100.00 on the receivable (rate 60 on the
invoice, 61 on the payment). M2 then posts, in journal CRIP:

| Account | Debit    | Credit   | Amount in currency | Sub-ledger                         |
| ------- | -------- | -------- | ------------------ | ---------------------------------- |
| 1105.01 | 6,100.00 |          |                    | receipt +0.00200000 BTC, lot L1    |
| 1109.01 |          | 6,100.00 | USD −100.00        | reconciled with the payment's line |

Lot L1: P-BTC-W, 0.00200000 BTC, acquired 2027-01-15 14:00 UTC, cost 6,100.00, tax basis
6,100.00. The sale stays in the invoice's currency (USD 100.00) at the rate of the day
it was paid; the coins' cost is that amount in DOP.

**W2. Receipt with a processor fee (Binance Pay, USDT).** Invoice FAC/2027/00002, USD
250.00, dated 2027-01-15. Paid the same day through Binance Pay: order of 250.00 USDT at
1.000000 USD per USDT, commission 2.500000 USDT, 247.500000 USDT credited at P-USDT-B.
Community's payment: 1109.01 debit 15,250.00 (USD 250.00) / 1102.01 credit. M2 posts:

| Account | Debit     | Credit    | Amount in currency | Sub-ledger                               |
| ------- | --------- | --------- | ------------------ | ---------------------------------------- |
| 1105.03 | 15,097.50 |           |                    | receipt +247.500000 USDT, lot L2         |
| 6201.02 | 152.50    |           |                    | processor fee 2.500000 USDT (never held) |
| 1109.01 |           | 15,250.00 | USD −250.00        | reconciled with the payment's line       |

Lot L2: 247.500000 USDT, cost 15,097.50 (61.00 per USDT). A fee the processor keeps
before crediting is an expense at its fair value, not a disposal: the coins never
entered a place.

**W3. Network fee on a transfer to the exchange.** Start: L1 as after W1. On 2027-01-18
the treasury manager records a transfer of 0.00199000 BTC from P-BTC-W to P-BTC-X with a
network fee of 0.00001000 BTC (total leaving the wallet 0.00200000); price 53,000.00 USD
per BTC (manual price record), rate 61.00.

| Account | Debit    | Credit   | Sub-ledger                                                 |
| ------- | -------- | -------- | ---------------------------------------------------------- |
| 6201.02 | 32.33    |          | network fee −0.00001000 BTC, fair value 0.53 USD × 61      |
| 1105.01 |          | 30.50    | cost released from L1 (6,100.00 × 0.00001000 / 0.00200000) |
| 4201.01 |          | 1.83     | book gain on the fee                                       |
| 1105.02 | 6,069.50 |          | transfer in +0.00199000 BTC, lot L1b (acquired 2027-01-15) |
| 1105.01 |          | 6,069.50 | transfer out −0.00199000 BTC from L1                       |

(Two entries: one for the fee, one for the transfer.) L1 is closed; L1b at P-BTC-X has
cost 6,069.50, acquisition 2027-01-15 14:00, parent L1.

**W4. Conversion with a gain.** Start: P-BTC-X holds L1b (0.00199000 BTC, cost 6,069.50,
acquired 2027-01-15) and L3 (0.00100000 BTC, cost 3,172.00, acquired 2027-01-16). On
2027-01-20 a conversion sells 0.00200000 BTC for USD at an average price of 55,000.00:
gross USD 110.00, exchange fee USD 0.40, net USD 109.60; rate 61.00. FIFO takes L1b
entirely (6,069.50) and 0.00001000 of L3 (31.72).

| Account | Debit    | Credit   | Amount in currency | Sub-ledger                               |
| ------- | -------- | -------- | ------------------ | ---------------------------------------- |
| 1106.01 | 6,685.60 |          | USD 109.60         | net proceeds credited to "Kraken – USD"  |
| 1105.02 |          | 6,101.22 |                    | conversion out −0.00200000 BTC (L1b, L3) |
| 4201.01 |          | 584.38   |                    | book gain = 6,685.60 − 6,101.22          |

The exchange fee (USD 0.40, DOP 24.40) is stored on the movement and shown in reports;
it reduces the proceeds instead of being posted on its own line (R27). L3 keeps
0.00099000 BTC, cost 3,140.28.

**W5. Conversion with a loss.** Start: L3 as after W4. On 2027-01-25 a conversion sells
0.00099000 BTC at 48,000.00: gross USD 47.52, fee USD 0.19, net USD 47.33; rate 61.00.

| Account | Debit    | Credit   | Amount in currency |
| ------- | -------- | -------- | ------------------ |
| 1106.01 | 2,887.13 |          | USD 47.33          |
| 6201.01 | 253.15   |          |                    |
| 1105.02 |          | 3,140.28 |                    |

**W6. Refund in coins at a different price.** Start: P-BTC-W holds L4, 0.00300000 BTC,
cost 9,150.00, acquired 2027-01-15. Credit note RFAC/2027/00001, USD 50.00, dated
2027-02-05 (rate 62.00, DOP 3,100.00). The customer is refunded in BTC on 2027-02-05 at
40,000.00 USD per BTC.

(a) Refund of the document amount at today's price ("Importe del documento al precio
actual"): 0.00125000 BTC; network fee 0.00000500 BTC paid by the business. Community's
outbound payment (USD 50.00): 1102.01 debit 3,100.00 / 2109.01 credit 3,100.00. The
wizard of R37 posts:

| Account | Debit    | Credit   | Amount in currency | Sub-ledger                                 |
| ------- | -------- | -------- | ------------------ | ------------------------------------------ |
| 2109.01 | 3,100.00 |          | USD 50.00          | reconciled with the refund payment's line  |
| 6201.01 | 712.50   |          |                    | book loss = 3,812.50 − 3,100.00            |
| 1105.01 |          | 3,812.50 |                    | refund −0.00125000 BTC from L4             |
| 6201.02 | 12.40    |          |                    | network fee −0.00000500 BTC at 40,000 × 62 |
| 6201.01 | 2.85     |          |                    | loss on the fee = 15.25 − 12.40            |
| 1105.01 |          | 15.25    |                    | cost of the fee units from L4              |

(b) Refund of the same quantity the customer paid ("Misma cantidad de criptoactivo"):
0.00100000 BTC, worth USD 40.00 (DOP 2,480.00) today; no network fee in this variant.
The refund payment is USD 40.00, so USD 10.00 of the credit note stays open. If the user
ticks "Dar por saldada la nota de crédito", the wizard also writes off the USD 10.00
(DOP 620.00) to 4201.04 (R47). The entry: 2109.01 debit 2,480.00 (USD 40.00) / 6201.01
debit 570.00 / 1105.01 credit 3,050.00.

**W7. Paying a supplier in coins.** Start: P-USDT-B holds L2 (247.500000 USDT, cost
15,097.50). Bill FACP/2027/00001 from "Proveedor Ejemplo B", USD 200.00, dated
2027-02-01 (payable DOP 12,400.00). Paid on 2027-02-10 with 200.000000 USDT at 1.000000
USD per USDT (fair value DOP 12,400.00); the platform charges a sending fee of 1.000000
USDT (kind `network_fee`). Community's outbound payment: 2101.01 debit 12,400.00 /
2109.01 credit 12,400.00 (USD 200.00). The wizard of R36 posts:

| Account | Debit     | Credit    | Amount in currency | Sub-ledger                             |
| ------- | --------- | --------- | ------------------ | -------------------------------------- |
| 2109.01 | 12,400.00 |           | USD 200.00         | reconciled with the payment's line     |
| 1105.03 |           | 12,200.00 |                    | supplier payment −200.000000 USDT (L2) |
| 4201.01 |           | 200.00    |                    | book gain                              |
| 6201.02 | 62.00     |           |                    | network fee −1.000000 USDT             |
| 1105.03 |           | 61.00     |                    | cost of the fee units                  |
| 4201.01 |           | 1.00      |                    | gain on the fee                        |

L2 keeps 46.500000 USDT, cost 2,836.50.

**W8. Period-end remeasurement.** Start: P-BTC-W holds L5, 0.00300000 BTC, cost
9,150.00, acquired 2027-01-15. Closing prices: 45,000.00 USD per BTC on 2027-01-31 (rate
62.00, fair value 8,370.00), 52,000.00 on 2027-02-28 (rate 62.00, fair value 9,672.00).
P6 = 0.50 % where it applies. Entries are dated on the period's last day.

| P4 option                   | 2027-01-31                            | 2027-02-28                                                  | Carrying after |
| --------------------------- | ------------------------------------- | ----------------------------------------------------------- | -------------- |
| `cost`                      | none                                  | none                                                        | 9,150.00       |
| `cost_impairment`, P5 = no  | 6201.03 Dr 780.00 / 1105.90 Cr 780.00 | none                                                        | 8,370.00       |
| `cost_impairment`, P5 = yes | 6201.03 Dr 780.00 / 1105.90 Cr 780.00 | 1105.90 Dr 780.00 / 4201.02 Cr 780.00                       | 9,150.00       |
| `revaluation`               | 6201.03 Dr 780.00 / 1105.90 Cr 780.00 | 1105.90 Dr 1,302.00 / 4201.02 Cr 780.00 / 3501.01 Cr 522.00 | 9,672.00       |
| `fair_value_pl`             | 6201.03 Dr 780.00 / 1105.90 Cr 780.00 | 1105.90 Dr 1,302.00 / 4201.02 Cr 1,302.00                   | 9,672.00       |
| `inventory_nrv`             | 6201.03 Dr 821.85 / 1105.90 Cr 821.85 | 1105.90 Dr 821.85 / 4201.02 Cr 821.85                       | 9,150.00       |
| `broker_fv_less_costs`      | 6201.03 Dr 821.85 / 1105.90 Cr 821.85 | 1105.90 Dr 1,295.49 / 4201.02 Cr 1,295.49                   | 9,623.64       |

(Net realisable value: 8,370.00 × 0.995 = 8,328.15 on 31 January; 9,672.00 × 0.995 =
9,623.64 on 28 February.)

**W9. Selling after a remeasurement.** Start: W8 with `fair_value_pl` (L5 carrying
9,672.00 = cost 9,150.00 + adjustment 522.00). On 2027-03-05 a conversion sells
0.00300000 BTC for net USD 160.00; rate 62.00 (DOP 9,920.00).

| Account | Debit    | Credit   | Amount in currency |
| ------- | -------- | -------- | ------------------ |
| 1106.01 | 9,920.00 |          | USD 160.00         |
| 1105.01 |          | 9,150.00 |                    |
| 1105.90 |          | 522.00   |                    |
| 4201.01 |          | 248.00   |                    |

Book gain 248.00 (9,920.00 − 9,672.00); tax gain 770.00 (9,920.00 − tax basis 9,150.00).
With `revaluation` and P7 = yes the same sale also posts 3501.01 Dr 522.00 / 3502.01 Cr
522.00.

### D.5 Remeasurement

- **R28.** Remeasurement is never automatic. The accountant opens "Revaluación de
  cierre" (Contabilidad ‣ Criptoactivos ‣ Revaluación de cierre), picks a company and a
  date, and the wizard shows, per place and coin, the quantity, the carrying amount, the
  price record it will use, the fair value, the target carrying amount and the
  adjustment. Posting creates one `remeasurement` movement per place with a non-zero
  adjustment and one journal entry for all of them (our design).
- **R29.** Price: with P11 `connector_ticker`, the wizard asks M3's connector of an
  exchange account that lists the coin for a ticker price and records it (source
  `exchange ticker`, time = now) — this is only possible when the date is today; for a
  past date, or with P11 `manual`, a price record at or before the cut-off (P12) on that
  date must exist or be typed in the wizard. Without M3 installed, only `manual` is
  offered. A place whose coin has no price at the cut-off blocks the wizard ("Falta el
  precio de cierre de {coin} para el {date}.").
- **R30.** Target carrying amount per lot, with FV = fair value and NRV = FV × (1 − P6):
  `cost` → no change; `cost_impairment` → min(carrying, FV), and with P5 = yes, when FV
  is higher, up to min(FV, cost); `inventory_nrv` → min(cost, NRV) (a reversal is never
  above cost); `broker_fv_less_costs` → NRV; `fair_value_pl` → FV; `revaluation` → FV,
  where a decrease first reduces the lot's surplus and only the rest goes to profit or
  loss, and an increase first reverses earlier losses in profit or loss of that lot and
  only the rest goes to the surplus. Adjustments are kept per lot so that disposals
  release them (R27).
- **R31.** On a disposal under `revaluation` with P7 = yes, the lot's remaining surplus
  for the quantity disposed moves from the surplus account to the retained earnings
  account in the disposal's entry.
- **R32.** Changing P4 in a new policy version does not touch past entries. The first
  remeasurement under the new version starts from the carrying amounts then held (our
  design; the accountant handles any restatement outside the module).

### D.6 Tax figures

- **R33.** Every disposal stores a tax gain or loss computed from the tax basis
  released:
  - P8 `each_disposal`: tax gain = net proceeds (or fair value given, for fees, refunds
    and supplier payments) − tax basis released;
  - P8 `on_money`: a disposal whose proceeds are money (a `conversion_out` whose target
    is a `res.currency`) has tax gain = net proceeds − tax basis released; a
    `conversion_out` whose target is another coin has tax gain 0, and the lots it
    creates on the target side take the tax basis released (carried over) instead of
    their cost; every other disposal (fees, refunds, supplier payments, other outs) has
    tax gain empty and is listed in the tax report under "Disposiciones no convertidas
    en dinero – revisar con su contador" with its book figures. The tax gain never posts
    an entry: it is for reports and the export only.

### D.7 Manual operations (M1)

- **R34.** Wizards on a place, for the treasury manager group: "Registrar compra" (coins
  bought with money: quantity, price, money paid from a bank or cash journal);
  "Registrar traslado" (to another place of the same coin and company, with network
  fee); "Registrar venta manual" (coins sold outside any connector: quantity, money
  received, fee, journal of the money); "Registrar salida" (other out: gift, loss,
  theft; account chosen by the user); "Saldo inicial" (opening lots with acquisition
  time, cost and tax basis typed per lot, counterpart account chosen by the user, for
  going live with existing holdings). Each wizard previews the journal entry before
  posting.
- **R35.** Every wizard and every automatic posting records who did it and when in the
  log (R66).

### D.8 Refunds and supplier payments in coins (M1)

- **R36.** **"Pagar con criptoactivos"** on a posted vendor bill with an amount due
  (button visible to the treasury manager group): the user picks a place, the quantity
  (or the bill amount, from which the quantity is computed at the price), a price
  record, and an optional network fee in coins. M1 creates and posts a Community
  outbound `account.payment` in the bill's currency for the fair value in that currency
  on the journal "Pagos con criptoactivos" (R38), reconciles it with the bill as
  Community's register-payment does, and posts the `supplier_payment` movement whose
  entry clears the payment's outstanding line (W7). If the fair value is lower than the
  amount due, the bill stays partly paid; if it is higher, the payment is for the amount
  due and the extra fair value is a book gain or loss line of the same entry (our
  design).
- **R37.** **"Devolver en criptoactivos"** on a posted customer credit note with an
  amount due: the user picks a place and a mode: `document_amount` — "Importe del
  documento al precio actual" (quantity = amount due ÷ price) or `same_quantity` —
  "Misma cantidad de criptoactivo" (the user picks the original `receipt` movement of
  that customer; quantity = its quantity, or a part of it), a price record, an optional
  network fee, and the box "Dar por saldada la nota de crédito" (only in
  `same_quantity`). M1 creates and posts a Community outbound payment to the customer
  for the fair value in the credit note's currency, reconciles it with the credit note,
  and posts the `refund` movement (W6). With the box ticked, the rest of the credit note
  is written off to the crypto refund difference account (R47) in the same entry.
- **R38.** M1 creates per company, when first needed, a journal "Pagos con
  criptoactivos" (type `bank`, code `CRPG`, no bank account) whose manual inbound and
  outbound payment method lines use Community's default outstanding receipt and payment
  accounts as `payment_account_id`. Its default account is never used by this module
  (our design: Community's `account.payment.journal_id` is limited to journals with
  payment methods, and the outstanding accounts carry the payment until our movement
  clears it).

---

## E. Receipts from payment providers, and the per-coin choice (M2, M6, M7)

### E.1 From transaction to receipt

- **R39.** **When.** M2 overrides `payment.transaction._post_process()`
  (`account_payment/models/payment_transaction.py`); after `super()`, for each
  transaction that is `done`, has a posted `payment_id`, is not a validation, and whose
  provider has crypto data (R40), M2 creates and posts one `receipt` movement per coin
  payment the provider reports, inside a savepoint. If anything fails (missing place,
  missing policy, a value that does not add up), the savepoint is rolled back, the
  Community payment is left as it is, the transaction gets the flag "Cobro en
  criptoactivos pendiente" with the error text, and the treasury managers get an
  activity on the transaction. A cron "Criptoactivos: reintentar cobros pendientes"
  retries every hour; a button "Reintentar" does it at once. A transaction never gets
  two receipts for the same provider payment reference (unique key: provider, external
  payment reference).
- **R40.** **Contract with provider glue modules.** M2 defines
  `payment.transaction._crypto_receipt_lines()`, returning an empty list by default.
  Glue modules (M6, M7, and any future provider) return one dict per coin payment:

  | Key                      | Type                 | Meaning                                                                                        |
  | ------------------------ | -------------------- | ---------------------------------------------------------------------------------------------- |
  | `coin`                   | str                  | coin code, upper case (`BTC`, `USDT`, `XMR`)                                                   |
  | `network`                | str                  | a network code from the Terms table                                                            |
  | `quantity`               | str (decimal)        | quantity received by the business, before any processor fee is taken                           |
  | `price`                  | str (decimal)        | transaction currency per coin, as reported by the processor                                    |
  | `price_time`             | datetime (UTC)       | when the processor fixed that price (invoice creation or payment time, as reported)            |
  | `received_time`          | datetime (UTC)       | when the payment was received                                                                  |
  | `processor_fee_quantity` | str (decimal) or "0" | coins the processor keeps before crediting the business (Binance Pay commission)               |
  | `surcharge_quantity`     | str (decimal) or "0" | part of `quantity` that the buyer paid as a network-cost surcharge (BTCPay payment method fee) |
  | `place_key`              | str                  | `"<coin>:<network>"`, mapped to a place on the provider (R41)                                  |
  | `refs`                   | dict                 | external references: `invoice`, `payment`, `txid`, `order` (any may be missing)                |
  | `final`                  | bool                 | true when the processor considers the payment settled                                          |

  Only lines with `final` true become receipts.

- **R41.** **Places for a provider.** The provider form gets a tab "Criptoactivos" with
  rows `place_key` → place (same company). A receipt whose key has no row stays pending
  (R39) with "Asigne una ubicación para {coin} en la red {network} en el proveedor
  {provider}."
- **R42.** **Values.** For each line: value in the transaction currency = round(quantity
  × price) to that currency; company value = that amount converted with Community's
  `res.currency._convert` at the date of the Community payment (so it equals the
  payment's company amount when the values agree). Net quantity = quantity − processor
  fee quantity; the lot's cost is the company value of the net quantity; the processor
  fee's company value goes to the fees account (W2).
- **R43.** **Matching the payment.** The receipt entry credits the payment's outstanding
  line for exactly its open amount (company and transaction currency) and is reconciled
  with it. The difference D = value received − payment amount (transaction currency): if
  D is zero, nothing more; if D > 0, the part up to the surcharge's value is credited to
  the network-fee surcharge income account and the rest to the customer's receivable
  account with the customer as partner, so it shows as an outstanding credit in
  Community; if D < 0 and |D| is at most one unit of the transaction currency's rounding
  per coin payment, it goes to realised gain or loss as rounding; otherwise the receipt
  stays pending with "El valor recibido en {coin} no cubre el pago registrado." (our
  design).
- **R44.** Several payments for one invoice (BTCPay allows partial payments and payment
  in more than one method) give one receipt movement each, each with its own lot. A
  transaction whose payments are in two coins gives two movements.
- **R45.** **Hold or convert, per coin.** A company setting per coin "Al recibir" with
  options `hold` — "Mantener" and `convert` — "Convertir" (our label set; the choice of
  the issue). Default `hold`. `convert` can be chosen only when M3 is installed; setting
  it is a protected change (R62). A receipt of a coin set to `convert` gets the state
  "Pendiente de conversión" and adds its eligible share to the coin's conversion queue
  (R53). A coin set to `hold` is never sold by the system.
- **R46.** **Refund transactions from providers.** When a provider's refund transaction
  (operation `refund`) is `done` and its glue returns lines (same contract, quantity
  sent), M2 posts a `refund` movement from the mapped place that clears the refund
  payment's outstanding line, with the same rules as R37 `document_amount`. When the
  glue returns nothing, the user records the refund with R37.
- **R47.** The **crypto refund difference account** receives write-offs of R37 and of
  R46 when the user settles the credit note in full: a credit (income) when the business
  pays less fair value than the credit note, a debit when it pays more.

### E.2 What M2 adds to screens

- **R48.** On the transaction form: a section "Criptoactivos" with the receipt
  movements, their quantities, prices, lots, state and the pending error. On the
  Community payment form: a smart button "Movimientos de criptoactivos". On the invoice:
  nothing new beyond Community's payment widget.

### E.3 Common values for E tests

Same company and accounts as D.4. Provider "BTCPay Ejemplo" (code `btcpayserver`,
journal "BTCPay", outstanding receipts 1109.01), mapping `BTC:bitcoin` → P-BTC-W,
`BTC:lightning` → place "BTCPay – Lightning" (account 1105.01), `XMR:monero` → P-XMR-W.
Provider "Binance Pay Ejemplo", mapping `USDT:internal` → P-USDT-B.

### E.4 BTCPay Server (M6)

- **R49.** M6 implements R40 for transactions of providers with code `btcpayserver` by
  calling `GET /api/v1/invoices/{invoiceId}/payment-methods?onlyAccountedPayments=true`
  on the store's server with header `Authorization: token <api key>`, where `invoiceId`
  is the transaction's `provider_reference`. The key needs only
  `btcpay.store.canviewinvoices` (and `btcpay.store.canviewwallet` for J.4); M6's
  settings help says to use a key without any other permission. For each payment method
  in the response and each element of its `payments` with `status` = `Settled`:

  | R40 key                       | From the response                                                                                                      |
  | ----------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
  | `coin`                        | `currency` of the payment method (`"BTC"`, `"XMR"`), upper-cased                                                       |
  | `network`                     | for `currency` `XMR`: `monero`; for `BTC`: `paymentMethodId` ending in `-LN` or `-LNURL` → `lightning`, else `bitcoin` |
  | `quantity`                    | the payment's `value`                                                                                                  |
  | `price`                       | the payment method's `rate` (invoice currency per coin)                                                                |
  | `price_time`, `received_time` | the payment's `receivedDate` (Unix seconds)                                                                            |
  | `processor_fee_quantity`      | `"0"` (a self-hosted BTCPay keeps no fee)                                                                              |
  | `surcharge_quantity`          | the payment method's `paymentMethodFee`, on the first settled payment of that method only                              |
  | `refs`                        | `invoice` = invoice id, `payment` = the payment's `id`, `txid` = the part of `id` before `-` for on-chain payments     |
  | `final`                       | `status == "Settled"`                                                                                                  |

  The invoice currency must equal the transaction's currency; otherwise the line is
  pending with "La moneda de la factura de BTCPay ({x}) no coincide con la del pago
  ({y})."

- **R50.** The response fields used are those of BTCPay's Greenfield API description
  (sources file, section 2): `paymentMethodId`, `currency`, `rate`, `paymentMethodFee`,
  `payments[].id`, `.receivedDate`, `.value`, `.fee`, `.status` (`Invalid`,
  `Processing`, `Settled`). M6 does not use `payments[].fee` in values; it stores it on
  the movement for information.

### E.5 Binance Pay (M7)

- **R51.** M7 implements R40 for Binance Pay transactions from the order query response
  (`POST /binancepay/openapi/v2/order/query` with `prepayId` = the transaction's
  `provider_reference`), using the provider module's signed request method:

  | R40 key                  | From the response (`data`)                                                                                                                          |
  | ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `coin`                   | `currency` (the order currency, which is what the merchant is credited in — assumption, Q9)                                                         |
  | `network`                | `internal`                                                                                                                                          |
  | `quantity`               | `orderAmount`                                                                                                                                       |
  | `price`                  | the price the provider module used to turn the document amount into the order amount (Q9); when the order is in the document's currency itself, `1` |
  | `price_time`             | `createTime` (milliseconds)                                                                                                                         |
  | `received_time`          | `transactTime` (milliseconds)                                                                                                                       |
  | `processor_fee_quantity` | `commission` (empty → `"0"`)                                                                                                                        |
  | `surcharge_quantity`     | `"0"`                                                                                                                                               |
  | `refs`                   | `order` = `prepayId`, `payment` = `transactionId`, `invoice` = `merchantTradeNo`                                                                    |
  | `final`                  | `status == "PAID"`                                                                                                                                  |

  When the order currency is a `res.currency` (a money order), M7 returns nothing: the
  business received money, not coins.

---

## F. The conversion interface that connectors implement (M3)

### F.1 Exchange accounts

- **R52.** An **exchange account** (`account.crypto.exchange.account`, menu "Cuentas de
  exchange") has: name, company, connector (selection, extended by connector modules,
  like `payment.provider.code`), API key and secret (R63), environment (`production`;
  connectors with a public test environment add `sandbox`), dry run (R56, default on),
  active (default off), its places (one per coin it trades, kind `exchange`), its money
  journals (one Community `bank` journal per fiat currency it sells into, for example
  "Kraken – USD"), limits (R57), the last access check (R64), and its log (R66).

### F.2 The interface

Connector modules implement these methods on `account.crypto.exchange.account`,
dispatching on `connector` the way payment providers dispatch on `code` (each override
starts with `if self.connector != "<name>": return super()...`). Quantities are Python
`int` atomic units of the coin, money and prices are `decimal.Decimal`, times are naive
UTC `datetime`. Methods raise `CryptoConnectorError` (R55) and never return partial
garbage.

| Method                                                                   | Returns                                                                                                                                                                                                                                                                                |
| ------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `_crypto_check_access()`                                                 | dict: `can_read` bool, `can_trade` bool, `can_withdraw` bool or `None` (the exchange gives no way to tell), `detail` str                                                                                                                                                               |
| `_crypto_markets(coins)`                                                 | dict coin code → dict: `market` (exchange's pair name), `target` (asset code the coin sells into), `min_quantity` int, `quantity_step` int, `price_decimals` int, `status` (`online`, `limited`, `offline`)                                                                            |
| `_crypto_ticker(coin, target)`                                           | dict: `bid`, `ask`, `last` (Decimal), `time` (datetime)                                                                                                                                                                                                                                |
| `_crypto_quote(coin, quantity, target)`                                  | dict: `quote_ref` (str or `None` when the exchange has no firm quotes), `price` (target per coin), `gross` (target), `fee` (Decimal), `fee_asset`, `expires_at` (datetime or `None`), `firm` (bool: the exchange guarantees the price until `expires_at`)                              |
| `_crypto_sell(coin, quantity, target, quote, client_ref, validate_only)` | dict: `order_ref` (str or `None` when `validate_only`), `accepted` (bool), `detail` (str). Must be idempotent on `client_ref`: the same `client_ref` never creates two orders                                                                                                          |
| `_crypto_status(order_ref, client_ref)`                                  | dict: `state` (`open`, `partially_filled`, `filled`, `cancelled`, `expired`, `rejected`, `unknown`), `filled` (int), `average_price`, `gross`, `fees` (list of dicts `asset`, `amount`), `fills` (list of dicts `ref`, `time`, `quantity`, `price`, `fee`, `fee_asset`), `closed_time` |
| `_crypto_cancel(order_ref)`                                              | bool                                                                                                                                                                                                                                                                                   |
| `_crypto_fees(coin, target)`                                             | dict: `maker`, `taker` (percent, Decimal), `volume` (Decimal or `None`), `currency` (of the volume)                                                                                                                                                                                    |
| `_crypto_balances()`                                                     | dict asset code → Decimal (coins and money)                                                                                                                                                                                                                                            |
| `_crypto_movements(since, until)`                                        | list of dicts: `ref`, `time`, `kind` (`deposit`, `withdrawal`, `trade`, `fee`, `transfer`, `other`), `asset`, `amount` (signed Decimal), `fee` (Decimal), `balance` (Decimal or `None`), `order_ref` (str or `None`). Used by M5                                                       |
| `_crypto_allowed_paths()`                                                | set of the only endpoint paths the connector may call; none of them may move funds out of the account (withdrawals, transfers, staking). R65                                                                                                                                           |

There is **no withdrawal method**, on purpose (issue: withdrawal is out of scope).

- **R53.** **Queue.** Each company and coin set to `convert` has a conversion queue: the
  sum of eligible quantities from receipts (R45: share % of each receipt, R54) less what
  conversions already took. The queue is a number, not a link to particular coins: a
  conversion sells from the exchange account's place for that coin, up to the lower of
  the queue and that place's balance (our design: coins received in an own wallet must
  first be moved to the exchange, which this module does not do; the treasury manager
  records the transfer, or M5 records the exchange's deposit, and the queue then finds
  them).
- **R54.** **Rules** (`account.crypto.conversion.rule`, menu "Reglas de conversión"),
  one active rule per company and coin: exchange account; target asset (a
  `res.currency`, for example USD, or a coin, for example USDT); share of each receipt
  to convert, 1 to 100 % (default 100); trigger:
  - `on_receipt` — "Al recibir": the engine runs right after each receipt or deposit of
    the coin is committed (`ir.cron._trigger()` on the engine's cron);
  - `threshold` — "Al superar un monto": the engine converts when the queue's fair value
    reaches an amount in the company currency (or a quantity of the coin: the rule says
    which);
  - `schedule` — "Programada": the engine converts the queue every N days or weeks at a
    time of day in the company's time zone.

  Percentages and the three triggers cover the four cases of the issue (at once, above
  an amount, on a schedule, a percentage). A rule may also keep a minimum balance at the
  place ("Saldo mínimo a conservar", quantity), never sold.

### F.3 Errors

- **R55.** `CryptoConnectorError(code, message, retryable)` with `code` one of `auth`
  (bad key or signature), `permission` (key lacks a permission), `nonce` (nonce or clock
  problem), `insufficient_funds`, `min_size` (below the market's minimum), `rate_limit`,
  `invalid` (the exchange refused the request as malformed), `unavailable` (exchange
  down or market halted), `unknown`. `retryable` is true for `nonce`, `rate_limit`,
  `unavailable`, `unknown`. The message is the exchange's error text, never containing
  the key or the signature.

---

## G. Conversion engine and safety (M3)

### G.1 Safety switches

- **R56.** **Nothing is sold unless the business turns it on.** A conversion sends a
  real order only when all of these hold: the company setting "Permitir conversiones
  reales" is on (default off); the coin is set to `convert` (R45); the rule is active;
  the exchange account is active and not in dry run; its last access check (R64) is less
  than 24 hours old and passed; the conversion respects the limits (R57). In **dry run**
  — the default for every new exchange account — the engine does everything up to the
  order (queue, limits, ticker, quote, price check) and then calls `_crypto_sell` with
  `validate_only=True` when the connector supports validation, or not at all otherwise;
  the conversion ends in state `simulated` — "Simulada", with no movement and no journal
  entry. Each of these switches is a protected setting (R62).
- **R57.** **Limits** on each exchange account, in the company currency (all required
  before the account can leave dry run): maximum per conversion; maximum per calendar
  day (company time zone), counting gross fair value of conversions that reached
  `submitted` or later that day; minimum per conversion (below it the engine waits for
  more). Maximum price deviation (%) between the quote's price and the reference price
  (the ticker's bid when the quote is taken, or the last receipt's price if older than
  10 minutes — our design); quote validity (seconds, used when the exchange's quote has
  no expiry); maximum attempts per conversion (default 3). When a conversion would pass
  the daily maximum, the engine reduces its quantity to fit (if still at least the
  market's minimum and the account's minimum), or leaves it for the next day in state
  `limit_reached` — "Límite diario alcanzado".

### G.2 A conversion from start to end

- **R58.** States (stored value — es label): `draft` — Borrador, `quoted` — Cotizada,
  `submitted` — Enviada, `partially_filled` — Ejecutada en parte, `filled` — Ejecutada,
  `simulated` — Simulada, `price_moved` — Precio fuera de rango, `limit_reached` —
  Límite diario alcanzado, `waiting_funds` — Esperando fondos, `failed` — Fallida,
  `cancelled` — Cancelada. Each conversion has a unique `client_ref`
  (`"oes-" + company id + "-" + conversion id`, our design) sent to the exchange.
- **R59.** The engine (cron "Criptoactivos: ejecutar conversiones", every 5 minutes, and
  triggered by R54 `on_receipt`) does, per active rule whose trigger is due:
  1. compute the quantity: min(queue, place balance − minimum to keep), rounded down to
     the market's `quantity_step`; if below the market's or the account's minimum, stop;
  2. check R56 and R57; if the place's balance is below the queue, the conversion takes
     what is there and the rest stays queued; if the place holds nothing, the rule's
     pending conversion shows `waiting_funds`;
  3. take a ticker and a quote; if `|quote price − reference| / reference` exceeds the
     maximum deviation, state `price_moved`; the next run retries with a new quote;
     after the maximum attempts, `failed` with "El precio se movió más de lo permitido"
     and an activity for the treasury managers;
  4. if the quote is firm and expires before the order can be sent, take a new quote
     (counts as an attempt);
  5. send the order (`_crypto_sell`) with `client_ref`; state `submitted`;
  6. on later runs, read `_crypto_status` until the state is final; `filled` posts the
     movement and entry (W4, W5); `partially_filled` that the exchange closes (expired,
     cancelled) posts the filled part as one movement and returns the rest to the queue;
     `rejected` and `cancelled` with nothing filled → `failed` with the exchange's
     reason; `unknown` → keep asking, never resend.
- **R60.** **Never sell twice.** If sending the order raises a retryable error or times
  out, the engine does not send again; on the next run it asks
  `_crypto_status(None, client_ref)` and continues from what the exchange says. An order
  found on the exchange that the engine has no conversion for is written to the log and
  shown on the exchange account as "Orden desconocida en el exchange" for a person to
  look at.
- **R61.** The conversion's movement takes lots by the policy (R24–R26), uses the fills'
  average price and total fees, credits the money journal's default account (target is a
  `res.currency`) with the amount in that currency, or creates a `conversion_in`
  movement and lot at the target coin's place (target is a coin) with cost = net
  proceeds' fair value and tax basis per R33.

### G.3 Two people, keys, the log

- **R62.** **Two-person rule.** A company setting "Exigir aprobación de una segunda
  persona" (default off; turning it on is immediate, turning it off needs approval).
  While on, a change to any **protected setting** does not apply at once: it creates a
  **change request** (`account.crypto.change.request`) with the record, the fields, the
  old and new values (secrets shown as "••••"), the requester and the time. Another user
  of the group "Administrador de tesorería en criptoactivos" approves or rejects it; the
  requester cannot approve their own request. Approval applies the change and logs both
  names. Requests expire after 7 days. Protected settings: "Permitir conversiones
  reales"; a coin's "Al recibir"; every field of a rule and its activation; an exchange
  account's connector, keys, environment, dry run, active, limits and places; confirming
  or replacing a policy version (R13); the two-person setting itself when turned off.
  (Our design; the protected list is the issue's "settings".)
- **R63.** **Keys.** API key and secret are stored on the exchange account in fields
  readable only by the administrator group (`groups=`), `copy=False`, never shown again
  after saving (the form shows "Clave guardada el {fecha} por {usuario}"), never written
  to the log, to exports, to chatter or to error messages.
- **R64.** **Access check.** "Verificar permisos" calls `_crypto_check_access()`. If
  `can_withdraw` is true, the account cannot leave dry run and the form shows "Esta
  clave puede retirar fondos. Cree una clave sin permiso de retiro." If it is `None`,
  leaving dry run additionally needs the administrator to tick "Confirmo que esta clave
  no tiene permiso de retiro", stored with name and time. If `can_trade` is false, the
  account cannot leave dry run. The engine repeats the check once a day and before the
  first live order of a day; a failed check puts the account back in dry run and alerts
  the administrators.
- **R65.** **No path out.** `_crypto_http_request` refuses any request whose path is not
  in the connector's `_crypto_allowed_paths()` with
  `CryptoConnectorError("permission", "Ruta no permitida por diseño: {path}", False)`,
  before any network access. A test of each connector asserts that no allowed path is
  one of the exchange's documented withdrawal or transfer endpoints.
- **R66.** **Log.** `account.crypto.log` keeps one row per event: time, user, company,
  kind (setting change, change request, access check, ticker, quote, order sent, status,
  cancellation, movement posted, error, simulated order), the record concerned, a
  summary in Spanish, details (JSON) and, for exchange calls, method, path, the request
  parameters without key, signature or nonce, HTTP status and duration. Rows cannot be
  edited or deleted by anyone (no `write`/`unlink` access; the model's `write` and
  `unlink` raise). Readable by the treasury manager, administrator and accountant
  groups.
- **R67.** **Groups** (M1 defines the first two, M3 the third): "Gestor de tesorería en
  criptoactivos" (operations, wizards, prices, rules other than protected fields through
  change requests), "Contador de criptoactivos" (policies, remeasurement, reports; read
  the rest), "Administrador de tesorería en criptoactivos" (exchange accounts, keys,
  switches, approvals; implies the gestor group). Multi-company record rules on every
  model.

---

## H. Exchanges and swap services, and the first connector (M4)

All facts in H.1 to H.3 were read on **2026-12-31** from the public pages listed in the
sources file, sections 3 and 4. "Not confirmed" means no public page we could read said
it. Availability changes often: the connector checks it at run time (R72).

### H.1 Exchanges with a public API that can sell BTC, USDT or XMR

| Exchange          | BTC | USDT deposit networks                                                                     | XMR today                                                                                          | United States                                                                   | Dominican Republic                   | Spot fee, lowest tier (maker / taker)                     | Trade-only key                                                   | Firm quote API                                   | Validate-only order or sandbox               |
| ----------------- | --- | ----------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- | ------------------------------------ | --------------------------------------------------------- | ---------------------------------------------------------------- | ------------------------------------------------ | -------------------------------------------- |
| **Kraken**        | yes | Tron, Ethereum, Solana, Polygon, Arbitrum, Avalanche, TON, Aptos, Optimism; not BNB Chain | **yes, deposit and trade**, except EEA (ended 2024-10-31), UK (no trading), Canada, Australia, UAE | yes, except Maine and New York                                                  | not on the prohibited list           | 0.40 % / 0.80 %; stablecoin pairs 0.20 % / 0.20 %         | yes; permissions listed by `GetApiKeyInfo`; IP allow-list        | no                                               | `validate=true` on AddOrder; no spot sandbox |
| Gemini            | yes | Arbitrum, Avalanche, Ethereum, Solana, Tron                                               | no                                                                                                 | yes (all states, DC, Puerto Rico)                                               | **yes** (official availability page) | 0.600 % / 1.200 %; USDT pairs 0.00 % / 0.01 %             | yes (role "Trader" cannot withdraw); IP allow-list               | yes (`/v1/instant/quote`, `/v1/instant/execute`) | full sandbox `api.sandbox.gemini.com`        |
| Coinbase Advanced | yes | not confirmed (pages blocked)                                                             | no mention found                                                                                   | yes; state exclusions not confirmed                                             | not confirmed                        | not confirmed                                             | yes (`view`, `trade`, `transfer` scopes; `GET /key_permissions`) | Convert only USD↔USDC/PYUSD, EUR↔EURC          | `POST /orders/preview`; static sandbox       |
| Binance (.com)    | yes | no official public list                                                                   | **no**: trading stopped 2024-02-20                                                                 | **no**                                                                          | not on the restricted list           | 0.10 % / 0.10 %                                           | yes; withdrawal permission needs an IP allow-list                | yes (Convert `getQuote` / `acceptQuote`)         | `/api/v3/order/test`, Spot testnet           |
| Binance.US        | yes | ERC-20, BEP-20, TRC-20, Solana, Polygon, AVAX-C                                           | no                                                                                                 | yes, except AK, CT, GA, ME, NY, NC, ND, OH, OR, TX, VT, WA and some territories | no (US only)                         | 0 % / 0.02 %                                              | yes                                                              | OTC RFQ                                          | `order/test`                                 |
| Bitfinex          | yes | Ethereum, Tron, Solana, Avalanche and others; not BNB Chain or Polygon                    | **traded**; open deposits not confirmed                                                            | **no** (US persons excluded)                                                    | not confirmed                        | 0 % / 0 %                                                 | yes (per-scope read/write)                                       | estimate only                                    | not confirmed                                |
| KuCoin            | yes | not confirmed                                                                             | **no**: delisted 2026-11-30, withdrawals closed 2026-12-31                                         | no                                                                              | not on the restricted list           | 0.1 % / 0.1 % (2022 figure)                               | yes                                                              | yes (convert quote)                              | `/api/v1/hf/orders/test`                     |
| OKX               | yes | TRC-20, ERC-20 (full list not confirmed)                                                  | **no**: delisted 2024-01-05                                                                        | only through OKX US, not NY                                                     | yes                                  | not confirmed                                             | yes (Read / Trade / Withdraw; IP list)                           | yes (`convert/estimate-quote`)                   | demo trading header                          |
| Bitstamp          | yes | not confirmed                                                                             | not confirmed                                                                                      | not confirmed                                                                   | not confirmed                        | not confirmed                                             | per-endpoint permissions                                         | instant sell; auto-sell deposit address for BTC  | `sandbox.bitstamp.net`                       |
| Bitso             | yes | Ethereum, Tron, Polygon, Solana, Stellar                                                  | no                                                                                                 | **no**                                                                          | not confirmed                        | BTC pairs 0.075 % / 0.098 %; USDT pairs 0.300 % / 0.360 % | yes; IP list up to 5                                             | yes (conversion quote valid 30 s)                | `api-sandbox.bitso.com`                      |

### H.2 Swap services (coin to coin, no custody of a balance)

| Service               | BTC                 | USDT TRC-20 / ERC-20 | XMR today                                         | United States                                    | Dominican Republic | Fixed / floating rate | Public API                                                   |
| --------------------- | ------------------- | -------------------- | ------------------------------------------------- | ------------------------------------------------ | ------------------ | --------------------- | ------------------------------------------------------------ |
| Trocador (aggregator) | yes, Lightning too  | yes / yes            | **yes**                                           | **prohibited**                                   | not named          | yes / yes             | yes (`API-Key` header, webhooks, KYC rating filter)          |
| Exolix                | yes                 | not confirmed / yes  | **yes** (in its own API documentation)            | not named in the terms (not the same as allowed) | not named          | yes (60 min) / yes    | yes (optional key; no published error format or rate limits) |
| ChangeNOW             | yes                 | not confirmed        | pair pages exist; live availability not confirmed | only with an account and KYC                     | not named          | yes / yes             | yes (documentation not readable without a browser)           |
| SideShift.ai          | yes                 | yes / yes            | **no** (not in its chain list)                    | **blocked**                                      | not named          | yes (15 min) / yes    | yes, well documented; terms say personal use only            |
| FixedFloat            | yes, Lightning too  | yes / yes            | listed but **inactive**                           | **prohibited**                                   | not named          | yes / yes             | yes                                                          |
| SimpleSwap, StealthEX | not confirmed       | not confirmed        | pair pages exist; not confirmed                   | **restricted** / **prohibited**                  | not named          | yes / yes             | documentation on API hosts (not read)                        |
| THORChain             | yes                 | listed               | **not live** (node vote pending on 2026-12-17)    | protocol                                         | protocol           | —                     | yes                                                          |
| Haveno                | peer to peer        | listed               | **yes**, as peer-to-peer trades, not instant      | no terms                                         | no terms           | —                     | gRPC through a local daemon                                  |
| Boltz                 | Bitcoin layers only | no                   | no                                                | not confirmed                                    | not confirmed      | —                     | yes                                                          |

Gone: TradeOgre (seized, September 2025), eXch (closed 1 May 2025), CoinEx (closed
2026-12-22).

### H.3 Which ones really take Monero today

On 2026-12-31: **Kraken** is the only regulated exchange with a public API we could
confirm that takes XMR deposits and trades XMR, and not for customers in the EEA, the
UK, Canada, Australia or the UAE (Kraken's status page showed "Monero (XMR)
Operational"; its deposit-minimum page warns that Monero deposit limits may apply).
**Bitfinex** trades XMR but excludes US persons, and its deposits could not be
confirmed. Among swap services, **Trocador** and **Exolix** list XMR and document an
API; Trocador excludes the United States, and Exolix's terms name no country but allow
enhanced checks for "geographical risk". **Haveno** takes XMR peer to peer, not as an
automatic conversion. Binance, KuCoin, OKX, HTX and MEXC no longer list XMR; FixedFloat
shows it inactive; SideShift and THORChain do not offer it.

### H.4 Recommendation

The first connector is **Kraken** (M4): it is the one venue that sells BTC, USDT and XMR
for both a US business (outside Maine and New York) and a Dominican business; its
`GetApiKeyInfo` call lets the module prove the key cannot withdraw (R64); its AddOrder
has a validate-only flag for dry run (R56) and a client order id for idempotency (R60);
its ledger API supports reconciliation (J). Its drawbacks: no firm quotes (we sell with
a limit price, R71) and no sandbox (tests use a fake server).

Next connectors, each a separate issue after M3 (our order of preference, open question
Q5): **Gemini** (US and Dominican Republic, firm quotes, full sandbox; no XMR);
**Binance Convert** for a Dominican business that takes Binance Pay, whose funds already
sit at Binance (not for US businesses); a **swap-service** connector for XMR to USDT or
BTC (Exolix for a US business if its terms allow, Trocador otherwise), which needs the
interface's deposit side (sending coins to the service), not in this spec.

### H.5 The Kraken connector, field by field (M4)

Source: Kraken's Spot REST OpenAPI description and per-endpoint pages (sources file,
section 3). Connector code `kraken`, label "Kraken".

- **R68.** **Requests.** Base URL `https://api.kraken.com`. Public calls:
  `GET /0/public/<Name>?<query>`. Private calls: `POST /0/private/<Name>`, body
  `application/x-www-form-urlencoded` (our choice among the two encodings Kraken
  accepts), UTF-8, with headers `API-Key: <api key>` and `API-Sign: <signature>`, and a
  `User-Agent` naming the module without the company. Timeout 15 seconds.
- **R69.** **Nonce and signature.** Every private body starts with `nonce`, an integer
  that must always increase for the key: the connector uses the current time in
  milliseconds, or the last nonce + 1 if that is not larger, stored on the exchange
  account and taken under a row lock (`SELECT … FOR UPDATE`) so that two workers never
  send the same or a smaller nonce. Signature:
  `API-Sign = base64(HMAC-SHA512(key = base64decode(api secret), message = URI path + SHA256(nonce + POST body)))`,
  where the URI path is the path only (for example `/0/private/AddOrder`), the SHA-256
  is the raw 32-byte digest of the nonce as a decimal string concatenated with the exact
  encoded body, and the result is base64 text. Kraken's published example, used as test
  vector (test K1): secret
  `kQH5HW/8p1uGOVjbgWA7FunAmGO8lsSUXNsu3eow76sz84Q18fWxnyRzBHCd3pd5nE9qa99HAZtuZuj6F1huXg==`,
  nonce `1616492376594`, body
  `nonce=1616492376594&ordertype=limit&pair=XBTUSD&price=37500&type=buy&volume=1.25`,
  path `/0/private/AddOrder` → `API-Sign`
  `4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+UClSV5n9E6aSS8MPtnRfp32bAb0nmbRn6H8ndwLUQ==`.
- **R70.** **Responses and errors.** Every response is JSON
  `{"error": [...], "result": {...}}`; a non-empty `error` list is a failure even with
  HTTP 200. Each error string has the form `<E|W><Category>:<message>`; warnings (`W…`)
  are logged and ignored. Mapping to R55 (first matching prefix wins):

  | Kraken error                                                                                                  | R55 code             | Retryable |
  | ------------------------------------------------------------------------------------------------------------- | -------------------- | --------- |
  | `EAPI:Invalid key`, `EAPI:Invalid signature`                                                                  | `auth`               | no        |
  | `EGeneral:Permission denied`                                                                                  | `permission`         | no        |
  | `EAPI:Invalid nonce`                                                                                          | `nonce`              | yes       |
  | `EOrder:Insufficient funds`                                                                                   | `insufficient_funds` | no        |
  | `EOrder:Order minimum not met`, `EOrder:Cost minimum not met`                                                 | `min_size`           | no        |
  | `EAPI:Rate limit exceeded`, `EOrder:Rate limit exceeded`, `EService: Throttled`, `EGeneral:Temporary lockout` | `rate_limit`         | yes       |
  | `EGeneral:Invalid arguments`, `EQuery:Unknown asset pair`                                                     | `invalid`            | no        |
  | `EService:Unavailable`, `EService:Busy`                                                                       | `unavailable`        | yes       |
  | `EService:Deadline elapsed`, any other error, HTTP status other than 200, a body that is not JSON, a timeout  | `unknown`            | yes       |

  After `rate_limit`, the connector makes no private call for that account for 5 minutes
  (our design; Kraken's call counter allows 15 to 20 calls and decays by 0.33 to 1 per
  second depending on the account's tier, ledger and trade-history calls counting 2).

- **R71.** **Interface methods** (F.2):

  | Method                  | Kraken call(s)                                                                                                                                                                                                                                                                                                                                                           | Mapping                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
  | ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | `_crypto_check_access`  | `POST /0/private/GetApiKeyInfo` (body: `nonce`; no permission needed)                                                                                                                                                                                                                                                                                                    | `result.permissions` (list): `can_withdraw` = any of `withdraw-funds`, `add-withdraw-address`, `update-withdraw-address`, `earn-funds` present (our design: all four can move funds or prepare it); `can_trade` = `modify-trades` present; `can_read` = `query-funds`, `query-open-trades`, `query-closed-trades` and `query-ledger` all present. `detail` lists the permissions and, when `result.ip_allowlist` is empty, adds "Recomendado: limite la clave a la IP del servidor."                                                                                                                                                                                                                                     |
  | `_crypto_markets`       | `GET /0/public/Assets` and `GET /0/public/AssetPairs?pair=<altnames>`                                                                                                                                                                                                                                                                                                    | Coin ↔ Kraken asset: by `altname` equal to our code, except BTC ↔ `XBT` (Kraken names Bitcoin `XXBT`, altname `XBT`); the place stores the Kraken asset id it resolved. For each coin and target, the pair whose `base` and `quote` are those assets: `market` = the pair's `altname` (for example `XBTUSD`); `min_quantity` = `ordermin` in atomic units; `quantity_step` = 10^(coin decimals − `lot_decimals`) atomic units; `price_decimals` = `pair_decimals`; the minimum cost `costmin` is checked against the gross. `status`: `online` and `limit_only` → `online` (our orders are limit orders); `cancel_only`, `post_only`, `reduce_only` → `offline`; an asset whose `status` is not `enabled` → `offline`. |
  | `_crypto_ticker`        | `GET /0/public/Ticker?pair=<altname>`                                                                                                                                                                                                                                                                                                                                    | Result keyed by the pair id: `bid` = `b[0]`, `ask` = `a[0]`, `last` = `c[0]` (strings → Decimal); `time` = the time of the call (the ticker carries none).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
  | `_crypto_fees`          | `POST /0/private/TradeVolume` (body: `nonce`, `pair=<altname>`)                                                                                                                                                                                                                                                                                                          | `taker` = `result.fees[<pair>].fee`, `maker` = `result.fees_maker[<pair>].fee` (percent strings), `volume` = `result.volume`, `currency` = `result.currency`. Cached one hour.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
  | `_crypto_quote`         | ticker and fees above                                                                                                                                                                                                                                                                                                                                                    | Not firm: `quote_ref` `None`, `price` = bid, `gross` = quantity × bid, `fee` = gross × taker %, `fee_asset` = the target, `expires_at` `None`, `firm` false.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
  | `_crypto_sell`          | `POST /0/private/AddOrder`, body fields in this order: `nonce`, `ordertype=limit`, `type=sell`, `volume=<quantity, exactly lot_decimals decimals>`, `pair=<altname>`, `price=<limit price, exactly pair_decimals decimals>`, `timeinforce=IOC`, `oflags=fciq`, `cl_ord_id=<client_ref>`, `deadline=<now + 30 s, RFC 3339 UTC>`, and `validate=true` when `validate_only` | Limit price = the reference price (R57) × (1 − maximum deviation %), rounded **down** to `pair_decimals`: the exchange itself refuses to sell below the tolerated price, and IOC cancels what cannot fill at once (our design, instead of a market order). `oflags=fciq` takes the fee in the target currency, so it reduces the proceeds (R27). Response: `order_ref` = `result.txid[0]` (absent with `validate=true`), `detail` = `result.descr.order`, `accepted` = no error.                                                                                                                                                                                                                                         |
  | `_crypto_status`        | with `order_ref`: `POST /0/private/QueryOrders` (`txid=<order_ref>`, `trades=true`); without: `POST /0/private/OpenOrders` (`cl_ord_id=<client_ref>`) then `POST /0/private/ClosedOrders` (`cl_ord_id=<client_ref>`, `start=<conversion created − 60 s, Unix>`); fills: `POST /0/private/QueryTrades` (`txid=<trade ids, up to 20>`)                                     | Order fields: `status` `pending`/`open` → `open` (or `partially_filled` when `vol_exec` > 0); `closed` → `filled` when `vol_exec` = `vol`, else `partially_filled` (final: IOC cancelled the rest); `canceled` → `cancelled`, `expired` → `expired` (final, with what `vol_exec` filled). `filled` = `vol_exec`; `average_price` = `price`; `gross` = `cost`; `fees` = [{`asset`: target, `amount`: `fee`}]; `closed_time` = `closetm`; `fills` from each trade's `ordertxid`, `time`, `vol`, `price`, `fee`, with `ref` = the trade id. Nothing found by `cl_ord_id` after 10 minutes → `rejected` (the order never reached the book).                                                                                  |
  | `_crypto_cancel`        | `POST /0/private/CancelOrder` (`txid=<order_ref>`)                                                                                                                                                                                                                                                                                                                       | `result.count` ≥ 1 → true.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
  | `_crypto_balances`      | `POST /0/private/Balance` (`assetVersion=1`)                                                                                                                                                                                                                                                                                                                             | Result: asset display code → balance string; mapped to our coins and `res.currency` codes (`XBT` and `BTC` both → BTC).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
  | `_crypto_movements`     | `POST /0/private/Ledgers` (`asset=all`, `start`, `end` (Unix seconds), `with_cursor=true`, then `cursor=<result.cursor.next>` until absent)                                                                                                                                                                                                                              | Each `result.ledger[<ledger id>]`: `ref` = ledger id; `time`; `kind` from `type`: `trade` → `trade`, `deposit` → `deposit`, `withdrawal` → `withdrawal`, `transfer` → `transfer`, anything else → `other`; `asset` from `asset` through the Assets mapping; `amount`, `fee`, `balance` (strings → Decimal); `order_ref` = `refid` (for trades, the trade id that the conversion's fills store).                                                                                                                                                                                                                                                                                                                          |
  | `_crypto_allowed_paths` | —                                                                                                                                                                                                                                                                                                                                                                        | Exactly: `/0/public/Assets`, `/0/public/AssetPairs`, `/0/public/Ticker`, `/0/private/GetApiKeyInfo`, `/0/private/Balance`, `/0/private/TradeVolume`, `/0/private/AddOrder`, `/0/private/QueryOrders`, `/0/private/OpenOrders`, `/0/private/ClosedOrders`, `/0/private/QueryTrades`, `/0/private/CancelOrder`, `/0/private/Ledgers`. Never `/0/private/Withdraw`, `/0/private/WithdrawCancel`, `/0/private/WalletTransfer`, `/0/private/AccountTransfer`, `/0/private/Earn/Allocate`, `/funding/v1/withdrawals` or any other path.                                                                                                                                                                                        |

- **R72.** **Coins and places.** On "Actualizar mercados", the connector reads Assets
  and AssetPairs and shows, for each place of the account, the Kraken asset, the market
  for each money journal's currency, the minimums and the status. A coin with no online
  market blocks its rule with "Kraken no ofrece {coin}/{target} para esta cuenta." The
  help text (CONFIGURE.md, Spanish) says: Kraken serves the United States except Maine
  and New York, and does not serve XMR in the EEA, the UK, Canada, Australia or the UAE
  (as published on 2026-12-31); the business must check its own eligibility.
- **R73.** **Key to create** (CONFIGURE.md, Spanish, step by step, in our words): a key
  with only "Funds permissions – Query", "Orders and trades – Query open orders &
  trades", "Orders and trades – Query closed orders & trades", "Orders and trades –
  Create & modify orders" and "Data – Query ledger entries"; never "Withdraw",
  "Deposit", "Earn", "Add withdrawal addresses" or "Update withdrawal addresses"; an IP
  allow-list with the server's address; no two-factor password on the key (the connector
  does not send `otp`; a key that needs it fails the access check with the Kraken error
  text).
- **R74.** **Client reference.** Kraken accepts a free-text `cl_ord_id` of up to 18
  ASCII characters; R58's `client_ref` is built as `oes<company id>-<conversion id>` and
  the connector refuses to send one longer than 18 characters (`invalid`).

---

## I. Reports and the accountant's file (M1)

- **R75.** **"Tenencias de criptoactivos"** (Contabilidad ‣ Criptoactivos ‣ Informes):
  list and pivot by company, coin and place, as of a date (default today): quantity,
  cost, carrying amount, tax basis, the price used (value, time, source), fair value in
  the company currency, and fair value − carrying amount ("Diferencia no registrada").
  Quantities and carrying amounts are rebuilt from movements up to the end of the date
  in the company's time zone; the price is the latest price record of the coin at or
  before the cut-off (P12) of that date. A coin with no price shows "Sin precio" and no
  fair value.
- **R76.** **"Ganancias y pérdidas de criptoactivos"**: one row per lot allocation of
  every disposal and one row per remeasurement, with filters by period, coin, place,
  kind and term: date, kind, coin, quantity, proceeds or fair value given, carrying
  amount released, book gain or loss, tax basis released, tax gain or loss, holding days
  and term. Totals: realised book gains, realised book losses, remeasurement result in
  profit or loss, change in revaluation surplus, tax gains short term, tax gains long
  term.
- **R77.** **"Resumen fiscal de criptoactivos"** (wizard, by date range, PDF and
  screen): the policy in force (P1, P3, P8, P9 with the source text, who chose each
  option and when), totals of tax gains and losses by term and by coin, and, with P8
  `on_money`, the list "Disposiciones no convertidas en dinero – revisar con su
  contador" (R33).
- **R78.** **Holding period**: days = disposal date − lot acquisition date (both in the
  company's time zone); term `long` — "Largo plazo" when days > P10, else `short` —
  "Corto plazo" (IRS: more than one year is long term). For a transferred lot, the
  acquisition date is the original one (R18).
- **R79.** **"Exportar movimientos para el contador"** (wizard: company, from, to): a
  CSV file, UTF-8 with byte-order mark, comma separator, dot as decimal mark, no
  thousands separator, one header row, then one row per lot allocation (a movement
  without allocations — a receipt, a purchase, a processor fee — gives one row with the
  lot it created or no lot). File name `criptoactivos_<company id>_<from>_<to>.csv`.
  Columns, in this order:

  | #   | Column                 | Content                                                              |
  | --- | ---------------------- | -------------------------------------------------------------------- |
  | 1   | `fecha_hora_utc`       | movement time, `YYYY-MM-DDTHH:MM:SSZ`                                |
  | 2   | `fecha_local`          | movement date in the company's time zone, `YYYY-MM-DD`               |
  | 3   | `empresa`              | company name                                                         |
  | 4   | `movimiento`           | movement reference (sequence `CRM/YYYY/NNNNN`)                       |
  | 5   | `tipo`                 | kind, Spanish label (R20)                                            |
  | 6   | `criptoactivo`         | coin code                                                            |
  | 7   | `red`                  | network code                                                         |
  | 8   | `ubicacion`            | place name                                                           |
  | 9   | `cantidad`             | signed quantity of the row, with exactly the coin's decimals         |
  | 10  | `precio`               | price used                                                           |
  | 11  | `moneda_precio`        | quote currency code of the price                                     |
  | 12  | `fuente_precio`        | processor, exchange fill, exchange ticker or manual (Spanish labels) |
  | 13  | `valor_razonable`      | fair value of the row in the company currency                        |
  | 14  | `moneda_empresa`       | company currency code                                                |
  | 15  | `lote`                 | lot reference (`LOT/YYYY/NNNNN`)                                     |
  | 16  | `fecha_adquisicion`    | lot acquisition date (company time zone)                             |
  | 17  | `costo_liberado`       | cost released (empty for acquisitions)                               |
  | 18  | `ajuste_liberado`      | carrying adjustment released                                         |
  | 19  | `base_fiscal_liberada` | tax basis released                                                   |
  | 20  | `ganancia_contable`    | book gain (positive) or loss (negative)                              |
  | 21  | `ganancia_fiscal`      | tax gain or loss, empty when R33 leaves it empty                     |
  | 22  | `dias_tenencia`        | holding days                                                         |
  | 23  | `plazo`                | `corto` or `largo`                                                   |
  | 24  | `comision_cantidad`    | fee quantity (on the movement's first row only)                      |
  | 25  | `comision_activo`      | fee asset code                                                       |
  | 26  | `comision_valor`       | fee value in the company currency                                    |
  | 27  | `contraparte`          | partner name                                                         |
  | 28  | `documento`            | linked invoice, bill, transaction or conversion name                 |
  | 29  | `asiento`              | journal entry name                                                   |
  | 30  | `referencias_externas` | `invoice=…;payment=…;txid=…;order=…` (only those present)            |
  | 31  | `version_politica`     | policy version reference                                             |

  Amounts have the company currency's decimals; empty cells are empty strings. The same
  data is available as a list view with Community's own export.

---

## J. Reconciliation with BTCPay, Binance Pay and the exchange (M5, M6, M7, M4)

- **R80.** A **statement** (`account.crypto.statement`, menu "Conciliación con la
  fuente") has: place, source (`btcpay`, `binance_pay`, `exchange`, `file`), period
  (from, to, UTC), lines, the balance the source reports at the end (optional), state
  (`draft` — Borrador, `done` — Conciliado).
- **R81.** A **statement line** has: external reference, time, kind (`receipt`,
  `deposit`, `withdrawal`, `trade`, `fee`, `transfer`, `other`), asset (a coin, or a
  `res.currency` for money rows), quantity (signed, atomic units for coins), fee, order
  reference, the raw row (JSON), match state (`matched` — Conciliado, `suggested` —
  Sugerido, `quantity_differs` — Cantidad diferente, `missing_in_books` — Falta en
  libros, `explained` — Explicado), the matched movement, a note.
- **R82.** **Getting lines.** "Obtener de la fuente" calls the hook
  `account.crypto.place._crypto_source_rows(since, until)` that M1 defines (returns
  `None`: no source) and that M4 (exchange places, through `_crypto_movements`), M6
  (BTCPay places) and M7 (Binance Pay places) implement. "Importar archivo" reads a CSV
  with a saved **column template** (name, delimiter, decimal mark, date format, time
  zone, and the columns for reference, time, asset, amount, fee, kind, order reference,
  with a value map for kinds). A line whose reference was already imported for the same
  place is skipped and counted in the import message.
- **R83.** **Matching**, in this order, for lines whose asset is a coin:
  1. **by reference**: a movement of the place whose external references contain the
     line's reference (or order reference for trades) and whose coin is the line's:
     `matched` if the quantities are equal to the atomic unit, else `quantity_differs`;
     the fills of one exchange order are matched as a group: the sum of the lines with
     that order reference against the movement;
  2. **by amount and time**: one and only one unmatched movement of the place with the
     same coin, the same signed quantity and a time within 48 hours: `suggested`, to be
     confirmed by a person;
  3. otherwise `missing_in_books`.

  Movements of the place in the period left unmatched are listed in the tab "Falta en la
  fuente". Lines whose asset is money are not matched; they are totalled in the tab
  "Dinero" for R84.

- **R84.** **Balances.** When the source gives a balance (R87, R88, H), the statement
  shows the source's coin balance, the sub-ledger quantity of the place at the end time,
  and the difference; and, for an exchange, the source's money balance per currency, the
  balance in that currency of the money journal's default account at the end time, and
  the difference.
- **R85.** **Actions.** On `missing_in_books`: "Crear movimiento" opens the wizard that
  fits the kind, prefilled (a `deposit` → "Registrar traslado" from a place the user
  picks, or "Registrar compra"; a `fee` → an `exchange_fee` disposal; a `receipt` →
  looks for the payment transaction by reference and retries R39, else asks); "Explicar"
  (mandatory note, gestor group). On `quantity_differs`: "Explicar", or "Corregir"
  (cancels and re-posts the movement when R21 allows). On `suggested`: "Confirmar" or
  "Rechazar".
- **R86.** A statement can be set to `done` only when no line is `suggested`,
  `quantity_differs` or `missing_in_books`, nothing is in "Falta en la fuente" without a
  note, and every balance difference is zero or explained. Matched movements show their
  statement and the state "Conciliado con la fuente".
- **R87.** **BTCPay rows (M6).** Receipts: `GET /api/v1/stores/{storeId}/invoices` with
  `startDate`, `endDate` (Unix seconds), `status=Settled`, paged with `skip` and `take`
  (100), then R49's payment-method call per invoice; one line per settled payment
  (reference = payment `id`, kind `receipt`, time = `receivedDate`, quantity = `value`).
  On-chain wallet of a BTC place:
  `GET /api/v1/stores/{storeId}/payment-methods/BTC-CHAIN/wallet/transactions?statusFilter=Confirmed`
  gives lines with reference = `transactionHash`, time = `timestamp`, signed quantity =
  `amount`; a wallet line whose hash equals the `txid` of a matched receipt is matched
  to the same movement (the one exception to one line per movement). Balance:
  `GET /api/v1/stores/{storeId}/payment-methods/BTC-CHAIN/wallet`, field
  `confirmedBalance`. For XMR (Monero plugin) only invoice lines are fetched: the
  Greenfield description documents wallet endpoints for on-chain Bitcoin only (our
  assumption; file import covers the rest).
- **R88.** **Binance Pay rows (M7).** For each Binance Pay transaction of the place in
  the period, the order query (R51): one line, reference `prepayId`, kind `receipt`,
  time `transactTime`, quantity `orderAmount` − `commission`, fee `commission`. Refunds
  and balances come by file import with a column template (Q9).

---

## Data

Our own models, in our own terms. "M*n*" is the module that defines the model or the
field. Every model has `company_id` (except the coin) and multi-company record rules.

| Model (M)                                    | Purpose and main fields                                                                                                                                                                                                                                                                                                                                             |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `account.crypto.coin` (M1)                   | code (unique), name, decimals, active. Data: BTC, USDT, XMR (R8).                                                                                                                                                                                                                                                                                                   |
| `account.crypto.coin.setting` (M1)           | company, coin, `on_receipt` (`hold`; M3 adds `convert`) (R45). Unique per company and coin.                                                                                                                                                                                                                                                                         |
| `account.crypto.place` (M1)                  | name, coin, kind, network, public reference, holding account, active; computed quantity and carrying amount (R16). Hook `_crypto_source_rows()` (R82).                                                                                                                                                                                                              |
| `account.crypto.policy` (M1)                 | effective date, state (`draft`, `confirmed`, `superseded`), P1–P12 values, and for each choice: `<choice>_source` (text), `<choice>_chosen_by` (user), `<choice>_chosen_at` (datetime), note; the accounts of R15; journal (R11–R15).                                                                                                                               |
| `account.crypto.price` (M1)                  | coin, quote currency (`res.currency`), price (`Float` digits `(36, 18)` mirrored from a `Char` decimal string, like quantities), time, source, reference (R14).                                                                                                                                                                                                     |
| `account.crypto.lot` (M1)                    | reference `LOT/YYYY/NNNNN`, place, coin, acquired at, quantity and remaining quantity (atomic `Char` + mirror), cost, remaining cost, remaining adjustment, remaining surplus, tax basis, remaining tax basis, origin movement, parent lot, state (R17).                                                                                                            |
| `account.crypto.movement` (M1)               | reference `CRM/YYYY/NNNNN`, place, coin, kind, time, quantity (atomic + mirror), price record, fair value, fee quantity, fee asset, fee value, cost released, adjustment released, tax basis released, book gain, tax gain, partner, linked document (reference field), external refs (JSON), journal entry, policy version, state, reconciliation state (R19–R21). |
| `account.crypto.lot.allocation` (M1)         | movement, lot, quantity, cost, adjustment, surplus and tax basis released, holding days, term (R24–R27, R78).                                                                                                                                                                                                                                                       |
| `account.crypto.log` (M1; kinds added by M3) | time, user, company, kind, record reference, summary, details (JSON), request method, path, parameters (sanitised), HTTP status, duration. No write, no unlink (R66).                                                                                                                                                                                               |
| `account.move.line` (M1, field)              | `crypto_movement_id`, set on lines that touch a holding or adjustment account (R6, R22).                                                                                                                                                                                                                                                                            |
| `payment.provider.crypto.place` (M2)         | provider, place key, place (R41).                                                                                                                                                                                                                                                                                                                                   |
| `payment.transaction` (M2, fields)           | `crypto_movement_ids`, `crypto_pending` (bool), `crypto_error` (text) (R39, R48).                                                                                                                                                                                                                                                                                   |
| `res.company` (M3, fields)                   | `crypto_live_conversions` (bool), `crypto_two_person` (bool) (R56, R62).                                                                                                                                                                                                                                                                                            |
| `account.crypto.exchange.account` (M3)       | name, connector, environment, key fields (R63), dry run, active, places, money journals, limits (R57), withdrawal attestation (user, time), last access check (result, time, detail) (R52, R64).                                                                                                                                                                    |
| `account.crypto.conversion.rule` (M3)        | coin, exchange account, target (reference to `res.currency` or `account.crypto.coin`), share %, trigger, threshold amount and unit, interval and unit, time of day, next run, minimum balance, active (R54).                                                                                                                                                        |
| `account.crypto.conversion` (M3)             | reference `CNV/YYYY/NNNNN`, rule, exchange account, coin, target, quantity requested, `client_ref`, quote (price, gross, fee, expiry, ref), reference price, state, attempts, order ref, filled quantity, average price, gross, fees, movement, error (R58–R61).                                                                                                    |
| `account.crypto.conversion.fill` (M3)        | conversion, exchange ref, time, quantity, price, fee, fee asset.                                                                                                                                                                                                                                                                                                    |
| `account.crypto.change.request` (M3)         | target model and id, changes (JSON; secrets encrypted with the database secret until applied, then erased), requester, requested at, approver, decided at, state (`pending`, `approved`, `rejected`, `expired`, `cancelled`) (R62).                                                                                                                                 |
| `account.crypto.statement` (M5)              | place, source, from, to, reported balance(s), state (R80).                                                                                                                                                                                                                                                                                                          |
| `account.crypto.statement.line` (M5)         | statement, ref, time, kind, asset (reference), quantity, fee, order ref, raw (JSON), match state, movement, note (R81).                                                                                                                                                                                                                                             |
| `account.crypto.statement.template` (M5)     | name, delimiter, decimal mark, date format, time zone, column names, kind value map (R82).                                                                                                                                                                                                                                                                          |

No model or field of Community is changed in meaning; `account.move`, `account.payment`,
`payment.transaction` and `payment.provider` are only extended.

---

## Acceptance tests

### K. Test infrastructure

- **R89.** **No network in tests.** Each module's `_crypto_http_request` raises
  `CryptoConnectorError("unavailable", "Llamada de red bloqueada durante las pruebas", False)`
  when `odoo.tools.config["test_enable"]` is set and the method has not been replaced.
  Tests replace it (`unittest.mock.patch.object`) with a fake server that answers with
  responses shaped exactly as the public documentation shows (sections E.4, E.5, H), and
  records the requests so tests can assert on them.
- **R90.** **Simulator connector.** M3 ships a connector `simulator` — "Simulador (sin
  exchange)" that never opens a connection: its ticker and quote use the latest price
  record of the coin (or a price set on the exchange account form), it fills at once at
  that price, charges a fee percentage set on the form, keeps balances in its own table,
  and treats every account as dry run unless the test context key
  `crypto_simulator_live` is set (only tests set it). It is how M3's tests and demos run
  without an exchange. The simulator can be told, on its form, to answer the next calls
  with: a moved price (+x %), a partial fill (y %) followed by expiry, a timeout on
  `_crypto_sell`, an `insufficient_funds` error, or `can_withdraw` true.
- **R91.** **Common data** (`tests/common.py` of M1, reused by the others): the company,
  rates, accounts, places and policy of D.4; partners "Cliente Ejemplo A" and "Proveedor
  Ejemplo B"; two users of the treasury administrator group, "Ana Admin" and "Beto
  Admin", one of the gestor group, "Carla Gestora", and one of the accountant group,
  "Dario Contador". All names, amounts and references are fictional.

Each test names the requirements it covers. Amounts are in DOP unless a currency is
given. "The entry" means the journal entry of the movement, compared line by line
(account, debit, credit, amount in currency).

### Ledger (M1)

1. (R8, R9, R10) Exact quantities. Post an opening movement of 0.123456789012 XMR at
   P-XMR-W with cost 1,000.00, then a second of 0.000000000001 XMR with cost 0.01. The
   place's quantity is the string `123456789013` atomic units and shows "0.123456789013
   XMR"; the mirror float is not used: patching it to 0 leaves the place's quantity
   unchanged. Selling 0.123456789013 XMR empties both lots with no residue (remaining
   quantities `0`, remaining costs 0.00).
2. (R6) Setting a holding account whose `currency_id` is USD raises "La cuenta de un
   criptoactivo no puede tener una moneda: el saldo en unidades se lleva en el
   submayor."; choosing an `asset_cash` account shows the R7 warning and saves.
3. (R11, R12, R13) With no confirmed policy, posting W1's receipt raises the R12
   message. The policy form opens with every choice empty and "Confirmar política"
   disabled; after Dario Contador picks every option, each choice stores Dario, the time
   (frozen at 2027-01-01 09:00:00 UTC) and the source text of C.3; confirming works.
4. (R16, R18, R27, W3) From L1, record W3's transfer: two entries exactly as W3; L1
   closed; L1b at P-BTC-X with acquisition 2027-01-15 14:00, cost 6,069.50, parent L1;
   the fee movement's book gain 1.83 and, with P8 `each_disposal`, tax gain 1.83.
5. (R25, R27, R34, W4) Starting state of W4; "Registrar venta manual" of 0.00200000 BTC
   with net proceeds USD 109.60 into "Kraken – USD", fee USD 0.40, on 2027-01-20. The
   entry equals W4; allocations: L1b 0.00199000 cost 6,069.50, L3 0.00001000 cost 31.72;
   L3 remaining 0.00099000, cost 3,140.28.
6. (R27, W5) Continue test 5 with W5: the entry equals W5; L3 closed.
7. (R25, average) P1 `average`. P-XMR-W holds A: 1.000000000000 XMR, cost 9,000.00,
   acquired 2027-01-10, and B: 1.000000000000 XMR, cost 12,000.00, acquired 2027-01-12.
   Manual sale of 0.500000000000 XMR on 2027-01-20 for DOP 6,000.00: cost released
   5,250.00, book gain 750.00, allocation from A (0.5, holding days 10); after: A 0.5
   XMR cost 5,250.00, B 1.0 XMR cost 10,500.00.
8. (R26, specific) P1 `specific`, P2 `hifo`, same lots as test 7. Manual sale of 0.5 XMR
   picking B: cost released 6,000.00, gain 0.00. Then a system-made `network_fee` of
   0.001000000000 XMR at a price giving fair value 12.00: taken from B (highest cost per
   unit), cost released 12.00, gain 0.00.
9. (R24, P3 `company`) P1 `fifo`, P3 `company`; confirming the policy is refused while
   P-BTC-W (1105.01) and P-BTC-X (1105.02) have different holding accounts, and works
   once both use 1105.01. Lot X 0.01 BTC received at P-BTC-W on 2027-01-10, cost
   30,000.00; lot Y 0.01 BTC received at P-BTC-X on 2027-01-12, cost 31,000.00. Manual
   sale of 0.005 BTC at P-BTC-X: cost released 15,000.00 from X (the oldest lot of the
   company); P-BTC-X holds 0.005 BTC and P-BTC-W still 0.01 BTC; X has 0.005 BTC left;
   "Verificar submayor" reports no difference.
10. (R36, R38, W7) Starting state of W7; on bill FACP/2027/00001 "Pagar con
    criptoactivos" from P-USDT-B, 200.000000 USDT, price 1.000000 USD per USDT on
    2027-02-10, network fee 1.000000 USDT. The Community payment is USD 200.00 on
    journal CRPG and reconciled; the bill is paid; the two crypto entries equal W7; L2
    keeps 46.500000 USDT, cost 2,836.50.
11. (R37, R47, W6) Starting state of W6. (a) "Devolver en criptoactivos", mode
    `document_amount`, price 40,000.00 USD per BTC, fee 0.00000500 BTC: payment USD
    50.00, credit note paid, entries equal W6(a). (b) On a fresh copy of the state, mode
    `same_quantity` with 0.00100000 BTC, no fee, box ticked: payment USD 40.00; the
    write-off of USD 10.00 (DOP 620.00) credits 4201.04; the credit note is paid; the
    crypto entry equals W6(b).
12. (R28–R30, W8) For each P4 option of W8 (a fresh database state per option, policy
    with that option, P6 = 0.50, P5 as in the table), run "Revaluación de cierre" on
    2027-01-31 and then 2027-02-28 with manual prices 45,000.00 and 52,000.00 USD per
    BTC at 23:59:59. The entries and carrying amounts equal the W8 table; the wizard
    with no price for 2027-03-31 shows "Falta el precio de cierre de BTC para el
    31/03/2027."
13. (R27, R31, R33, W9) After test 12's `fair_value_pl` case, sell 0.00300000 BTC on
    2027-03-05 for net USD 160.00: entry equals W9, book gain 248.00, tax gain 770.00.
    With `revaluation` and P7 = yes, the same sale also has 3501.01 Dr 522.00 / 3502.01
    Cr 522.00.
14. (R33, `on_money`) P8 `on_money`. Lot of 0.00100000 BTC at P-BTC-X, cost 3,050.00,
    acquired 2027-01-15. Manual conversion on 2027-01-20 into 55.000000 USDT at a place
    "Kraken – USDT" (price 1.000000 USD per USDT, rate 61.00, fair value 3,355.00): book
    gain 305.00, tax gain 0.00; the USDT lot has cost 3,355.00 and tax basis 3,050.00.
    Sale of the 55.000000 USDT on 2027-01-25 for net USD 55.00 (DOP 3,355.00): book gain
    0.00, tax gain 305.00. With P8 `each_disposal` instead: tax gains 305.00 then 0.00.
    A supplier payment under `on_money` has an empty tax gain and appears in the R77
    list.
15. (R21, R22) Cancelling test 5's sale restores L1b and L3 to their state before it and
    reverses the entry; cancelling test 5's sale after test 6 is refused ("Este
    movimiento no se puede anular: sus lotes ya se usaron en CRM/…"). A sale of more
    than the place holds raises "No hay suficiente saldo de BTC en Kraken – BTC:
    disponible 0.00099000, requerido 0.00100000." After each of tests 1–14, "Verificar
    submayor" reports no difference.
16. (R75, R76, R78, R79) After tests 4–6 (W3, W4, W5) with a manual price of 50,000.00
    USD per BTC on 2027-01-31 at 23:00: "Tenencias" as of 2027-01-31 shows P-BTC-W and
    P-BTC-X with quantity 0; "Ganancias y pérdidas" for January shows realised book
    gains 586.21 (1.83 + 584.38) and losses 253.15; the CSV export for 2027-01-01 to
    2027-01-31 has the header of R79 and these rows in order: W3 fee (one row, lot L1,
    `cantidad` `-0.00001000`, `ganancia_contable` `1.83`, `dias_tenencia` `3`, `plazo`
    `corto`), W3 transfer out and in (rows with `ganancia_contable` empty), W4 (two
    rows, L1b `-0.00199000` and L3 `-0.00001000`, gains `582.67` and `1.71`: the net
    proceeds 6,685.60 split by quantity into 6,652.17 and 33.43 (R27), less 6,069.50 and
    31.72), W5 (one row, `-253.15`).

### Receipts (M2, M6, M7)

17. (R39–R44, R49, W1) A BTCPay transaction for FAC/2027/00001 (USD 100.00) goes `done`
    on 2027-01-15 14:00; the fake BTCPay server answers the payment-methods call with
    one method `paymentMethodId` `BTC-CHAIN`, `currency` `BTC`, `rate` `50000.00`,
    `paymentMethodFee` `0`, and one payment `id` `aaaa…01-0`, `receivedDate` 1800021600,
    `value` `0.00200000`, `fee` `0.00000000`, `status` `Settled`. Result: Community's
    payment as in W1, M2's entry as in W1, reconciled with the payment's 1109.01 line,
    lot L1 at P-BTC-W; the request carried `Authorization: token <key>` and
    `onlyAccountedPayments=true`. Running post-processing again creates nothing new.
18. (R42, R51, W2) A Binance Pay transaction for FAC/2027/00002 (USD 250.00); the fake
    order query returns `status` `PAID`, `currency` `USDT`, `orderAmount` `250.00`,
    `commission` `2.50`, `prepayId` `383729303729303`, `transactionId`
    `23729202729220282`, `transactTime` 1800021600000; price 1.000000 USD per USDT (Q9).
    Entries as in W2.
19. (R43) Surcharge and overpayment. BTCPay invoice for USD 100.00 with `rate`
    `50000.00`, `paymentMethodFee` `0.00000200`, one settled payment of `0.00210200` BTC
    (status `PaidOver` on the invoice); the transaction amount is USD 100.00. M2's
    entry: 1105.01 Dr 6,411.10 / 1109.01 Cr 6,100.00 (USD −100.00) / 4201.03 Cr 6.10 /
    1102.01 Cr 305.00 with partner Cliente Ejemplo A; the lot's cost is 6,411.10; the
    customer has an outstanding credit of USD 5.00.
20. (R39, R41) Same as test 17 but with no place for `BTC:bitcoin`: the Community
    payment is posted and reconciled, no crypto entry exists, the transaction shows
    "Cobro en criptoactivos pendiente" with "Asigne una ubicación para BTC en la red
    bitcoin en el proveedor BTCPay Ejemplo." and Carla Gestora has an activity. After
    adding the place, "Reintentar" creates the receipt; a second "Reintentar" creates
    nothing.
21. (R44, R49) A BTCPay invoice paid with two settled payments, one `BTC-CHAIN`
    `0.00100000` and one `BTC-LN` `0.00100000` (both `rate` `50000.00`): two receipt
    movements at P-BTC-W and "BTCPay – Lightning", 3,050.00 each, one entry clearing the
    USD 100.00 outstanding line.
22. (R46) A provider refund transaction whose glue returns `0.00125000` BTC at
    `40000.00` on 2027-02-05 for credit note RFAC/2027/00001: the entries equal W6(a)
    without the fee lines.

### Conversion (M3, with the simulator)

Common data for tests 23–32: exchange account "Simulador" (connector `simulator`, fee
0.40 %), places "Simulador – BTC" (account 1105.02) and money journal "Simulador – USD"
(account 1106.01); rule for BTC: target USD, share 100 %, trigger `on_receipt`; BTC set
to `convert`; limits: per conversion DOP 50,000.00, per day DOP 80,000.00, minimum DOP
100.00, maximum deviation 1.00 %, attempts 3. Price records BTC/USD 50,000.00 at each
receipt time. A "receipt" in these tests is a `receipt` movement posted at "Simulador –
BTC" through M1's API with the receipt's value as cost (M3 does not depend on M2), at
rate 61.00 (BTC worth DOP 3,050,000.00). "Live" means: company switch on, account not in
dry run, limits set, access check passed, and context `crypto_simulator_live`.

23. (R45, R56) BTC set to `hold`: a receipt of 0.00200000 BTC directly at "Simulador –
    BTC" (an opening movement stands in for a deposit) creates no conversion and no
    queue. BTC set to `convert` but the company switch off: the queue is 0.00200000; no
    conversion is created; the rule shows "Conversiones reales desactivadas".
24. (R56, R90) Dry run (switch on, account in dry run): a receipt of 0.00200000 BTC
    gives a conversion in state `simulated` with quote price 50,000.00, gross USD
    100.00, fee USD 0.40; no movement, no entry; a log row "Orden simulada".
25. (R54, R59, R61) Live: a receipt of 0.00200000 BTC at 50,000.00 on 2027-01-20 (rate
    61.00) gives, in the same cron run triggered by the receipt, a conversion `filled`
    and a `conversion_out` movement whose entry is 1106.01 Dr 6,075.60 (USD 99.60) /
    1105.02 Cr 6,100.00 / 6201.01 Dr 24.40. The queue is 0.
26. (R54 share) Share 40 %: a receipt of 0.00200000 BTC queues 0.00080000 BTC; the
    conversion sells 0.00080000 BTC; 0.00120000 BTC stays held.
27. (R54 threshold, schedule) Trigger `threshold` DOP 10,000.00: a first receipt of
    0.00200000 BTC (DOP 6,100.00) gives no conversion; a second one, making the queue
    worth DOP 12,200.00, converts 0.00400000 BTC. Trigger `schedule` every 1 day at
    18:00 (America/Santo_Domingo): a receipt at 10:00 is converted by the run at 18:00
    (frozen time 22:00 UTC), not before.
28. (R57) Live, per-conversion maximum DOP 5,000.00: a queue of 0.00200000 BTC (DOP
    6,100.00) sells 0.00163934 BTC (the largest step-rounded quantity worth at most
    5,000.00) and leaves the rest queued. Daily maximum DOP 8,000.00 after a filled
    conversion worth DOP 6,100.00 that day: the next conversion is reduced to fit DOP
    1,900.00; when the remaining room is below the minimum, state `limit_reached`, and
    the next day it runs.
29. (R59 price moved) The simulator quotes 2 % below the ticker: state `price_moved`,
    attempt 1; two more runs, still 2 % off: `failed` with "El precio se movió más de lo
    permitido" and an activity for Ana Admin and Beto Admin. No order was sent.
30. (R59 partial) The simulator fills 60 % then expires the order: one movement for
    0.00120000 BTC, the conversion ends `partially_filled` then closed with 0.00080000
    BTC returned to the queue; the next run sells it.
31. (R60) The simulator times out on `_crypto_sell` but records the order: the
    conversion stays `submitted`; no second `_crypto_sell` call is made; the next run's
    `_crypto_status(None, client_ref)` returns `filled` and the movement is posted once.
32. (R55, R59) The simulator raises `insufficient_funds`: the conversion goes to
    `waiting_funds`; after an opening movement adds BTC, it completes.

### Safety (M3)

33. (R62) With "Exigir aprobación de una segunda persona" on, Ana Admin turns on
    "Permitir conversiones reales": the setting stays off and a change request exists
    (requester Ana); Ana cannot approve it ("No puede aprobar su propia solicitud.");
    Beto approves; the setting is on; the log has both names. Turning the two-person
    rule off by Ana creates a request; turning it on was immediate. A request older than
    7 days becomes `expired` and cannot be approved.
34. (R63, R66) After saving key `KEY-EJEMPLO` and secret `U0VDUkVULUVKRU1QTE8=` on an
    exchange account: neither string appears in any `account.crypto.log` row, in the
    exchange account's chatter, in the form's read by a gestor user (access error), in a
    change request's displayed values ("••••"), or in a forced connector error's text.
    `write` and `unlink` on a log row raise for every user including the superuser
    environment used by the test.
35. (R64) The simulator reports `can_withdraw` true: leaving dry run is refused with
    "Esta clave puede retirar fondos. Cree una clave sin permiso de retiro."; with
    `None`, leaving dry run requires the attestation box and stores the user and time.
36. (R65) Calling `_crypto_http_request` with a path that is not in
    `_crypto_allowed_paths()` raises "Ruta no permitida por diseño: …" before the fake
    server is called (the fake records no request).

### Reconciliation (M5, M6)

37. (R82, R83, R86, R87) After test 17 and test 21, a BTCPay statement for P-BTC-W for
    January: the fake server returns the two invoices (paged: first page `take=100`
    returns both), their payments, and wallet transactions with `transactionHash` equal
    to the on-chain payment's txid (`amount` `0.00100000`, `status` `Confirmed`) plus an
    unknown one (`amount` `-0.00050000`); balance `confirmedBalance` `0.00050000`.
    Result: the receipt lines `matched`; the wallet line with the known hash `matched`
    to the same movement; the unknown line `missing_in_books`; the balance difference
    0.00000000 − 0.00050000 shown; "Crear movimiento" on the unknown line opens
    "Registrar traslado" prefilled with −0.00050000 BTC.
38. (R82, R83) File import with a template (delimiter `;`, decimal `,`, date
    `%d/%m/%Y %H:%M`, time zone America/Santo_Domingo) of three rows: one with the
    reference of an existing movement and the same quantity (`matched`), one with no
    reference but the same quantity as an unmatched movement 30 hours later
    (`suggested`), one with the same reference and a quantity differing by one atomic
    unit (`quantity_differs`). Importing the same file again adds no line.

### Kraken connector (M4)

Common data for tests 39–47: exchange account "Kraken Ejemplo" (connector `kraken`),
secret = the documented example secret of R69, key `clave-ejemplo`, places "Kraken –
BTC" (P-BTC-X) and money journal "Kraken – USD"; the fake server answers
`GET /0/public/Assets` with `XXBT` (`altname` `XBT`, `decimals` 10, `status` `enabled`)
and `ZUSD` (`altname` `USD`, `decimals` 4, `status` `enabled`), and
`GET /0/public/AssetPairs` with `XXBTZUSD` (`altname` `XBTUSD`, `base` `XXBT`, `quote`
`ZUSD`, `pair_decimals` 1, `lot_decimals` 8, `ordermin` `0.00005`, `costmin` `0.5`,
`status` `online`). These shapes are those of Kraken's published examples.

39. (R69) Signature: with Kraken's example secret, nonce `1616492376594`, path
    `/0/private/AddOrder` and body
    `nonce=1616492376594&ordertype=limit&pair=XBTUSD&price=37500&type=buy&volume=1.25`,
    the connector's signing function returns
    `4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+UClSV5n9E6aSS8MPtnRfp32bAb0nmbRn6H8ndwLUQ==`.
40. (R69) Nonces: with time frozen at 1800021600000 ms, two private calls send nonces
    `1800021600000` and `1800021600001`; with the stored last nonce at `1800021600005`,
    the next call sends `1800021600006`.
41. (R71, R64, R73) Access check: `GetApiKeyInfo` returns `permissions` [`query-funds`,
    `query-open-trades`, `query-closed-trades`, `modify-trades`, `query-ledger`] and
    `ip_allowlist` [`203.0.113.10`]: `can_read` and `can_trade` true, `can_withdraw`
    false, the account may leave dry run. The same with `withdraw-funds` added:
    `can_withdraw` true and leaving dry run is refused (R64's message). With
    `add-withdraw-address` instead: also refused. With an empty `ip_allowlist`: allowed,
    and the detail contains "Recomendado: limite la clave a la IP del servidor."
42. (R71, R72) Markets: `_crypto_markets(["BTC"])` gives `market` `XBTUSD`, `target`
    `USD`, `min_quantity` 5000 (atomic), `quantity_step` 1, `price_decimals` 1, status
    `online`; with the pair's `status` `post_only`, status `offline` and the rule shows
    "Kraken no ofrece BTC/USD para esta cuenta."
43. (R56, R71) Dry run: ticker `b` [`50000.0`, `1`, `1.000`]; TradeVolume
    `fees.XXBTZUSD.fee` `0.4000`; maximum deviation 1.00 %; a queue of 0.00200000 BTC.
    The fake records one `POST /0/private/AddOrder` whose body is exactly
    `nonce=<n>&ordertype=limit&type=sell&volume=0.00200000&pair=XBTUSD&price=49500.0&timeinforce=IOC&oflags=fciq&cl_ord_id=oes1-<id>&deadline=<t>&validate=true`
    and answers
    `{"error": [], "result": {"descr": {"order": "sell 0.00200000 XBTUSD @ limit 49500.0"}}}`;
    the conversion is `simulated`; no movement.
44. (R71, R59, R61) Live: same as test 43 without `validate`; AddOrder answers `txid`
    [`OQCLML-BW3P3-BUCMWZ`]; the next run's QueryOrders answers `status` `closed`, `vol`
    `0.00200000`, `vol_exec` `0.00200000`, `cost` `100.00000`, `fee` `0.40000`, `price`
    `50000.0`, `trades` [`TCCCTY-WE2O6-P3NB37`]; QueryTrades gives that trade with `vol`
    `0.00200000`, `price` `50000.0`, `fee` `0.40000`, `time` 1800021660. P-BTC-X holds
    one lot of 0.00200000 BTC with cost 6,100.00; with rate 61.00 the entry is 1106.01
    Dr 6,075.60 (USD 99.60) / 6201.01 Dr 24.40 / 1105.02 Cr 6,100.00.
45. (R70, R60) Errors: each Kraken error string of R70 makes the connector raise the R55
    code of the table. AddOrder times out: no second AddOrder is sent; the next run
    calls OpenOrders with `cl_ord_id=oes1-<id>` (empty), then ClosedOrders with the same
    `cl_ord_id` (returns the order, `closed`, fully executed) and the conversion is
    `filled` once.
46. (R71, R82, R83) Reconciliation: Ledgers (first page with `cursor.next` `abc`, second
    page without cursor) returns a `deposit` of `0.0030000000` `XXBT` (ledger id
    `L4UESK-KG3EQ-UFO4T5`, `refid` `FTQcuak-V6Za8qrWnhzTx67yYHz8Tg`), a `trade` of
    `-0.0020000000` `XXBT` with `refid` `TCCCTY-WE2O6-P3NB37` and a `trade` of `99.6000`
    `ZUSD` with the same `refid`. After test 44, the BTC trade line is `matched` to the
    conversion movement; the USD line goes to the "Dinero" tab; the deposit line is
    `missing_in_books` until a transfer of 0.00300000 BTC into P-BTC-X is recorded.
47. (R65, R71) Every path in `_crypto_allowed_paths()` of the Kraken connector is in
    R71's list; a call to `/0/private/Withdraw` raises before the fake server is
    reached.

### Journeys (HttpCase tours)

Each tour runs in a browser with the Spanish language active and checks the Spanish
labels named in this spec.

- Tour A (R11–R13): Dario Contador opens "Política", picks every option, sees each
  option's source text, confirms.
- Tour B (R36): Carla Gestora opens FACP/2027/00001, clicks "Pagar con criptoactivos",
  picks P-USDT-B, types 200, sees the preview of W7's entry, posts; the bill shows
  "Pagado".
- Tour C (R52, R54, R62, R64): Ana Admin creates an exchange account with the simulator,
  runs "Verificar permisos", creates a rule, turns off dry run; a change request
  appears; Beto Admin logs in and approves it.
- Tour D (R80–R86): Carla Gestora imports test 38's file, confirms the suggested line,
  explains the differing one, and marks the statement "Conciliado".

---

## Integrations

| Service                         | Used by | What                                                                                                                                                                               | Public description (sources file)                                                                                     |
| ------------------------------- | ------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| BTCPay Server Greenfield API v1 | M6      | invoice payment methods and payments; store invoices; on-chain wallet transactions and balance; read-only permissions `btcpay.store.canviewinvoices`, `btcpay.store.canviewwallet` | https://docs.btcpayserver.org/API/Greenfield/v1/swagger.json (section 2)                                              |
| Binance Pay merchant API        | M7      | order query v2; payment notification fields; refund fields (for the provider module)                                                                                               | https://developers.binance.com/docs/binance-pay/api-order-query-v2 and neighbouring pages (section 2)                 |
| Kraken Spot REST API            | M4      | public Assets, AssetPairs, Ticker; private GetApiKeyInfo, Balance, TradeVolume, AddOrder, QueryOrders, OpenOrders, ClosedOrders, QueryTrades, CancelOrder, Ledgers                 | https://docs.kraken.com/openapi/spot-rest.yaml and https://docs.kraken.com/api/docs/guides/spot-rest-auth (section 3) |

No other external service is called. No price feed is called except the exchange's own
ticker through a connector (R29).

## Out of scope

- **Withdrawals** from any exchange, and any sending of coins from the business's own
  wallets (BTCPay payouts, Lightning payments). The module records such movements when a
  person enters them (R34) or when reconciliation finds them (R85); it never makes them.
  Moving received coins from an own wallet to the exchange is therefore a manual step
  (R53).
- Swap-service connectors (Exolix, Trocador and others), Gemini and Binance Convert
  connectors: separate issues after M3 (H.4, Q5).
- Filing tax returns or producing a DGII or IRS form. The reports and the export give
  the figures; no official crypto form exists in the Dominican Republic (DGII, consulta
  of October 2023).
- Staking, earn products, mining, airdrops, NFTs, margin and derivatives, lending.
- Lightning channel accounting (channel opening and closing costs, routing fees earned).
  A Lightning node balance is a place like any other.
- Restating past periods when the policy changes (R32), and IFRS 13 fair-value hierarchy
  disclosures beyond the data the reports give.
- Price feeds other than the processor's rate, exchange fills, the connector's ticker
  and prices typed by a person.
- Consolidation across companies.

## Open questions

The same questions go to the maintainer with the pull request. Each has a default, which
this spec already follows, so implementation can start without waiting.

- **Q1. Module split and names.** Seven modules (A.1). Default: as specified; M6 and M7
  only once their provider modules exist.
- **Q2. Overpayments.** Extra value received beyond the payment and the surcharge
  becomes an outstanding credit on the customer's receivable (R43). Default: as
  specified; alternative is a dedicated liability account.
- **Q3. Two-person rule.** Off by default, so a one-person business can use the module.
  Default: off; the setup screen recommends it when the company has two or more treasury
  administrators.
- **Q4. Remeasurement.** Always run by a person (R28), never by a scheduled job.
  Default: manual only.
- **Q5. Next connectors.** Default order: Gemini, Binance Convert (Dominican businesses
  that take Binance Pay), then a swap service for XMR (Exolix or Trocador depending on
  the business's country).
- **Q6. Coins shipped.** BTC, USDT and XMR only (R8). Default: those three; others added
  as data by the business.
- **Q7. Simulator in production.** The simulator connector (R90) is visible to
  administrators for demos and always counts as dry run outside tests. Default: visible.
- **Q8. Binance Pay provider module name.** M7 depends on it. Default:
  `payment_binance_pay`; M7's manifest is fixed when the Binance Pay spec settles it.
- **Q9. What Binance Pay credits to the merchant.** This spec assumes the merchant is
  credited in the order currency, net of `commission`, and that the provider module
  keeps the price it used to turn the document amount into the order amount (R51).
  Default: as assumed; to be confirmed by the Binance Pay spec.
- **Q10. Ley 30-26.** Secondary sources and a published draft regulation say the law
  brings crypto assets into capital assets (Código Tributario art. 289); we could not
  read the law's scanned text. Default: P9 offers `capital`, `ordinary` and `undecided`
  as labels with their sources; no computation depends on it.
- **Q11. FASB ASU 2023-08 text.** FASB's site refused our request (HTTP 403); the
  summary in C.3 comes from the AICPA's Journal of Accountancy. Default: keep the option
  with that source; the maintainer may add the primary link.
- **Q12. NIIF para PYMES.** Dominican small businesses may report under IFRS for SMEs,
  which we did not read (its text is behind a registration). Default: no specific
  option; the accountant picks among P4's options.
