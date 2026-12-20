---
module: sale_commission_oca_target
status: ready
spec_session: b4c62b33-7c1e-46d6-b8e0-d7369db97b69
date: 2026-11-30
---

# Target-based commission plans on OCA commissions (sale_commission_oca_target)

## Purpose

A sales manager wants to pay salespeople, external agents or a whole sales team for how
close they come to a goal set in advance ("invoice DOP 1,000,000 this quarter"), not
only a fixed percentage of each sale. OCA's commission modules for 19.0
(`commission_oca`, `account_commission_oca`, `sale_commission_oca`) pay a percentage, or
a percentage by amount bracket, of each invoice line and settle it per agent; they have
no goals at all. This module adds **target plans** on top of them: a plan fixes a target
for each month, quarter or year, measures what each participant sold or invoiced in that
period, turns the share of the target reached into a payout through a payout curve, and
hands the result to OCA's existing settlement and vendor-bill flow.

Users:

- **Commission manager** (OCA group "Commissions / Manager"): creates plans, sets
  targets, confirms plans, updates results, settles them.
- **Commission user** (OCA group "Commissions / User"): reads plans and results.
- **Accountant**: turns settlements into vendor bills with `account_commission_oca`'s
  existing wizard (nothing new here).

This is backlog item P13 of `specs/oca-replacements.md` §6 (gap S3).

### Terms used in this spec

- **Plan**: a target plan, as defined by this module.
- **Plan period**: one calendar month, quarter or year inside a plan's dates, with its
  own target.
