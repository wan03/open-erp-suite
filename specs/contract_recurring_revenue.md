---
module: contract_revenue_report, contract_payment_token, website_sale_contract
status: ready
spec_session: 00c92b9c-4e5a-4bd0-9b24-72fbc796e218
date: 2026-11-30
---

# Recurring revenue on OCA contracts: monthly revenue report, automatic card charges, and buying contracts in the shop

## Purpose

Businesses that sell services by the month or year (software plans, support, hosting,
maintenance) keep their customer agreements in OCA's `contract` family, the suite's
subscriptions engine (`specs/oca-replacements.md` S1, Q2). That family invoices on
schedule. It cannot answer "how much recurring revenue did we have, gain and lose each
month". It cannot charge a customer's saved card when an invoice falls due. A customer
cannot buy a contract product in the online shop and have the contract set up and paid.

This spec covers survey rank P7 with three small modules:

- **`contract_revenue_report`**: monthly recurring revenue (MRR), with the month's new,
  expansion, reactivation, contraction and churn movements, per contract and per month.
  Owners and accountants use it.
- **`contract_payment_token`**: charges the saved payment method (a Community payment
  token) when a contract's invoice is issued. It retries failed charges, holds charges
  whose outcome is unknown, and emails the customer. Accountants and the customer (in
  the portal) use it.
- **`website_sale_contract`**: shop customers buy contract products. The checkout saves
  their payment method, the contract is created, and the first period is invoiced and
  paid in one step. Shop customers and the shop owner use it.

## Terms

| Term                   | Meaning                                                                                                                                   |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| Contract               | An OCA `contract.contract` record with `contract_type` = `sale` (customer contract). Purchase contracts are never in scope.               |
| Contract line          | A `contract.line` of a contract.                                                                                                          |
| Line MRR               | The line's stored `monthly_recurring` value from OCA `contract` 19.0 (R2).                                                                |
| Contract MRR on a day  | The sum of line MRR of the contract's lines that run on that day (R3, R4).                                                                |
| Closing day of a month | The last calendar day of the month. For the month that contains the as-of date, the as-of date itself (R5).                               |
| Revenue row            | One stored record per contract and month, with that month's opening and closing MRR and its movement (R6).                                |
| Movement               | Closing MRR minus opening MRR of a revenue row, classified as new, expansion, reactivation, contraction, churn or unchanged (R7).         |
| Freeze date            | A company date up to which revenue rows are never recomputed (R12).                                                                       |
| Payment method / token | A Community `payment.token`: a card or account saved at a payment provider, shown to users as e.g. `•••• 4242`.                           |
| Usable token           | A token that may be charged for a given contract (R20).                                                                                   |
| Charge attempt         | A record of one try to collect one invoice of a contract with its token (R24–R36).                                                        |
| Automatic charging     | The contract option of R19. When on, invoices from the contract's scheduled invoicing are charged to its token.                           |
| On hold                | A contract state in which no automatic charge is sent, because a previous outcome is unknown or a user asked for it (R32).                |
| Charge failing         | A contract with an invoice whose automatic attempts have run out and which is still unpaid (R29).                                         |
| Contract product       | A product with OCA `product_contract`'s "Is a contract" set. Its recurrence, term, renewal and start-date settings come from that module. |
| Website order          | A `sale.order` with a `website_id` (created through the shop). Confirmed through a payment transaction.                                   |

---

# Part 0. Where the contract family stands (read on 2026-11-30)

Read from OCA/contract branch 19.0 at commit `fa29fddf73767a2b18c9fa3393ec9ffbaf7b9100`.
The pinned releases (`specs/oca-replacements.md` §5.3) are `contract` 19.0.1.7.1.4,
`product_contract` 19.0.2.0.1.1, `contract_sale` 19.0.1.0.0.4 and `contract_termination`
19.0.1.0.2. `contract_line_successor` 19.0.1.0.2 comes in as a dependency of
`contract_termination`. Community 19.0 was read from the OCA CI image (`/opt/odoo`).
Sources and hashes are in `specs/_sources/contract_recurring_revenue.md`.

## 0.1 What we build on (not re-specified)

- **Recurring invoicing** (`contract`). A daily scheduled action
  (`cron_recurring_create_invoice`) creates **draft** customer invoices for contracts
  whose next invoice date has come. Each invoice line keeps a link to its contract line
  (`account.move.line.contract_line_id`). A contract whose invoicing fails is flagged
  (`invoice_generation_error`) without blocking the others. The contract form also has a
  manual "create invoices" button (`recurring_create_invoice`). It also invoices dates
  still in the future.
- **Line MRR** (`contract`, added by OCA PR #1435 in May 2026, present in 19.0.1.7.1).
  `contract.line.monthly_recurring` is a stored monetary field: the line's untaxed
  subtotal after discount, divided by the number of months in one invoicing period.
  Sections and notes have 0. A pivot view on contract lines sums it. That gives
  **today's** MRR by contract or product. It keeps no history.
- **Line lifecycle** (`contract_line_successor`). A line has a start date and an
  optional end date. It can be stopped (end date set), suspended (stopped, plus a
  successor line later), cancelled (`is_canceled`) or renewed. Auto-renew lines get a
  later end date before their notice date, or a successor line when the company option
  `create_new_line_at_contract_line_renew` is on. A successor line points to its
  predecessor.
- **Termination** (`contract_termination`). A contract can be terminated with a reason
  (`contract.terminate.reason`), a comment and a date. Its lines are stopped at that
  date, or at their last invoiced date when the "keep invoiced period" option is used.
  Only users in the group `contract_termination.can_terminate_contract` may do it.
- **Sale order → contract** (`product_contract`). When a sale order with contract
  products is confirmed, one contract is created per contract template (company option
  `create_contract_at_sale_order_confirmation`, on by default). Each contract line gets
  the order line's price, quantity, discount, start date, end date (start + term − 1
  day), recurrence, auto-renew and notice settings. A contract line links back to its
  order line (`sale_order_line_id`), and invoice lines it produces link to that order
  line too. Upsell orders that name an existing contract line stop it and create a
  successor line. Contract product lines are excluded from the order's own invoicing:
  `qty_to_invoice` is 0 and the invoice status is "nothing to invoice".
- **Portal** (`contract`). Customers see their contracts at `/my/contracts` and
  `/my/contracts/<id>`.
- **Payments** (Community `payment`, `account_payment`). Providers that support it can
  save a token. A transaction with operation `offline` charges a token without the
  customer present (`_charge_with_token`). Transactions linked to invoices
  (`invoice_ids`) create a posted payment reconciled with those invoices when they reach
  `done` (`_post_process`). `payment.provider._is_tokenization_required(**kwargs)` is
  the hook a module uses to make saving the payment method compulsory. When it returns
  true, only providers with `allow_tokenization` are offered, and the "save my details"
  choice is hidden because saving is implied. The demo provider (`payment_demo`) saves
  tokens whose later charges end in a chosen state (`demo_simulated_state`: done,
  pending, cancel, error). Tests use it.

## 0.2 What is missing (filled by this spec)

1. **No revenue history.** Nothing records MRR by month or classifies its changes.
   Odoo's public documentation describes subscription reports that show MRR change over
   time and by kind of change. That is the behaviour to provide, in our own design.
2. **No automatic charge.** No 19.0 module of the contract family charges a token. OCA
   had `contract_payment_auto` (10.0, 12.0, 16.0; never ported further). Its design:
   auto-pay flag; token on the contract or the partner; post the invoice, then charge; N
   retries H hours apart; customer emails; after the last retry it switched auto-pay off
   and cleared the token. OCA PR #1586 (open, 19.0) adds automatic payment to
   `subscription_oca`, not to `contract`.
3. **No shop purchase.** OCA/e-commerce has no contract module on any branch. An OCA
   `website_sale_contract` was proposed for 10.0 (OCA/contract PR #88) and closed
   without merge. A 16.0 cart restriction (OCA/e-commerce PR #842) was also closed
   without merge.
4. **Double billing found by reading code (not measured; no database available to this
   session).** In Community 19.0, a paid shop order with the "automatic invoice" setting
   (`sale.automatic_invoice`) calls `_force_lines_to_invoice_policy_order()`. That
   method writes `qty_to_invoice = product_uom_qty − qty_invoiced` on every confirmed
   line and overrides `product_contract`'s 0. The order would then invoice the contract
   product, and the contract would invoice the same first period again. R46 prevents
   this, and acceptance test 32 checks it.

## 0.3 Prior art and the choices made

| Question                    | Prior art                                                                                                                                                                                                                       | Choice here                                                                                                                                                                                                                                                                                                                                 |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| How MRR movements are found | OCA/spreadsheet PR #118 (open, for `subscription_oca`) derives a "new" event at the start date and a "churn" event at the close, from current state only. Its own description says expansion and contraction are lost.          | Measure each contract's MRR on every month's closing day from the dated contract lines, and classify the difference (R3–R7). Upsells through `product_contract` or the successor wizard keep dated history, so expansion and contraction are found. In-place edits of a line's price rewrite history, so closed months can be frozen (R12). |
| Post or charge first        | `contract_payment_auto` (16.0) posts the invoice, then charges. PR #1586 keeps the invoice in draft and posts it only after the charge succeeds.                                                                                | **Post, then charge** (our design, Q3). For a Dominican company, posting issues the e-CF (`l10n_do_ecf` R21) and can fail on fiscal checks. Charging first could take money for an invoice that then cannot be posted. Posting first never takes money without a posted invoice. A failed charge leaves a normal receivable.                |
| Unknown outcomes            | Odoo's public documentation describes stopping further automatic charges after a failed payment until a person has checked, so that a payment that did go through is not charged twice. PR #1586 skips invoicing while flagged. | "On hold" (R32): only when the outcome is unknown, or by a user's choice. Invoicing goes on as usual. Only the charging stops.                                                                                                                                                                                                              |
| Where the token lives       | 16.0: on the contract, with a partner-level fallback. PR #1586: on the subscription, with a partner fallback.                                                                                                                   | On the contract only (R20). No partner-level default, which keeps "which card pays which contract" explicit.                                                                                                                                                                                                                                |
| Number of modules           | The survey sketched two (`contract_revenue_report`, `website_sale_contract`).                                                                                                                                                   | Three. Automatic charging works without the shop: tokens can be saved from the portal (`/my/payment_method`) or by paying an invoice online. The report needs neither (Q1).                                                                                                                                                                 |

## 0.4 Names

No 19.0 or older OCA module, and no `odoo*-addon-*` package on PyPI, is named
`contract_revenue_report`, `contract_payment_token` or `website_sale_contract` (checked
2026-11-30). `contract_payment_auto` exists in OCA (PyPI
`odoo-addon-contract-payment-auto`, 16.0), so that name is not reused. None of the three
names uses "Odoo" or an Enterprise app's name (`standards/naming.md`).
`docs/module-names.md` needs the three rows (Q12).

## 0.5 Module facts

| Item                 | `contract_revenue_report`     | `contract_payment_token`                  | `website_sale_contract`                                      |
| -------------------- | ----------------------------- | ----------------------------------------- | ------------------------------------------------------------ |
| Version              | `19.0.1.0.0`                  | `19.0.1.0.0`                              | `19.0.1.0.0`                                                 |
| Licence              | `AGPL-3`                      | `AGPL-3`                                  | `AGPL-3`                                                     |
| Author               | `open-erp-suite contributors` | same                                      | same                                                         |
| `development_status` | `Beta`                        | `Beta`                                    | `Beta`                                                       |
| Depends              | `contract`                    | `contract_termination`, `account_payment` | `website_sale`, `product_contract`, `contract_payment_token` |
| Test-only            | —                             | `payment_demo`                            | `payment_demo`, `payment_custom`                             |
| `auto_install`       | no                            | no                                        | no                                                           |

- The OCA modules are AGPL-3. `standards/licences.md` allows depending on them. No code
  is copied from them, from `contract_payment_auto`, or from OCA PRs #1586 and #118.
- Tests need the pinned OCA packages: `odoo-addon-contract==19.0.1.7.1.4`,
  `odoo-addon-contract_termination==19.0.1.0.2`,
  `odoo-addon-contract_line_successor==19.0.1.0.2` and
  `odoo-addon-product_contract==19.0.2.0.1.1`, in `test-requirements.txt`. All four are
  released on PyPI.

---

# Behaviour

## A. Recurring revenue figures (`contract_revenue_report`)

- **R1.** Only lines of customer contracts count (`contract_type` = `sale`). A line
  counts when it has no `display_type` (not a section or note) and is not cancelled
  (`is_canceled` false). Archived contracts count like active ones: archiving hides a
  record and does not undo revenue (our design, Q14). Purchase contracts never count.
- **R2.** A line's MRR is its `monthly_recurring` value as OCA `contract` stores it, in
  the contract's currency, taxes excluded. That is the line's subtotal after discount
  (`price_subtotal`), divided by the months in one invoicing period: months per unit ×
  `recurring_interval`. The months per unit are 1/30 per day, 7/30 per week, 1 per month
  and per "month last day", 3 per quarter, 6 per semester and 12 per year. The module
  does not compute its own figure, so the report and the contract-line pivot always
  agree.
- **R3.** A line runs on day `d` when `date_start` ≤ `d` and either it has no `date_end`
  or `date_end` ≥ `d`. The end date is the last day of service.
- **R4.** A contract's MRR on day `d` is the sum of the MRR of its counting lines (R1)
  that run on `d` (R3), in the contract's currency. A negative sum counts as 0.
- **R5.** Each month is measured on its closing day, normally its last calendar day. The
  month that contains the as-of date of a computation is measured on the as-of date and
  marked "in progress". Months after it are not computed. So a line that ends on 31
  March counts in March's closing MRR and disappears in April. A line that starts on 1
  April first counts in April. A line that ends on 15 March is gone from March's closing
  MRR. (Our design, Q5: revenue counts through the last day of service, and a loss shows
  in the first month that closes without it.)
- **R6.** For each contract and month, a revenue row exists when the opening or closing
  MRR is above 0:
  - **closing MRR** = the contract's MRR on the month's closing day (R4, R5);
  - **opening MRR** = the closing MRR of the contract's row for the previous month, or 0
    if there is none;
  - **movement** = closing − opening.
- **R7.** Each row's movement has exactly one kind:

  | Opening | Closing           | Kind         | Extra condition                                                       |
  | ------- | ----------------- | ------------ | --------------------------------------------------------------------- |
  | 0       | > 0               | new          | no earlier row of the contract has closing > 0                        |
  | 0       | > 0               | reactivation | an earlier row of the contract (frozen ones included) has closing > 0 |
  | > 0     | > opening         | expansion    | —                                                                     |
  | > 0     | > 0 and < opening | contraction  | —                                                                     |
  | > 0     | 0                 | churn        | —                                                                     |
  | > 0     | = opening         | unchanged    | movement 0                                                            |

  A contract that starts and ends between two closing days never has a row. This
  limitation is documented in the module's USAGE.md.

- **R8.** Rows also carry company-currency amounts, using Community's rate of the
  company's currency for the contract's currency on the closing day (the latest rate on
  or before that day, as `res.currency._convert` does):
  - closing (company) = closing MRR converted on the closing day, rounded to the company
    currency;
  - opening (company) = closing (company) of the previous row, or 0;
  - movement (company) = movement converted on the closing day, rounded;
  - **currency effect** = closing (company) − opening (company) − movement (company).

  When the contract's currency is the company's, the currency effect is 0. Each row
  therefore balances in both currencies. Rate changes never appear as expansion or
  contraction.

- **R9.** The **month summary** has one line per company and month. Its additive figures
  are sums over that company's rows for the month:
  - opening MRR;
  - new, expansion, reactivation, contraction and churn (contraction and churn are
    negative numbers);
  - currency effect;
  - closing MRR = opening + all movements + currency effect.

  It also shows:
  - ARR = 12 × closing MRR;
  - contracts active at opening (rows with opening > 0);
  - new contracts, reactivated contracts and churned contracts (row counts by kind);
  - contracts active at close (rows with closing > 0);
  - three rates, each rounded half-up to two decimals and left empty when opening MRR is
    0:
    - **gross MRR churn %** = −(churn + contraction) ÷ opening × 100;
    - **contract churn %** = churned contracts ÷ contracts active at opening × 100;
    - **net revenue retention %** = (opening + expansion + contraction + churn) ÷
      opening × 100.

  New and reactivated revenue are left out of retention.

- **R10.** **Computation.** A computation takes an as-of date (today by default). It
  recomputes every month from a start month to the as-of month and replaces those
  months' rows. The start month is the later of two months: the month of the earliest
  `date_start` among counting lines, and the month after the company's freeze date. It
  runs once a day from a scheduled action, and on demand from a "Recompute" button that
  managers can use. Running it twice on unchanged data gives identical rows. Each
  company is computed separately, in its own currency. The summary shows when each
  company was last computed.
- **R11.** Contract changes appear only after the next computation. Saving a contract
  starts no computation.
- **R12.** **Freeze date** (company setting, managers only). It must be the last day of
  a month; any other date is refused with a message. Rows of months that end on or
  before it are never deleted or changed by a computation. The first month after it
  takes its opening MRR from the frozen month's closing (R6). A manager may move the
  date back. The next computation then recomputes the unfrozen months from contract
  data. Without a freeze date, editing a line's price in place changes every month in
  which the line ran (our design: the report reads contract history and keeps no copy of
  its own except in frozen months).
- **R13.** Rows and the summary are read-only for every user. Only a computation writes
  them.

## B. Report screens (`contract_revenue_report`)

- **R14.** Menu **Invoicing ▸ Reporting ▸ Recurring revenue** opens the month summary.
  It is a list (latest month first, grouped by company when more than one is allowed)
  and a line graph of closing MRR by month. Managers see a "Recompute" button. The "in
  progress" month is marked in the list.
- **R15.** Menu **Invoicing ▸ Reporting ▸ Recurring revenue by contract** opens the
  revenue rows:
  - a pivot, by default with month in rows, movement kind in columns and movement
    (company currency) as the measure;
  - a bar graph, by default with movement (company currency) by month, stacked by kind;
  - a list.

  Filters and groupings: month, movement kind, customer (commercial entity), customer
  country, salesperson (the contract's responsible user), contract template, contract
  and company. Measures (all additive): opening, closing, movement and currency effect
  in company currency, plus a row count.

- **R16.** The contract form gets a "Revenue history" smart button. It opens that
  contract's rows in the list view.
- **R17.** Rates (R9) appear only in the month summary, because they cannot be added
  across months or companies.

## C. Automatic charging: set-up (`contract_payment_token`)

- **R18.** Company settings (Invoicing settings, managers only), per company:

  | Setting                                                   | Range             | Default |
  | --------------------------------------------------------- | ----------------- | ------- |
  | Automatic retries after a declined charge                 | 0–10              | 3       |
  | Days between retries                                      | 1–30              | 3       |
  | Stop contracts unpaid this many days after the last retry | 0–365 (0 = never) | 0       |
  | Email the paid invoice after a successful charge          | on / off          | on      |

  Values outside a range are refused when the settings are saved.

- **R19.** Contract templates and contracts get a **Charge automatically** option, off
  by default. It lives on the template model that contracts extend, so OCA `contract`'s
  template onchange copies it to a contract when its template is chosen. This includes
  contracts that `product_contract` creates from orders. Only customer contracts show
  it.
- **R20.** A contract gets a **Payment method** field (a Community payment token). A
  token is usable for the contract when all of these hold:
  1. it is active;
  2. its partner's commercial entity is the contract partner's commercial entity;
  3. its company is the contract's company;
  4. its provider is enabled or in test mode, and allows tokenization;
  5. its provider does not capture manually (`capture_manually` off).

  Choosing a token that breaks 1–5 is refused, with a message that names the condition
  broken. A contract may have charging on and no token. R34 then applies at charge time.

- **R21.** In Community's dialog that lists what uses a token
  (`payment.token.get_linked_records_info`), each contract that has the token shows with
  its name and a link.
- **R22.** A token that is later archived (for example, the customer removed it in the
  portal), or whose provider is disabled, is never charged. The contract form shows a
  warning that its payment method can no longer be used.

## D. Automatic charging: the charge flow (`contract_payment_token`)

- **R23.** A **charge attempt** records:
  - contract, invoice, company;
  - attempt number (1 for the first try at an invoice, then 2, 3…);
  - origin: scheduled invoicing, retry, manual request, resumed after hold, or new
    payment method;
  - the time it was queued and the time the request was sent;
  - the transaction;
  - an outcome: queued, paid, pending, declined, not attempted, unknown or cancelled;
  - a reason text, the next retry time, and whether it is the last automatic attempt.
- **R24.** **Queueing.** Each invoice that OCA `contract`'s scheduled invoicing creates
  for a contract with Charge automatically on gets one attempt queued, with origin
  "scheduled invoicing". The invoicing job itself sends nothing to a provider. Invoices
  made with the contract's manual "create invoices" button are not queued (R31 covers
  them).
- **R25.** **The charge job** is a scheduled action. It runs every hour, and the
  contract invoicing job triggers it when it finishes. It handles queued attempts,
  oldest invoice date first, then by id. For each attempt:
  1. Invoice cancelled or deleted → the attempt is **cancelled**, reason "invoice
     cancelled".
  2. Invoice in draft → the job posts it. If posting fails (for example, an e-CF check
     of `l10n_do_ecf`), the attempt is **not attempted**, with the posting error as its
     reason. An activity goes to the contract's responsible user. No retry is scheduled.
     Once someone posts the invoice, R31 can charge it.
  3. Amount due (`amount_residual`) is 0 → **cancelled**, reason "nothing to charge".
  4. The invoice already has a transaction in draft, pending, authorized or done →
     **cancelled**, reason "a payment is already in progress".
  5. Contract on hold → **not attempted**, reason "automatic charges on hold".
  6. No usable token (R20) → **not attempted**, reason "no usable payment method". R34
     applies.
  7. The provider does not accept the invoice's currency (its `available_currency_ids`
     is not empty and does not include it) or has no payment journal → **not
     attempted**, with the reason. An activity goes to the responsible user. No email is
     sent and no retry is scheduled.
  8. Otherwise the job creates a Community transaction: operation `offline`, the token
     and its provider, amount = the invoice's amount due, the invoice's currency, the
     invoice in `invoice_ids`, partner = the token's partner. It sends the request with
     `_charge_with_token()` and records the outcome (R28).
- **R26.** **Isolation.** Before the provider request of an attempt is sent, every
  database change that comes before it is committed: the invoice posting and the
  transaction record. The outcome is committed before the next attempt starts. No
  provider request is sent from inside a database transaction that the module might roll
  back later. An error while handling one attempt never undoes what was recorded for
  another. In tests, where commits are disabled, each attempt runs in its own savepoint.
  (Our design: a charge must never be taken without a record of it.)
- **R27.** An invoice never has two open transactions from this module. Step 4 of R25
  guarantees it, and also covers payments the customer started online.
- **R28.** **Outcomes.** The transaction's state after the request decides the outcome:

  | Transaction state after the request                                                                                          | Outcome      | What follows                                                                                                                                                                                                                                                                                                                                                                                                                                              |
  | ---------------------------------------------------------------------------------------------------------------------------- | ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `done`                                                                                                                       | **paid**     | The job runs Community's post-processing of the transaction at once. That creates and posts the payment and reconciles it with the invoice, so the amount due becomes 0. A message goes on the contract. If R18's email setting is on, the invoice goes to the customer through Community's standard invoice sending (the same process as the invoice's Send action with its default options, so localisation attachments such as the e-CF are included). |
  | `pending` (or `authorized`)                                                                                                  | **pending**  | Nothing more for now: no retry and no email. The outcome follows the transaction. When the provider later reports `done` and the transaction is post-processed, the attempt becomes paid, as above. When it reports `error` or `cancel`, the attempt becomes declined (R29), counted from the time of that report.                                                                                                                                        |
  | `error` or `cancel`                                                                                                          | **declined** | R29. The provider's message (`state_message`) becomes the reason.                                                                                                                                                                                                                                                                                                                                                                                         |
  | Still `draft`, or the request raised an exception other than the provider's refusal (`ValidationError` handled by Community) | **unknown**  | R32 puts the contract on hold. An activity goes to the responsible user, asking them to check at the provider whether money was taken. No retry and no email. The attempt's transaction stays in `draft` until R32's resume cancels it (our design, issue #191).                                                                                                                                                                                          |