- **Participant**: a commission agent (a `res.partner` with OCA's agent flag) or a sales
  team (`crm.team`) that the plan measures.
- **Payee**: the agent who is paid a participant's payout. For an agent participant it
  is that agent; for a team participant it is an agent named on the participant line.
- **Measure**: one rule for counting achievement (for example "untaxed amount invoiced
  on products in category Hardware").
- **Achieved value**: the sum, over the plan's measures, of each measure's value times
  its factor, for one participant and one plan period.
- **Completion**: achieved value ÷ target × 100, in per cent.
- **Payout curve**: a list of points (completion %, payout %), where payout % is a share
  of the full payout.
- **Full payout**: the amount paid at exactly the completion whose curve point gives 100
  % (with the default curve, at 100 % completion).
- **Result**: the stored figures (achieved value, completion, payout) of one participant
  for one plan period.
- "(our design)" marks a rule no allowed source prescribes.

## 0. Survey and decision (measured on 2026-11-30)

### 0.1 What OCA offers on 19.0

OCA/commission `19.0` at `6b493c9754720631f51e6f95f0ef5dc2b94764cd` (sources §2):

| Module                   | Version    | Licence | What it does                                                                                                                                                                                                                                |
| ------------------------ | ---------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `commission_oca`         | 19.0.2.1.1 | AGPL-3  | Commission types (fixed % or % by amount bracket, on amount or margin); agents (the `agent` flag on `res.partner`); per-agent settlement frequency; settlements and settlement lines; the "settle commissions" wizard; Manager/User groups. |
| `account_commission_oca` | 19.0.1.0.2 | AGPL-3  | Agents per invoice line, commission per line; settlement type "sales invoices"; settlements turned into vendor bills for external agents; invoice- or payment-based settling.                                                               |
| `sale_commission_oca`    | 19.0.1.0.1 | AGPL-3  | Agents per sale order line, copied to invoice lines.                                                                                                                                                                                        |
| `hr_commission_oca`      | 19.0.1.0.0 | AGPL-3  | An "employee" agent type, whose settlements are marked as paid instead of billed.                                                                                                                                                           |
| `commission_formula_oca` | PR #679    | AGPL-3  | A Python formula per commission type, still per line.                                                                                                                                                                                       |

None has targets, goals or periods with a quota. No branch from 16.0 to 20.0 has one,
and none of OCA/commission's pull requests adds a file named after targets, quotas or
goals (sources §2.2). On OCA's sale-workflow, `sales_team_invoiced_target_domain` (17.0
only) only filters the Community team dashboard's monthly invoicing figure; it pays
nothing.

Community 19.0 itself has one target: `crm.team.invoiced_target` in `sale`, a single
monthly invoicing figure per team shown on the Sales dashboard, with no periods and no
payout (sources §3).

### 0.2 Decision

Build one new module, `sale_commission_oca_target`, that depends on
`sale_commission_oca` (which brings `account_commission_oca`, `commission_oca` and
`sale`). It reuses OCA's agents, settlements and vendor-bill wizard, and adds plans,
targets, measures, a payout curve and results. Settling a result creates an ordinary OCA
settlement of a new type, so everything downstream (settlement report, vendor bill,
`hr_commission_oca`'s "mark as paid") works unchanged.

Licence: **AGPL-3**, because `sale_commission_oca` is AGPL-3 (`standards/licences.md`).
The implementer records the module in `docs/module-names.md`.

Name: `sale_commission_oca_target` follows OCA's naming of extensions of
`sale_commission_oca` (18.0 has `sale_commission_oca_product_criteria`). It is not on
PyPI, not in OCA/commission on any branch, and differs from the technical name that
Community's Sales settings offer as an upgrade for commissions (`sale_commission`,
sources §3).

### 0.3 What the public description of the feature says (sources §1)

Odoo's public 19.0 documentation describes target-based commission plans, and this spec
takes these ideas of behaviour from it (in our own words and with our own design):

- a plan is either per salesperson or per sales team;
- a plan has a validity date range and a frequency (monthly, quarterly, yearly), and a
  target per resulting period;
- a plan pays a fixed amount for reaching 100 % of the target;
- optional levels give a different payout at other completion levels, from 0 % upward,
  including above 100 %; without a level above 100 %, nobody earns more than the stated
  amount; the documentation's chart joins the levels with straight lines and stays flat
  after the last one;
- what is measured: amount sold, amount invoiced, quantity sold, quantity invoiced,
  margin (and recurring revenue from subscriptions), optionally limited to products or
  product categories;
- a plan goes from draft to approved and then done; an approved plan cannot be edited
  until put back to draft.

Everything else in this spec is our design.

## 1. Module facts

| Item               | Value                                                                 |
| ------------------ | --------------------------------------------------------------------- |
| Technical name     | `sale_commission_oca_target`                                          |
| Version            | `19.0.1.0.0`                                                          |
| Licence            | `AGPL-3`                                                              |
| Depends            | `sale_commission_oca`                                                 |
| Development status | Beta                                                                  |
| Menus              | Under OCA's top menu "Commissions" (`commission_oca.menu_commission`) |
| External libraries | none (`python-dateutil` is already an Odoo requirement)               |

## Behaviour

### A. Plans

- **R1.** A plan has: a name; a company (default: the current company); a participant
  kind, **agent** or **team**; for agent plans, a credit rule (R14), **agent lines** or
  **salesperson**; a start date and an end date; a frequency, **monthly**, **quarterly**
  or **yearly**; a full payout amount in the company's currency; a settlement label
  (R31); and a state, **draft**, **confirmed**, **closed** or **cancelled**. New plans
  are draft.
- **R2.** The start date MUST be the first day of a calendar period of the plan's
  frequency (any 1st of a month for monthly; 1 January, 1 April, 1 July or 1 October for
  quarterly; 1 January for yearly), and the end date MUST be the last day of such a
  period and on or after the start date. Saving a plan that breaks this fails with a
  validation error naming the rule. Periods are calendar periods (our design; Q2).
- **R3.** A plan's periods are generated from its dates and frequency: one period per
  calendar month, quarter or year from the start date to the end date, each with a start
  date, end date, a label (for example `2027-03`, `2027 Q1`, `2027`, our design) and a
  target (default 0). When the dates or frequency of a draft plan change, the periods
  are regenerated; a regenerated period whose start and end dates equal those of an old
  period keeps that old period's target, and the others start at 0 (our design).
- **R4.** A plan has one or more measures (section B), participants (section C) and a
  payout curve (section D).
- **R5.** A new plan's payout curve is filled with two points: (0 %, 0 %) and (100 %,
  100 %) (our design).
- **R6.** **Confirm** moves a draft plan to confirmed. It fails, with a message listing
  every problem found, unless all of these hold: at least one measure; at least one
  curve point; at least one participant; every period's target is greater than 0; the
  full payout (and every participant override, R18) is greater than 0; for team plans,
  every participant has a payee; for agent plans with the salesperson credit rule, every
  participant's partner is the partner of at least one internal user.