- **R29.** **Declined.** If the invoice's declined attempts so far number no more than
  R18's retries, the next retry time is the declined attempt's time plus R18's days. The
  invoicing contact gets the "charge declined, will retry" email (R38). Otherwise this
  attempt is the last automatic one:
  - no further automatic attempt is made for the invoice;
  - the invoicing contact gets the "charge declined, please pay" email;
  - an activity goes to the responsible user;
  - the contract becomes **charge failing**.

  A contract stops being charge failing when none of its invoices whose last automatic
  attempt was declined still has an amount due (for example, after the customer pays
  online or a user registers a payment).

- **R30.** **Retries.** At the first run of the charge job at or after a retry time, the
  job queues the next attempt for the invoice (number + 1, origin "retry") and handles
  it as in R25. Paid or cancelled invoices are skipped by steps 1, 3 and 4.
- **R31.** **Manual charge.** On a posted customer invoice whose lines come from a
  contract with a usable token, that still has an amount due, and that has no open
  transaction, billing users see a **Charge saved payment method** button. It queues an
  attempt (origin "manual request") and triggers the charge job. The invoice shows that
  a charge is queued. Manual attempts follow R25–R30, retries included. The button works
  whether or not Charge automatically is on, but not while the contract is on hold.
- **R32.** **On hold.** A contract goes on hold when an attempt's outcome is unknown
  (R28), or when a billing user clicks **Put automatic charges on hold** and gives a
  reason. While a contract is on hold:
  - its scheduled invoicing goes on as usual;
  - queued attempts still post their invoice but end as not attempted (R25 step 5);
  - no retries run;
  - the manual button is hidden.

  A billing user releases the hold with **Resume automatic charges**. First a
  confirmation says that by confirming they state they checked at the provider the
  charges whose outcome is unknown, and that for any charge where money was taken they
  must register the payment on the invoice first. On confirmation, the hold clears. The
  transactions of the contract's unknown attempts that are still in `draft` are
  cancelled, so that the invoices they were for no longer count as having a payment in
  progress (R25 step 4) and can be charged again: by the attempts queued below, by later
  runs of R25, and by the manual button (R31). The attempts themselves stay unknown.
  (Our design, issue #191.) Then one attempt (origin "resumed after hold") is queued for
  each posted invoice of the contract that still has an amount due and no open
  transaction, oldest invoice first, and the charge job is triggered. An invoice that
  was paid, for example by the payment the user registered, is skipped as before.
  Holding and resuming each post a message on the contract, with the user and the
  reason.

- **R33.** An attempt still pending 5 days after its request creates one activity for
  the responsible user, asking them to check with the provider. The attempt does not
  change.
- **R34.** **No usable payment method.** When an attempt ends "no usable payment
  method", the invoicing contact gets the "add a payment method" email (R38), at most
  once per invoice, and no retry is scheduled. When a usable token is later set on the
  contract, from the back end or from the portal (R37), the next charge job run queues
  attempts (origin "new payment method"). It does so for each posted invoice of the
  contract that still has an amount due, no open transaction, and whose latest attempt
  ended "no usable payment method".
- **R35.** **Stopping unpaid contracts.** When R18's stop setting is N > 0, a daily
  scheduled action terminates each contract that is charge failing (R29), not yet
  terminated, and whose last automatic attempt on a still-unpaid invoice was declined on
  a date N or more days before the run date. It uses `contract_termination`:
  - reason: the module's data record "Automatic payment failed" (comment not required);
  - termination date: the run date;
  - lines stopped at the later of the termination date and their last invoiced date, so
    the invoiced period is kept;
  - it runs as the superuser, so the termination group is not needed.

  A message on the contract names the unpaid invoices. The customer gets no email from
  this step (our design: the business decides how to tell them).

- **R36.** Each attempt's outcome posts a short message on the contract: invoice,
  amount, outcome and reason. The invoice gets Community's own transaction messages.

## E. Portal and emails (`contract_payment_token`)

- **R37.** On the contract's portal page (`/my/contracts/<id>`, from OCA `contract`),
  contracts with Charge automatically on show a **Payment method** section:
  - the current token's display name, or "No payment method";
  - in customer wording, whether charges are on hold or failing, and the open amount;
  - a choice among the customer's usable tokens for this contract (R20), and a Save
    button;
  - a link to Community's `/my/payment_method` page to add a new card.

  Saving checks R20 on the server, so a token id of another customer, or an unusable
  one, is refused with an error and nothing changes. A message on the contract says that
  the customer changed the payment method. Saving then triggers R34. Only a user allowed
  to see the contract under OCA's portal rule can save.

- **R38.** Three email templates, written in our own words, in English and Spanish
  (`es`):

  | Template                    | Sent when             | Must contain                                                                                                                                                                |
  | --------------------------- | --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | Charge declined, will retry | R29, not the last try | contract name, invoice number, amount and currency, the payment method's display name, the next retry date in the customer's language, a link to the contract's portal page |
  | Charge declined, please pay | R29, the last try     | contract name, invoice number, amount due, the invoice's portal link (where Community lets the customer pay online), a link to the contract's portal page                   |
  | Add a payment method        | R34                   | contract name, invoice number, amount due, a link to the contract's portal page                                                                                             |

  They go to the contract's invoicing contact (`invoice_partner_id`), are logged on the
  contract, and are editable in Settings ▸ Technical ▸ Email templates.

## F. Buying contracts in the shop (`website_sale_contract`)

- **R39.** The product page of a published contract product shows, below the price, in
  the visitor's language:

  | Product settings                                                          | Line shown (English wording)                                                                                                                                                            |
  | ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | Invoicing rule and interval (`recurring_rule_type`, `recurring_interval`) | "per day / week / month / quarter / semester / year" when the interval is 1; "every N days / weeks / months / quarters / semesters / years" otherwise ("month last day" reads as month) |
  | Auto-renew on                                                             | "Renews automatically every N <unit>" from `auto_renew_interval` / `auto_renew_rule_type`                                                                                               |
  | Auto-renew off                                                            | "Runs for N <unit>" from `recurrence_number` / `recurrence_interval`                                                                                                                    |
  | Its contract template has Charge automatically on                         | "Later invoices are charged to the payment method you save at checkout."                                                                                                                |

  The same recurrence text appears under the product name in the cart and on the
  checkout summary.

- **R40.** **Cart rules.** A contract product cannot be added to the cart, and the shop
  shows a message saying why, when:
  - its invoicing type is post-paid; or
  - its start-date method is not "manual" (the contract would not start on the purchase
    day); or
  - the website's customer-account setting (`account_on_checkout`) is "disabled".

  (Our design, Q9.) Other contract products can be mixed in one cart with ordinary
  products and with each other.

- **R41.** **Sign-in.** A visitor who is not signed in and whose cart holds a contract
  product is sent to Community's sign-in page when they go to checkout, whatever the
  website's account setting. After sign-in or sign-up they return to checkout. (Our
  design, Q8: the customer needs an account to see the contract and manage its payment
  method.)
- **R42.** **Saving the payment method.** When the cart holds a contract product whose
  template has Charge automatically on, the module makes `_is_tokenization_required`
  return true for that order. So:
  - only providers that allow tokenization are offered;
  - providers that capture manually are not offered either;
  - the "save my payment details" choice is not shown, because saving is implied;
  - the checkout states that the payment method will be saved and used for the
    contract's later invoices;
  - paying with one of the customer's usable saved tokens (R20) is allowed;
  - express checkout buttons are not offered for this cart.

  If no provider qualifies, Community's "no payment method available" state shows.

- **R43.** **Contract creation.** When a website order is confirmed by its payment
  transaction (Community `_check_amount_and_confirm_order`), the steps run in this
  order:
  1. Each contract-product line gets the confirmation date as its start date. Its end
     date is recomputed from the product's term (start + term − 1 day, as
     `product_contract` does). The cart may be days older than the payment.
  2. The contracts are created as `product_contract` does, **even if** the company
     option `create_contract_at_sale_order_confirmation` is off. A website order has
     been paid for its first period. Orders confirmed in the back end keep following
     that option.
- **R44.** **Token on the contract.** For each contract created in R43 whose template
  has Charge automatically on, the confirming transaction's token becomes the contract's
  payment method. This applies when the token is usable (R20). Otherwise the contract
  keeps no token, and a message on it says why.