- **R7.** Confirming creates one result per participant and period for which the
  participant is active (R19), in the state described in R27, and computes the results
  whose period has started (R24).
- **R8.** While a plan is confirmed or closed, its configuration (company, kind, credit
  rule, dates, frequency, full payout, settlement label, periods and targets, measures,
  curve, participants) cannot be changed: a write to any of them fails with a validation
  error. Its name and chatter stay editable (our design).
- **R9.** **Back to draft** moves a confirmed plan to draft and deletes its results. It
  fails if any of its results is settled (R28): settled results cannot be rewritten (our
  design). To change a plan that has settled results, close it and create a new plan
  (duplicate, R12).
- **R10.** **Close** moves a confirmed plan to closed. It is allowed only when the
  plan's end date is before today and no result is in state "to settle". Closed plans
  are no longer updated by R25 (our design).
- **R11.** **Cancel** moves a draft or confirmed plan to cancelled and deletes its
  results. It fails if any result is settled. A cancelled plan can be set back to draft
  (our design).
- **R12.** Duplicating a plan copies its configuration, periods with their targets,
  measures, curve points and participants into a new draft plan named "<name> (copy)";
  results are not copied (our design).
- **R13.** Plans keep a chatter; state changes are tracked in it.

### B. Measures and credit

- **R14.** Which documents count for a participant (the credit rule):
  - agent plan, **agent lines**: invoice lines on which the participant appears among
    the line's commission agents (`account.invoice.line.agent`), and sale order lines on
    which the participant appears among the line's commission agents
    (`sale.order.line.agent`). Each agent on a line is credited with the whole line (our
    design);
  - agent plan, **salesperson**: invoices whose salesperson (`invoice_user_id`) and sale
    orders whose salesperson (`user_id`) is a user whose partner is the participant;
  - team plan: invoices (`account.move.team_id`) and sale orders (`team_id`) of the
    participant team.
- **R15.** A measure has a kind, a factor (default 1.0), and optional filters: a set of
  products and a set of product categories. A line passes the filters if no filter is
  set, or if its product is in the product set, or if its product's category is one of
  the categories or a descendant of one (our design). Kinds:

  | Kind              | Documents counted                                                                                                                              | Value of one line                                                                                                                                                                      |
  | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `invoiced_amount` | Product lines (`display_type` = `product`) of posted customer invoices and credit notes of the plan's company, with invoice date in the period | Untaxed amount in company currency: −`balance` (so credit notes are negative)                                                                                                          |
  | `invoiced_qty`    | Same lines                                                                                                                                     | Quantity converted to the product's unit of measure; negative on credit notes                                                                                                          |
  | `invoiced_margin` | Same lines                                                                                                                                     | Untaxed amount in company currency minus the product's cost (`standard_price` at computation time) × quantity in product unit; negative on credit notes; not floored at 0 (our design) |
  | `ordered_amount`  | Non-section, non-note lines of sale orders of the plan's company in state `sale`, with order date in the period (R16)                          | `price_subtotal` converted to company currency with the order's `currency_rate`                                                                                                        |
  | `ordered_qty`     | Same lines                                                                                                                                     | `product_uom_qty` converted to the product's unit of measure                                                                                                                           |

  Lines without a product do not count. Draft, cancelled, vendor and entry moves do not
  count. Sale orders in draft, sent or cancelled state do not count.

- **R16.** A sale order's date for R15 is its `date_order` converted to a date in the
  time zone of the plan company's partner (`res.company.partner_id.tz`), or UTC when
  that is empty (our design).