- **R45.** **First invoice.** Right after R43, for each contract created, the module
  creates the contract's first invoice with the contract's own invoicing, for the first
  period, dated the confirmation date. It then posts that invoice and adds it to the
  confirming transaction's invoices. When the transaction is or becomes `done`,
  Community's post-processing reconciles the payment with it. The contract's lines are
  then invoiced through the end of the first period (OCA's last invoiced date), so the
  contract's own invoicing next bills the second period. For auto-renew lines whose
  first term is one period, that needs `contract_line_successor`'s daily renewal job to
  have extended the line first (OCA behaviour, unchanged). If creating or posting the
  first invoice fails, the order is still confirmed and the contract kept. A message on
  the order and an activity for the salesperson name the error. The payment then stays
  unreconciled until someone invoices the contract.
- **R46.** **No double billing.** A website order's own invoice never includes
  contract-product lines. This also holds when Community's automatic-invoice setting
  forces lines to be invoiced (§0.2 point 4). The order's automatic invoice holds only
  the other lines, or no invoice is made if there are none. The transaction's invoices
  are then the order invoice, if any, plus the contracts' first invoices (R45).
- **R47.** If the confirming transaction's amount differs from the total of the invoices
  linked to it, Community's reconciliation leaves the difference as customer credit or
  an amount due. The module posts a message on the order with the difference (our
  design).
- **R48.** The order confirmation page and the order's portal page list the contracts
  created from the order, with links to their portal pages.

## G. Access and companies

- **R49.** Access:
  - Revenue rows and the summary: billing users (`account.group_account_invoice`) can
    read them. Account managers (`account.group_account_manager`) can also recompute and
    set the freeze date.
  - Charge attempts: billing users can read them. No user can create, edit or delete
    them. Only the module's own logic writes them.
  - Hold and resume, the manual charge button, and choosing a contract's payment method:
    billing users.
  - Company settings: account managers.
  - Portal users act only through R37, on contracts that OCA's portal rule lets them
    see.
- **R50.** Every new record carries a company. Users see only rows and attempts of their
  allowed companies (record rules). Scheduled jobs process each company separately, in
  that company's context.

## Data

All new; technical model names are suggestions (our design).

- **Revenue row** (`contract.revenue.month`), per company, contract and month:
  - month: the first day of the month;
  - whether the month was in progress at computation;
  - contract, plus stored copies of its commercial partner, the partner's country, the
    responsible user and the contract template;
  - company and contract currency;
  - opening, closing and movement in contract currency;
  - opening, closing, movement and currency effect in company currency;
  - movement kind (new, expansion, reactivation, contraction, churn, unchanged);
  - computed-at time.

  The unique key is (contract, month).

- **Month summary** (`contract.revenue.summary`): a read-only database view of revenue
  rows, grouped by company and month, with the figures of R9.
- **Company** (`res.company`):
  - revenue freeze date and last computation time (report module);
  - the four settings of R18 (charge module).
- **Contract template and contract** (`contract.template`, extended by
  `contract.contract`): Charge automatically (boolean).
- **Contract** (`contract.contract`):
  - payment method (many-to-one to `payment.token`);
  - on hold, hold reason and hold date;
  - charge failing (stored, computed from attempts and amounts due);
  - number of attempts (for a smart button).
- **Charge attempt** (`contract.charge.attempt`): the fields of R23, a link to
  `payment.transaction`, and indexes on (contract, invoice) and on outcome plus next
  retry time.
- **Termination reason** data record "Automatic payment failed"
  (`contract.terminate.reason`, comment not required).
- **Email templates** (R38), on model `account.move`.
- **Scheduled actions**:
  - revenue computation, daily;
  - charge job, hourly (R25);
  - pending check and unpaid-contract stop (R33, R35), daily.
- **Shop**: no new stored fields. It uses `product_contract`'s product fields and R19's
  option on the template.

---

# Acceptance tests

## Shared data

Company **Nube Caribe SRL**, RNC `199000013`, country Dominican Republic, currency DOP,
sales tax "ITBIS 18%" (18 %, price excluded), a sales journal, and the bank journal
"Banco Demo".

| Customer            | Tax ID               | Email              |
| ------------------- | -------------------- | ------------------ |
| Ferretería Alfa SRL | RNC `199000021`      | compras@alfa.test  |
| Clínica Beta SRL    | RNC `199000031`      | pagos@beta.test    |
| Colmado Gamma SRL   | RNC `199000048`      | gamma@gamma.test   |
| Delta Logística SRL | RNC `199000056`      | cuentas@delta.test |
| Hotel Épsilon SRL   | RNC `199000064`      | admin@epsilon.test |
| Ana Pérez           | cédula `00100000009` | ana@cliente.test   |

Service products, all with ITBIS 18 %:

| Product            | Sales price |
| ------------------ | ----------- |
| Plan Básico        | 1,500.00    |
| Plan Pro anual     | 36,000.00   |
| Soporte trimestral | 4,500.00    |
| Respaldo semanal   | 700.00      |

All contracts are customer contracts with line-level recurrence, pre-paid, unless a test
says otherwise. "Run the computation as of D" means R10 with as-of date D.

## A. Revenue figures

1. **(R2)** Lines on one contract of Ferretería Alfa, start 2026-01-01:

   | Line                                             | Line MRR in the report |
   | ------------------------------------------------ | ---------------------- |
   | Plan Básico × 2, monthly                         | 3,000.00               |
   | Plan Pro anual × 1, yearly                       | 3,000.00               |
   | Soporte trimestral × 1, quarterly                | 1,500.00               |
   | Respaldo semanal × 1, weekly                     | 3,000.00               |
   | Plan Básico × 1, monthly, interval 2             | 750.00                 |
   | Soporte trimestral × 1, quarterly, discount 20 % | 1,200.00               |
   | Plan Básico × 1, month last day                  | 1,500.00               |

   After a computation as of 2026-01-31, the contract's January row has closing MRR
   13,950.00 (the sum) and kind "new".

2. **(R1, R3, R4, R5, R6, R7, R9, R10)** The main scenario. Contracts, all in DOP:

   | Contract | Customer            | Lines                                                                                                                                      |
   | -------- | ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
   | C1       | Ferretería Alfa SRL | Plan Básico × 2, monthly, 2026-01-10 → (no end)                                                                                            |
   | C2       | Clínica Beta SRL    | Plan Pro anual × 1 at 36,000.00, yearly, 2026-01-01 → 2026-02-28; successor Plan Pro anual × 1 at 48,000.00, yearly, 2026-03-01 → (no end) |
   | C3       | Colmado Gamma SRL   | Plan Básico × 1, monthly, 2026-02-05 → 2026-03-31                                                                                          |
   | C4       | Delta Logística SRL | Soporte trimestral × 1, quarterly, 2026-01-20 → 2026-02-14; successor same line with discount 20 %, 2026-02-15 → (no end)                  |
   | C5       | Ana Pérez           | Plan Básico × 1, monthly, 2026-01-05 → 2026-01-31; second line Plan Básico × 1, monthly, 2026-03-10 → (no end)                             |
   | C6       | Hotel Épsilon SRL   | Plan Básico × 1, monthly, 2026-02-03 → 2026-02-20                                                                                          |
   | C7       | Ferretería Alfa SRL | Plan Pro anual × 1, yearly, 2026-01-01 → (no end), **cancelled**                                                                           |
   | C8       | Delta Logística SRL | **Purchase** contract, product Plan Básico at 10,000.00, monthly, 2026-01-01 → (no end)                                                    |
   | C9       | Colmado Gamma SRL   | A section line "Servicios" and Plan Básico × 1, monthly, 2026-01-01 → (no end); then the contract is **archived**                          |

   Run the computation as of 2026-04-15, first without C9, which has its own test (6).
   Expected rows (contract currency = company currency, currency effect 0 everywhere):

   | Month   | Contract | Opening  | Closing  | Kind         | Movement  |
   | ------- | -------- | -------- | -------- | ------------ | --------- |
   | 2026-01 | C1       | 0.00     | 3,000.00 | new          | 3,000.00  |
   | 2026-01 | C2       | 0.00     | 3,000.00 | new          | 3,000.00  |
   | 2026-01 | C4       | 0.00     | 1,500.00 | new          | 1,500.00  |
   | 2026-01 | C5       | 0.00     | 1,500.00 | new          | 1,500.00  |
   | 2026-02 | C1       | 3,000.00 | 3,000.00 | unchanged    | 0.00      |
   | 2026-02 | C2       | 3,000.00 | 3,000.00 | unchanged    | 0.00      |
   | 2026-02 | C3       | 0.00     | 1,500.00 | new          | 1,500.00  |
   | 2026-02 | C4       | 1,500.00 | 1,200.00 | contraction  | −300.00   |
   | 2026-02 | C5       | 1,500.00 | 0.00     | churn        | −1,500.00 |
   | 2026-03 | C1       | 3,000.00 | 3,000.00 | unchanged    | 0.00      |
   | 2026-03 | C2       | 3,000.00 | 4,000.00 | expansion    | 1,000.00  |
   | 2026-03 | C3       | 1,500.00 | 1,500.00 | unchanged    | 0.00      |
   | 2026-03 | C4       | 1,200.00 | 1,200.00 | unchanged    | 0.00      |
   | 2026-03 | C5       | 0.00     | 1,500.00 | reactivation | 1,500.00  |
   | 2026-04 | C1       | 3,000.00 | 3,000.00 | unchanged    | 0.00      |
   | 2026-04 | C2       | 4,000.00 | 4,000.00 | unchanged    | 0.00      |
   | 2026-04 | C3       | 1,500.00 | 0.00     | churn        | −1,500.00 |
   | 2026-04 | C4       | 1,200.00 | 1,200.00 | unchanged    | 0.00      |
   | 2026-04 | C5       | 1,500.00 | 1,500.00 | unchanged    | 0.00      |

   That is exactly 19 rows. C6, C7 and C8 have none. The April rows are marked in
   progress. Month summary:

   | Month   | Opening   | New      | Expansion | Reactivation | Contraction | Churn     | Currency effect | Closing   | ARR        | Active at opening | New # | Reactivated # | Churned # | Active at close | Gross MRR churn % | Contract churn % | Net revenue retention % |
   | ------- | --------- | -------- | --------- | ------------ | ----------- | --------- | --------------- | --------- | ---------- | ----------------- | ----- | ------------- | --------- | --------------- | ----------------- | ---------------- | ----------------------- |
   | 2026-01 | 0.00      | 9,000.00 | 0.00      | 0.00         | 0.00        | 0.00      | 0.00            | 9,000.00  | 108,000.00 | 0                 | 4     | 0             | 0         | 4               | (empty)           | (empty)          | (empty)                 |
   | 2026-02 | 9,000.00  | 1,500.00 | 0.00      | 0.00         | −300.00     | −1,500.00 | 0.00            | 8,700.00  | 104,400.00 | 4                 | 1     | 0             | 1         | 4               | 20.00             | 25.00            | 80.00                   |
   | 2026-03 | 8,700.00  | 0.00     | 1,000.00  | 1,500.00     | 0.00        | 0.00      | 0.00            | 11,200.00 | 134,400.00 | 4                 | 0     | 1             | 0         | 5               | 0.00              | 0.00             | 111.49                  |
   | 2026-04 | 11,200.00 | 0.00     | 0.00      | 0.00         | 0.00        | −1,500.00 | 0.00            | 9,700.00  | 116,400.00 | 5                 | 0     | 0             | 1         | 4               | 13.39             | 20.00            | 86.61                   |

   Running the computation again as of 2026-04-15 leaves the same 19 rows with the same
   values.

3. **(R8)** A company in DOP, and contract C10 for Hotel Épsilon SRL in **USD**. Plan
   Básico at 100.00 USD, monthly, 2026-01-01 → 2026-02-28; successor at 150.00 USD,
   2026-03-01 → (no end). USD rates (DOP per USD): 60.00 from 2026-01-01, 62.00 from
   2026-02-15, 61.00 from 2026-03-20. Computation as of 2026-03-31:

   | Month   | Opening (USD) | Closing (USD) | Movement (USD) | Kind      | Opening (DOP) | Closing (DOP) | Movement (DOP) | Currency effect (DOP) |
   | ------- | ------------- | ------------- | -------------- | --------- | ------------- | ------------- | -------------- | --------------------- |
   | 2026-01 | 0.00          | 100.00        | 100.00         | new       | 0.00          | 6,000.00      | 6,000.00       | 0.00                  |
   | 2026-02 | 100.00        | 100.00        | 0.00           | unchanged | 6,000.00      | 6,200.00      | 0.00           | 200.00                |
   | 2026-03 | 100.00        | 150.00        | 50.00          | expansion | 6,200.00      | 9,150.00      | 3,050.00       | −100.00               |

4. **(R12, R6)** Data of test 2, computed as of 2026-04-15. A manager sets the freeze
   date to 2026-02-28. C1's line price is then edited in place from 1,500.00 to 1,800.00
   (so its MRR becomes 3,600.00), and the computation runs again as of 2026-04-15. C1's
   January and February rows are unchanged (closing 3,000.00). Its March row has opening
   3,000.00, closing 3,600.00, kind expansion and movement 600.00. Its April row is
   unchanged at 3,600.00. March summary: expansion 1,600.00, closing 11,800.00. April
   summary: closing 10,300.00. Setting the freeze date to 2026-02-27 is refused with a
   message that it must be a month end.
5. **(R12, R10)** Same edit as test 4, but with no freeze date. After the computation,
   C1's January row is new 3,600.00, and its February to April rows are unchanged at
   3,600.00. The January summary's new MRR is 9,600.00.
6. **(R1)** C9 of test 2 (archived, with a section line), computed as of 2026-01-31,
   alone in its company: one row, new, closing 1,500.00. The section line adds nothing.
7. **(R11, R13)** After the computation of test 2, editing C1 creates no row and changes
   none until the next computation. A billing user cannot write or delete a row (access
   error).
8. **(R49, R50)** A billing user of Nube Caribe can open both report menus but does not
   see the Recompute button. A call to the recompute method as that user raises an
   access error. An account manager can run it. A second company, "Otra Empresa SRL"
   (RNC `199000072`), with contract C11 (Plan Básico, 2026-01-01): a user allowed only
   in Nube Caribe does not see C11's rows or Otra Empresa's summary lines.
9. **(R14, R15, R16, R17)** C2's Revenue history smart button opens 4 rows (January to
   April). With the data of test 2, as an account manager:
   - Invoicing ▸ Reporting ▸ Recurring revenue lists April first, marked in progress,
     and shows the Recompute button.
   - Recurring revenue by contract opens the pivot with months in rows, the kinds in
     columns and movement as the measure. Its March row reads expansion 1,000.00 and
     reactivation 1,500.00.
   - Grouping by customer country gives one group, Dominican Republic.
   - Neither the pivot's nor the graph's measures include any rate.

## B. Automatic charging

Shared set-up for tests 10–21:

- Provider "Demo" (`payment_demo`) is in test mode, allows tokenization, does not
  capture manually, uses journal "Banco Demo", and has no currency restriction.
- Token **T-ok** belongs to Ferretería Alfa SRL: payment details `4242`, simulated state
  `done`.
- Company settings: 2 retries, 3 days between retries, stop setting 0, email paid
  invoice on.
- Contract template "Mensual con cargo automático" has Charge automatically on.
- Contract **CA** for Ferretería Alfa SRL comes from that template: Plan Básico × 2,
  monthly, pre-paid, start 2026-05-01, payment method T-ok, responsible user "Laura
  Cobros". Its invoice for a period is 3,000.00 + 540.00 ITBIS = **3,540.00 DOP**.

Times are in the company's time zone.

10. **(R19, R23, R24, R25, R28, R36)** CA, created by choosing the template, has Charge
    automatically on without anyone setting it. On 2026-05-01, run the contract
    invoicing job. CA has one draft invoice of 3,540.00 dated 2026-05-01 and one
    attempt: queued, number 1, origin "scheduled invoicing". No `payment.transaction`
    exists yet. Run the charge job at 2026-05-01 08:00. Then:
    - the invoice is posted;
    - one transaction exists: operation `offline`, amount 3,540.00, currency DOP, token
      T-ok, state `done`, the invoice in its invoices;
    - a posted payment of 3,540.00 is reconciled with the invoice, whose amount due is
      0.00;
    - the attempt is paid;
    - CA has a message naming the invoice and 3,540.00;
    - an outgoing email to compras@alfa.test carries the invoice PDF.

    A second run of the charge job does nothing.