- **R17.** A participant's achieved value for a period is the sum, over all measures, of
  factor × (sum of the values of that measure's counted lines). One line may count in
  several measures. The achieved value is rounded to 2 decimals.

### C. Participants

- **R18.** A participant line has: for agent plans, an agent (a partner with the agent
  flag); for team plans, a sales team and a payee agent, defaulting to the partner of
  the team leader when that partner is an agent (our design); an optional full-payout
  override (our design); an optional start date and end date. The same agent or team
  cannot be on the same plan twice.
- **R19.** A participant is **active** in a period when the period overlaps the
  participant's dates (an empty start or end date is open-ended). Only documents dated
  within both the period and the participant's dates count for that participant. The
  target is the same whatever the overlap; it is not prorated (our design; Q3).

### D. Payout curve

- **R20.** A curve point has a completion % (≥ 0) and a payout % (≥ 0). Two points of
  the same plan cannot have the same completion %. Saving a negative value fails.
- **R21.** Payout % for a completion c, with the points sorted by completion (c₁ < c₂ <
  … < cₙ, payouts p₁ … pₙ):
  - c < c₁: 0;
  - c ≥ cₙ: pₙ (flat after the last point);
  - cᵢ ≤ c < cᵢ₊₁: pᵢ + (c − cᵢ) × (pᵢ₊₁ − pᵢ) ÷ (cᵢ₊₁ − cᵢ) (straight line between
    points). Completion below 0 (more credit notes than invoices) gives 0.
- **R22.** Payout amount = full payout (the participant's override if set, else the
  plan's) × payout % ÷ 100, computed from the unrounded completion and rounded once, to
  the company currency.
- **R23.** Completion is stored rounded to 2 decimals for display; R21 and R22 use the
  unrounded value.

### E. Results

- **R24.** A result holds: plan, participant, payee, period (dates and label), target,
  achieved value, completion %, payout %, payout amount, company, currency (the plan
  company's), the settlement line that paid it, and a state (R27). Computing a result
  sets target, achieved value, completion, payout % and payout amount from R14–R23.
- **R25.** Results are computed (a) on confirmation (R7), (b) by an **Update results**
  button on the plan, and (c) by a daily scheduled action over all confirmed plans. Each
  run computes only results that are not settled and whose period has started on or
  before today. Results of periods that have not started show 0 achieved and 0 payout.
- **R26.** A settled result is never recomputed: later changes to documents of its
  period (a back-dated credit note, a cancelled invoice) do not change it (our design;
  Q4).
- **R27.** Result states, derived when the result is computed or settled:
  - **in progress**: the period's end date is today or later;
  - **to settle**: the period has ended and the payout amount is not 0, and it is not
    settled;
  - **nothing due**: the period has ended and the payout amount is 0;
  - **settled**: it is linked to a settlement line whose settlement is not cancelled.
- **R28.** A result is settled exactly while it is linked to a settlement line of a
  settlement that is not cancelled. Cancelling that settlement with OCA's existing
  cancel action makes the result "to settle" (or "nothing due") again, and it is
  recomputed on the next run.
- **R29.** From a result, **Show documents** opens the list of invoice lines and the
  list of sale order lines that counted toward its achieved value (one action per model,
  or one action for invoice lines with a second button for order lines; our design).
- **R30.** Results have list, pivot and graph views, filterable by plan, participant,
  payee, period label and state, reachable from a menu under Commissions and from a
  smart button on the plan.

### F. Settlement

- **R31.** The settlement label of a plan is an OCA commission type (`commission`) used
  only to fill the required commission of settlement lines; its percentage is not used.
  The module ships one commission type, "Target plan payout" (fixed, 0 %), as every new
  plan's default (our design).
- **R32.** OCA's settlement type selection on settlements and on the "settle
  commissions" wizard gains a value **`target`**, shown as "Target plans". Settlements
  of this type cannot be edited by hand (like `account_commission_oca`'s invoice
  settlements).
- **R33.** Running the wizard with type `target` and an "up to" date D settles, for each
  selected agent (all agents if none selected), every result in state "to settle" of a
  confirmed or closed plan whose payee is that agent and whose period ended before D.
  The agent's own settlement frequency is ignored: the period of the plan sets it.
- **R34.** Results are grouped into settlements by payee, company, currency, period
  start and period end. An existing settlement in state settled with the same agent,
  company, currency, dates and type `target` is reused (OCA's existing rule); otherwise
  one is created with those dates. Each result becomes one settlement line with: date =
  period end; commission = the plan's settlement label; settled amount = the payout
  amount; a link to the result.
- **R35.** A plan has a **Settle** button, available to managers when the plan has
  results "to settle", which settles that plan's results "to settle" for all its payees
  by R33–R34, with D = today, and opens the settlements created or reused.
- **R36.** Target settlements are billed with `account_commission_oca`'s existing "make
  invoice" wizard (external agents) or marked as paid with `hr_commission_oca` (employee
  agents) when it is installed. This module adds nothing to that step; a test proves the
  bill is created (acceptance test 15).

### G. Access and companies

- **R37.** Commission managers have full access to plans, their sub-records and results.
  Commission users have read access to plans, sub-records and results. Other internal
  users have no access (our design; Q5).
- **R38.** Plans and results carry a company and follow multi-company record rules: a
  user sees only those of their allowed companies. Only documents of the plan's company
  count (R15).

### H. Views

- **R39.** Plan form: header with the state buttons (Confirm, Update results, Settle,
  Back to draft, Close, Cancel) visible per state; main fields; tabs for periods and
  targets, measures, payout curve, participants; a smart button with the number of
  results; the chatter. Plan list and search view with filters by state and kind.
- **R40.** Menus: Commissions › Target plans › Plans, and Commissions › Target plans ›
  Results (our wording).

## Data

All new models are in this module; names are proposals the implementer may refine if OCA
review asks (our design).

| Model                                | Purpose and main fields                                                                                                                                                                                                                                                                                                                                                                                               |
| ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `commission.target.plan`             | The plan (R1). `name`, `company_id`, `currency_id` (related to company), `participant_kind` (`agent`/`team`), `credit_rule` (`agent_line`/`salesperson`), `date_start`, `date_end`, `frequency` (`monthly`/`quarterly`/`yearly`), `full_payout` (Monetary), `settlement_commission_id` (→ `commission`), `state` (`draft`/`confirmed`/`closed`/`cancelled`), one2manys below, `result_count`. Inherits `mail.thread`. |
| `commission.target.plan.period`      | `plan_id`, `date_start`, `date_end`, `name` (label), `target` (Float, ≥ 0).                                                                                                                                                                                                                                                                                                                                           |
| `commission.target.plan.measure`     | `plan_id`, `kind` (R15), `factor` (Float, default 1.0), `product_ids` (→ `product.product`), `categ_ids` (→ `product.category`).                                                                                                                                                                                                                                                                                      |
| `commission.target.plan.level`       | Curve point: `plan_id`, `completion` (Float, %), `payout_rate` (Float, %). Unique (`plan_id`, `completion`).                                                                                                                                                                                                                                                                                                          |
| `commission.target.plan.participant` | `plan_id`, `agent_id` (→ `res.partner`, agent flag, agent plans), `team_id` (→ `crm.team`, team plans), `payee_id` (→ `res.partner`, agent flag; equals `agent_id` on agent plans), `full_payout` (optional override), `date_start`, `date_end`. Unique per plan and agent, and per plan and team.                                                                                                                    |
| `commission.target.result`           | R24. `plan_id`, `participant_id`, `payee_id`, `period_id`, `date_start`, `date_end`, `period_name`, `target`, `achieved`, `completion`, `payout_rate`, `payout_amount` (Monetary), `currency_id`, `company_id`, `settlement_line_ids` (one2many from the settlement line), `settled` (stored compute), `state` (`in_progress`/`to_settle`/`nothing_due`/`settled`). Unique (`participant_id`, `period_id`).           |

Extended OCA models:

| Model                        | Change                                                                                                                              |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| `commission.settlement`      | `settlement_type` gains `target` (R32); not hand-editable for that type.                                                            |
| `commission.settlement.line` | `target_result_id` (→ `commission.target.result`, `ondelete` restrict); date, commission and settled amount computed from it (R34). |
| `commission.make.settle`     | `settlement_type` gains `target`; agent lines for that type are the results of R33.                                                 |

Data records: the commission type "Target plan payout" (R31, `noupdate`); the daily
scheduled action (R25); access rights and multi-company record rules (R37, R38).

No change to Community models.

## Acceptance tests

Tests cite R-numbers in their docstrings (`standards/testing.md`). Model tests are
`TransactionCase` with frozen time (`odoo.tests.freeze_time`). All amounts are DOP
unless marked. ITBIS-like taxes on lines never change achieved values (only untaxed
amounts count).

### Fixture F (shared, fictional data)

- Company **Distribuidora Ejemplo SRL**, currency DOP, partner `tz`
  `America/Santo_Domingo` (UTC−4, no daylight saving). A sales tax of 18 % on sales. A
  second company **Otra Empresa SA** (DOP).
- USD active, with a rate such that 1 USD = 60.00 DOP on 2027-01-01.
- Users of Distribuidora Ejemplo: **Ana Pérez** and **Luis Gómez** (salespeople),
  **Marta Díaz** (team leader; commission manager). Their partners are agents (agent
  flag on, type external agent, commission "Target plan payout"). External agent
  **Agencia Norte** (partner, agent flag on, commission "Target plan payout").
- Sales team **Ventas Norte**: no company set (usable by both companies), leader Marta,
  members Ana and Luis.
- Product categories **Hardware**, child **Hardware / Accessories**, and **Services**.
- Products: **Widget A** (Hardware, unit Units, price 1,000.00, cost 600.00), **Cable
  C** (Hardware / Accessories, Units, price 100.00, cost 40.00), **Setup B** (Services,
  service, price 2,000.00, cost 0). Unit **Dozens** in the same category as Units
  (factor 12).
- Customer **Cliente Uno SRL**.
- Plan **PQ** (agent, salesperson credit, quarterly, 2027-01-01 to 2027-12-31, full
  payout 30,000.00): targets Q1 1,000,000; Q2 1,000,000; Q3 1,200,000; Q4 1,500,000. One
  measure `invoiced_amount`, factor 1, no filter. Curve: (0, 0), (50, 25), (100, 100),
  (150, 150). Participants: Ana; Luis.
- Unless a test says otherwise, invoices are customer invoices for Cliente Uno in DOP,
  posted, with salesperson as stated and no team.

### Tests

1. (R2) Creating a quarterly plan from 2027-02-01 to 2027-12-31 fails with a validation
   error; from 2027-01-01 to 2027-11-30 fails; from 2027-01-01 to 2027-12-31 saves. A
   monthly plan from 2027-02-01 to 2027-02-28 saves.
2. (R3) A draft quarterly plan 2027-01-01..2027-12-31 has 4 periods labelled
   `2027 Q1`..`2027 Q4` with ends 03-31, 06-30, 09-30, 12-31. Set Q1 target 500,000,
   then change the frequency to monthly: 12 periods, all targets 0. Change the end date
   to 2027-06-30 and frequency back to quarterly, set Q1 = 700,000, then change the end
   date to 2027-09-30: 3 periods, Q1 keeps 700,000, Q2 is 0, Q3 is 0.
3. (R5, R6) A new plan has curve points (0, 0) and (100, 100). Confirming a plan with no
   measure, a Q3 target of 0 and no participant fails, and the message names all three
   problems. A team plan whose participant has no payee cannot be confirmed. A
   salesperson-credit plan whose participant is Agencia Norte (no user) cannot be
   confirmed.
4. (R1, R7, R8, R9, R13) Freeze time at 2027-02-15. PQ is draft. Confirm PQ: it has 8
   results (2 participants × 4 quarters), all "in progress", and the chatter shows a
   tracked state change from draft to confirmed. Writing a Q2 target of 900,000 fails.
   Renaming the plan succeeds. Back to draft: 0 results; the Q2 target can be changed.
5. (R14, R15, R17, R21, R22, R23, R24) Freeze time at 2027-04-05. Invoices for Ana: INV1
   dated 2027-02-10, one line Widget A × 900 at 1,000 (untaxed 900,000, tax 162,000);
   credit note RINV1 dated 2027-03-05, Widget A × 100 (untaxed 100,000); INV2 dated
   2027-04-02, untaxed 300,000; a draft invoice dated 2027-03-20 of 500,000; a cancelled
   invoice dated 2027-03-21 of 400,000. Confirm PQ. Ana's Q1 result: achieved
   800,000.00, target 1,000,000, completion 80.00, payout % 70.00, payout 21,000.00,
   state "to settle". Ana's Q2: achieved 300,000.00 (in progress), payout % 15.00,
   payout 4,500.00. Luis's Q1: achieved 0, payout 0, state "nothing due".
6. (R21, R22) Curve check on PQ, with Ana's Q1 achieved set by invoices to: 400,000 →
   payout % 20.00, payout 6,000.00; 500,000 → 25.00, 7,500.00; 1,250,000 → 125.00,
   37,500.00; 2,000,000 → 150.00, 45,000.00 (flat after the last point); a credit note
   only, −50,000 → completion −5.00, payout 0.
7. (R21, R23) A plan whose curve is (20, 10), (100, 100) only: achieved 150,000 of
   1,000,000 (15 %) → payout 0. Achieved 333,333.33 of 1,000,000 → completion stored
   33.33, payout % 25.0000 (from the unrounded 33.333333: 10 + 13.333333 × 90 ÷ 80 =
   25.00), payout on 30,000 = 7,500.00.
8. (R15) Foreign currency: an invoice for Ana in USD dated 2027-02-01, Widget A × 10 at
   USD 1,000 (untaxed USD 10,000). Ana's Q1 achieved is 600,000.00.
9. (R15, `invoiced_qty`, `invoiced_margin`, filters) Plan with three measures:
   `invoiced_qty` filtered on category Hardware (factor 1); `invoiced_margin` with no
   filter (factor 1); `invoiced_amount` filtered on product Setup B (factor 0.5). Ana's
   invoice in Q1: Widget A × 2 Dozens at 12,000 per dozen (24 units, untaxed 24,000);
   Cable C × 10 at 100 (untaxed 1,000); Setup B × 1 at 2,000. Values: qty = 24 + 10 = 34
   (Cable C counts through its parent category); margin = (24,000 − 600 × 24) + (1,000 −
   40 × 10) + (2,000 − 0) = 9,600 + 600 + 2,000 = 12,200; amount on Setup B × 0.5 =
   1,000. Achieved = 34 + 12,200 + 1,000 = 13,234.00.
10. (R14 agent lines) Agent plan with agent-line credit, participant Agencia Norte,
    measure `invoiced_amount`. A Q1 invoice for Cliente Uno has two lines: line 1 Widget
    A × 10 (10,000) with agents Agencia Norte and Ana; line 2 Setup B × 1 (2,000) with
    Ana only. Agencia Norte's achieved = 10,000.00. In a second plan with agent-line
    credit and participants Ana and Agencia Norte, Ana's achieved = 12,000.00 and
    Agencia Norte's = 10,000.00 (both credited in full for line 1).
11. (R14 team, R18) Team plan, quarterly 2027, participant Ventas Norte (payee defaults
    to Marta's partner), measure `invoiced_amount`, full payout 50,000. Q1 invoices: one
    with team Ventas Norte (100,000), one with no team (80,000), and one of Otra Empresa
    SA with team Ventas Norte (70,000). Achieved = 100,000.00.
12. (R15, R16 orders) Plan with measures `ordered_amount` and `ordered_qty` (salesperson
    credit, Ana). Sale orders for Ana: SO1 confirmed, `date_order` 2027-04-01 03:30 UTC
    (2027-03-31 23:30 in Santo Domingo), Widget A × 5 (5,000); SO2 confirmed in USD,
    dated 2027-02-02, Cable C × 1 Dozen at USD 120 (rate 60 → 7,200 DOP, 12 units); SO3
    a quotation (not confirmed) 2027-02-03 of 9,000; SO4 confirmed then cancelled. Q1
    achieved = (5,000 + 7,200) + (5 + 12) = 12,217.00.
13. (R19) Luis's participant line starts 2027-02-15. Luis's invoices: 2027-02-01
    (200,000) and 2027-03-01 (300,000). Luis's Q1 achieved = 300,000.00, target
    1,000,000 (not prorated). With an end date of 2027-03-31, Luis has results only for
    Q1.
14. (R26, R27, R28, R32, R33, R34) Continue from test 5, time 2027-04-05. Run the settle
    wizard, type "Target plans", up to 2027-04-05, no agent selected. Exactly one
    settlement is created: agent Ana's partner, 2027-01-01 to 2027-03-31, type `target`,
    total 21,000.00, one line with date 2027-03-31, commission "Target plan payout",
    amount 21,000.00, linked to Ana's Q1 result, which is now "settled". Luis's Q1
    ("nothing due") and Q2 results ("in progress") are not settled. Running the wizard
    again creates nothing. Post a credit note for Ana dated 2027-03-30 of 200,000 and
    update results: Ana's Q1 is unchanged (800,000 / 21,000). Back to draft on PQ fails.
    Cancel the settlement: Ana's Q1 is "to settle" again; update results: achieved
    600,000.00, completion 60.00, payout % 40.00, payout 12,000.00.
15. (R36) Settle Ana's Q1 (test 14 before the credit note), then run
    `account_commission_oca`'s make-invoice wizard on that settlement with a purchase
    journal and a service product: a draft vendor bill for Ana's partner of 21,000.00 is
    created and the settlement's state is "invoiced".
16. (R35) Freeze time 2027-07-02. Ana has invoices of 800,000 dated 2027-02-10 and
    600,000 dated 2027-05-10, so her Q1 (21,000.00) and Q2 (12,000.00) results are "to
    settle". The plan's Settle button creates two settlements for Ana's partner,
    2027-01-01..2027-03-31 (21,000.00) and 2027-04-01..2027-06-30 (12,000.00).
17. (R10, R11) Freeze 2027-12-15: Close PQ fails (end date not past). Freeze 2028-01-05
    with Ana's Q4 result "to settle" and every other result settled or "nothing due":
    Close fails; after settling, Close succeeds, and the scheduled action no longer
    updates PQ's results. Cancel on a plan with a settled result fails; on a draft plan
    it succeeds and Back to draft works from cancelled.
18. (R12) Duplicate PQ: a draft plan "PQ (copy)" with the same 4 targets, 1 measure, 4
    curve points, 2 participants and no results.
19. (R20) Saving two curve points at 100 % on one plan fails; saving a point at −10 %
    fails.
20. (R25) Freeze 2027-02-15: confirm PQ; add a Q1 invoice for Ana of 100,000; run the
    scheduled action's method: Ana's Q1 achieved 100,000.00. Results of Q2–Q4 keep 0.
21. (R29) For Ana's Q1 result in test 5, Show documents lists exactly INV1's and RINV1's
    product lines.
22. (R37, R38) A commission user cannot write a plan (AccessError) but reads results. An
    internal user with no commission group cannot read results. A commission manager of
    Distribuidora Ejemplo only, reading with the company Otra Empresa SA unselected,
    does not see Otra's plans.
23. (R39, R40; `HttpCase` tour) As Marta: open Commissions › Target plans › Plans,
    create a plan "Tour plan" (agent, salesperson credit, quarterly, 2027-01-01 to
    2027-12-31, full payout 10,000), set all four targets to 100,000, add an
    `invoiced_amount` measure and participant Ana, confirm; the state shows confirmed
    and the results smart button shows 4. (R30) Clicking it opens a list of 4 results
    for Ana; switching to the pivot view shows them by period.

## Integrations

None. The module works only with Community and OCA models in the same database.

## Out of scope

- Achievement-only plans (a percentage of each sale): already covered by
  `commission_oca`'s fixed and bracket commission types.
- Recurring-revenue measures (needs a subscription module; see P7).
- Margin on sale orders (would add a dependency on Community `sale_margin`).
- Payment-based counting (only paid invoices, by payment date) (Q1).
- Different targets per participant on one plan (create one plan per group, or Q3).
- Adjustments ("true-up") of settled periods after later credit notes (Q4).
- A salesperson's own view of their results, dashboards and statements (Q5).
- Fiscal years that do not start on 1 January (Q2).
- Payroll integration.
- Porting `sale_commission_salesman` (18.0) to 19.0, which would add the salesperson as
  an agent on lines; separate issue if wanted.

## Open questions

- **Q1.** Should a plan be able to count only paid invoices, dated by payment, like
  `account_commission_oca`'s payment-based setting? This spec counts posted invoices by
  invoice date only.
- **Q2.** Should quarterly and yearly periods follow the company's fiscal year end
  (`fiscalyear_last_month`/`fiscalyear_last_day` from `account`) instead of the
  calendar? This spec uses calendar periods.
- **Q3.** Do we need per-participant targets on the same plan (a target table per
  participant and period), and prorated targets for participants who join mid-period?
  This spec has one target per period and no proration.
- **Q4.** When a document of a settled period changes, should the next settlement carry
  an adjustment line (positive or negative)? This spec freezes settled results.
- **Q5.** Should internal users without a commission group see their own results (a
  record rule on payee = own partner)? This spec gives them no access.