11. **(R29, R30, R38)** As test 10, but T-ok's simulated state is `error`.
    - Charge job at 2026-05-01 08:00: attempt 1 declined, next retry 2026-05-04 08:00.
      Email "will retry" to compras@alfa.test names the invoice, 3,540.00 DOP, `4242`
      and 4 May 2026.
    - Charge job at 2026-05-03 23:00: nothing happens.
    - Charge job at 2026-05-04 09:00: attempt 2 declined, next retry 2026-05-07 09:00,
      second "will retry" email.
    - Charge job at 2026-05-07 10:00: attempt 3 declined and marked last; no retry time;
      "please pay" email with the invoice's portal link; activity for Laura Cobros; CA
      is charge failing.
    - Charge job at 2026-05-10: nothing happens.
    - On 2026-05-08 the customer pays the invoice online (any provider) and its amount
      due becomes 0.00. CA is no longer charge failing, and no further attempt is made.
12. **(R35)** As test 11 without the online payment, and the stop setting is 14. The
    stop job on 2026-05-20 does nothing. The stop job on 2026-05-21 terminates CA:
    - reason "Automatic payment failed";
    - termination date 2026-05-21;
    - CA's line ends 2026-05-31, its last invoiced date, since that is later than
      2026-05-21;
    - a message on CA names the unpaid invoice;
    - no email goes to the customer.

    It works when the job's user is not in the termination group.

13. **(R28 pending)** T-ok's simulated state is `pending`. After the charge job, the
    attempt is pending and no email is sent. On 2026-05-03 the test calls
    `action_demo_set_done()` on the transaction and runs Community's post-processing.
    The attempt is paid and the invoice's amount due is 0.00. A second run with
    `pending`, then `action_demo_set_error()` on 2026-05-03 10:00: the attempt is
    declined, with next retry 2026-05-06 10:00.
14. **(R28 unknown, R32)** Patch the demo provider's `_send_payment_request` to raise
    `ConnectionError`.
    - Charge job on 2026-05-01: attempt outcome unknown; CA on hold with reason "unknown
      outcome of a charge request"; activity for Laura Cobros; no email; no retry.
    - Remove the patch. On 2026-06-01, the invoicing job creates the June invoice and
      the charge job runs: the June invoice is posted, its attempt is not attempted
      ("automatic charges on hold"), and no transaction exists for it.
    - On 2026-06-02 a billing user registers a manual payment of 3,540.00 on the May
      invoice, then clicks Resume automatic charges and confirms. Exactly one attempt is
      queued (June invoice, origin "resumed after hold"). The triggered charge job makes
      it paid. CA is no longer on hold. Hold and resume are both in CA's messages.

    **Test 14b (R28 unknown, R32; our design, issue #191).** As the first step of test
    14: the May invoice (I1) has an unknown attempt whose transaction is in `draft`, and
    CA is on hold.
    - On 2026-05-02 09:00 a billing user clicks Resume automatic charges. The
      confirmation says they checked at the provider and must register the payment on
      the invoice for any charge where money was taken. They confirm. CA is no longer on
      hold, I1's draft transaction is cancelled, the unknown attempt stays unknown, and
      one attempt is queued for I1 (number 2, origin "resumed after hold").
    - The charge job at 09:05 makes it paid: I1 has exactly one `done` transaction, of
      the Demo provider with T-ok, for 3,540.00, and its amount due is 0.00. A second
      run charges nothing more.
    - Second case: on 2026-05-02 08:00, before resuming, the user registers a payment of
      3,540.00 on I1. On resuming, I1's draft transaction is still cancelled, but no
      attempt is queued for I1, and the charge job creates no transaction for it.

15. **(R22, R34, R37)**
    - On 2026-05-20 Ferretería Alfa's portal user deletes T-ok at `/my/payment_method`.
      Community's dialog listed CA as using it (R21). CA's form shows the payment method
      warning.
    - On 2026-06-01 the June attempt ends "no usable payment method", with no retry.
      Email "add a payment method" goes to compras@alfa.test with the link
      `/my/contracts/<CA id>`.
    - The portal user saves a new demo token T-new (`4444`, simulated `done`) at
      `/my/payment_method` and chooses it on CA's portal page.
    - CA's payment method is T-new, and a message says the customer changed it. The next
      charge job queues one attempt (origin "new payment method") and pays the June
      invoice.
16. **(R20)** Setting each of these as CA's payment method is refused, with the
    condition named:
    - a token of Clínica Beta SRL;
    - an archived token of Ferretería Alfa;
    - a token of a second demo provider with `capture_manually` on;
    - a token of a provider of Otra Empresa SRL.

    A token of Ferretería Alfa's contact person "Pedro Alfa" (child of the company) is
    accepted.

17. **(R25 step 7)** Contract CE for Hotel Épsilon SRL in USD, Plan Básico at 100.00
    USD, with its own Épsilon demo token. The Demo provider's currencies are limited to
    DOP. After invoicing and the charge job, the attempt is not attempted, with a reason
    naming USD. An activity is created, no email is sent, and no transaction exists.
18. **(R24, R31)** On CA (charging on), the user clicks the contract's manual "create
    invoices" button for the June period. A draft invoice appears and no attempt is
    queued. The user posts it, and the invoice shows **Charge saved payment method**.
    Clicking it queues attempt 1 (origin "manual request"). After the charge job it is
    paid, and the button is no longer shown. While CA is on hold, the button is not
    shown.
19. **(R26)** Two contracts, CA and CB (Clínica Beta SRL, its own demo token, simulated
    `done`), each have one queued attempt. Patch so that handling CB's attempt raises an
    error after its provider request. After one charge job run:
    - CA's attempt is paid, with its transaction and payment present;
    - CB's attempt is unknown and CB is on hold;
    - CA's records are not rolled back.

    In test mode this is checked through savepoints (R26).

20. **(R25 step 2)** Patch `account.move.action_post` to raise
    `UserError("Prueba de contabilización")` for CA's May invoice. After the charge job:
    - the invoice is still draft;
    - the attempt is not attempted, with reason "Prueba de contabilización";
    - Laura Cobros has an activity;
    - no transaction exists;
    - no retry time is set.
21. **(R33)** With simulated state `pending`, a run of the pending check on 2026-05-05
    creates no activity. A run on 2026-05-06 08:00 creates one, and a second run that
    day does not create another.
22. **(R18)** In the settings, saving 11 retries, 0 days between retries or a stop
    setting of 400 is refused with a message. Saving 0 retries is accepted: with T-ok at
    `error`, the first declined attempt is then the last one, and the "please pay" email
    is sent at once.
23. **(R27)** Before the charge job runs on 2026-05-01, the customer starts paying the
    May invoice online by wire transfer (`payment_custom`). This leaves a pending
    transaction linked to the invoice. The charge job then cancels the queued attempt
    with reason "a payment is already in progress", and creates no new transaction.

## C. Shop

Shared set-up for tests 30–37:

- A website with the shop, its pricelist in DOP. The Demo provider is published.
- Contract template "Planes en línea" has Charge automatically on.
- Product **Plan Básico mensual**: contract product, template "Planes en línea", price
  1,500.00, ITBIS 18 %, published. Invoicing monthly every 1, pre-paid; term 1 month;
  auto-renew every 1 month; start-date method manual.
- Product **Router WiFi**: goods, 2,000.00, ITBIS 18 %, published.
- Portal user `alfa.portal` for Ferretería Alfa SRL.
- Sales setting "automatic invoice" on.

30. **(R39)** The page of Plan Básico mensual (English) shows "per month", "Renews
    automatically every 1 month" and "Later invoices are charged to the payment method
    you save at checkout." In Spanish, the same lines show translated. The Router WiFi
    page shows none of them.
31. **(R41, R42, R43, R44, R45, R48, tour)** Browser tour:
    - On 2026-05-08 a public visitor adds Plan Básico mensual × 1 to the cart and clicks
      checkout. They land on `/web/login` with a redirect back to checkout, and sign in
      as `alfa.portal`.
    - On the payment step, Demo is offered and no "save" checkbox is shown. The sentence
      about saving the payment method is shown, and no express checkout button.
    - On 2026-05-10 they pay with demo card number `4242`, simulated `done`.

    Then:
    - The order is confirmed.
    - One contract exists for Ferretería Alfa SRL:
      - line Plan Básico mensual × 1 at 1,500.00, start 2026-05-10, end 2026-06-09,
        auto-renew on, last invoiced date 2026-06-09;
      - Charge automatically on;
      - payment method = the new token `4242`.
    - The contract's first invoice:
      - dated 2026-05-10, total 1,770.00, posted;
      - in the transaction's invoices;
      - amount due 0.00.
    - The order has no other invoice.
    - The confirmation page links to the contract's portal page.

    Continued without the browser:
    - On 2026-05-11, `contract_line_successor`'s renewal job runs, and the line ends
      2026-07-09.
    - On 2026-06-10, the contract invoicing job creates a second invoice dated
      2026-06-10 for 1,770.00.
    - The charge job then pays it with token `4242`.

32. **(R46, R45)** Without a browser: an order from the website for `alfa.portal` with
    Plan Básico mensual × 1 and Router WiFi × 1, total 4,130.00. Paid by a demo
    transaction in state done, then post-processed.
    - The order's own invoice is 2,360.00 and has **only** the Router WiFi line.
    - The contract's first invoice is 1,770.00.
    - The payment of 4,130.00 is reconciled with both, and both have amount due 0.00.
    - No invoice line for Plan Básico mensual exists other than the contract's.
33. **(R45, R46)** As test 32 with automatic invoice **off**. The contract's first
    invoice (1,770.00) is posted and reconciled, with amount due 0.00. The order makes
    no invoice of its own (Community behaviour). The payment's remaining 2,360.00 is
    left as Ferretería Alfa's outstanding credit. R47's message on the order states
    2,360.00.
34. **(R40)** Each of these cannot be added to the cart, and the shop shows a message:
    - a copy of Plan Básico mensual set to post-paid;
    - a copy with start-date method "start of next period";
    - Plan Básico mensual itself while the website's account setting is "disabled".
35. **(R42, R44)** Only provider Wire Transfer (`payment_custom`, no tokenization) is
    published.
    - A cart with Plan Básico mensual offers no payment method (Community's message).
    - A product "Plan Flexible" behaves the same as Plan Básico mensual, but its
      template "Planes sin cargo" has Charge automatically off. A cart with it offers
      Wire Transfer.
    - After the transfer is confirmed (the transaction is set to done in the test), the
      contract exists with Charge automatically off and no payment method, and its first
      invoice is reconciled.
36. **(R43)** Company option `create_contract_at_sale_order_confirmation` off. A website
    order for Plan Básico mensual, paid, still creates its contract and first invoice. A
    back-end quotation for the same product confirmed by a salesperson creates no
    contract.
37. **(R43 step 1)** In the tour of test 31, the contract line's start date is
    2026-05-10 (the payment day), not 2026-05-08 (when the cart was made).

## D. Portal

40. **(R37)** CA's portal page, for `alfa.portal`, shows "Payment method: `4242`".
    - The choice lists T-ok and Pedro Alfa's token, and does not list Clínica Beta's
      token.
    - Saving Pedro Alfa's token changes CA's payment method and posts a message.
    - A crafted request that posts Clínica Beta's token id returns an error page, and CA
      does not change.
    - Clínica Beta's portal user cannot open CA's page (OCA's rule).
41. **(R21)** At `/my/payment_method`, the delete dialog for T-ok lists "CA" with a link
    to its page.

---

# Integrations

- **Payment providers.** Community's provider framework: tokens, the `offline`
  operation, `_charge_with_token`, post-processing, and `_is_tokenization_required`.
  Charging works with any Community provider that supports tokenization. In Community
  19.0 these are Adyen, Authorize.Net, Flutterwave, Mercado Pago, Razorpay, Stripe,
  Worldline and Xendit (by `support_tokenization` in their code), plus the demo
  provider. None of them is a Dominican card acquirer. Stripe does not onboard DO
  companies, and only Razorpay's code lists DOP (`specs/website_storefront.md` A.1).
  Real use in the DR therefore needs a provider module for a local acquirer (Azul,
  CardNET), which is `website_storefront` Q1 / P2.1 (Q10 here).
- **Dominican e-CF.** Posting a contract invoice runs `l10n_do_ecf`'s posting checks
  (its R21). The e-CF type comes from `l10n_do_ecf` R7 (from the customer's fiscal
  category). A posting failure is handled by R25 step 2 here.
- **OCA contract family** (§0.1). Hooks used: the invoicing job and
  `_recurring_create_invoice`, `contract.template` fields copied by the template
  onchange, `contract_termination`'s terminate method, `product_contract`'s contract
  creation at confirmation, and the contract portal page.

# Out of scope

- Customers closing or pausing their contract from the portal, and upgrades or
  downgrades bought in the shop. Contracts are changed in the back end, as OCA allows
  today.
- Free trials, prorated first periods, and starting on a fixed day of the month.
- Post-paid contract products, and start-date methods other than "manual", in the shop
  (R40, Q9).
- Revenue by product over time. Today's MRR by product is already in OCA's contract-line
  pivot. Forecasts of future MRR (OCA `contract_forecast` exists for 18.0 only).
- Chargebacks and refunds of automatic charges (handled at the provider and in
  accounting). Refund of unused periods on stop (OCA `contract_refund_on_stop`).
- Dunning beyond R29–R35 (OCA follow-up modules can be used on the unpaid invoices).
- `subscription_oca` (excluded by the survey's Q2).
- Spreadsheet dashboards.

# Open questions

Each has a default that the spec already follows.

- **Q1. Three modules instead of the survey's two.** Charging is split from the shop so
  that contracts sold by salespeople can be charged too. _Default: three modules as in
  §0.5._
- **Q2. Port OCA `contract_payment_auto` instead?** The 16.0 module (AGPL-3) could be
  ported to 19.0 and extended upstream. Its design differs: no hold for unknown
  outcomes, retries in hours, and it switches auto-pay off and clears the token after
  failures. _Default: our own AGPL-3 module (it depends on AGPL-3 `contract`), and offer
  it to OCA later._
- **Q3. Post, then charge.** R25 posts the invoice before charging (see §0.3). The
  alternative keeps invoices in draft until paid, which uses no e-NCF on failed charges,
  but can take money for an invoice that then fails `l10n_do_ecf`'s posting checks.
  _Default: post, then charge._
- **Q4. Churn per contract or per customer?** A customer with two contracts who cancels
  one is counted as contract churn, not as customer contraction. _Default: per contract;
  a per-customer view can be added later from the same rows._
- **Q5. Which month gets the churn of a contract that ends on the last day of a month?**
  R5 puts it in the next month (revenue counts through the last day of service).
  _Default: as R5._
- **Q6. Retry defaults.** 3 retries, 3 days apart (R18). Card schemes limit how often a
  declined card may be retried, so the defaults are kept low. _Default: as R18._
- **Q7. Stopping unpaid contracts.** Off by default (R18 = 0). _Default: off._
- **Q8. Sign-in for contract purchases** (R41). _Default: required._
- **Q9. Post-paid or delayed-start contract products online** (R40). _Default: refused._
- **Q10. Dominican acquirer.** Automatic charging needs a tokenizing provider that takes
  DOP. The suite has none yet (`website_storefront` Q1: Azul first). _Default: ship
  provider-agnostic; tests use `payment_demo`._
- **Q11. e-CF type on contract invoices from the shop.** `website_storefront`'s checkout
  choice (tax-credit 31 or consumer 32 e-CF) is stored on the order. This spec does not
  carry it to the contract's invoices, which take `l10n_do_ecf` R7's default from the
  customer. _Default: a small glue module later (new issue)._
- **Q12. Module-name register.** `standards/naming.md` rule 5 asks for rows in
  `docs/module-names.md`. A spec session writes only spec files. _Default: the first
  implementation PR adds `contract_revenue_report`, `contract_payment_token` and
  `website_sale_contract`._
- **Q13. Report access for sales managers.** _Default: billing users and account
  managers only (R49)._
- **Q14. Archived contracts in the report.** _Default: counted (R1)._
