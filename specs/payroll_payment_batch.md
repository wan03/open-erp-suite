---
module: payroll_payment_batch, l10n_do_payroll_payment, payroll_portal
status: ready
spec_session: aafb1fd5-730d-40ab-aec7-0149ef4ba83f
date: 2027-01-01
---

# Paying salaries from the bank, and employees' own payslips in the portal (survey H9, H11)

## Purpose

Once a pay run is confirmed, the company must get each employee's net pay to their bank
account, exactly once, and must be able to show later that it did. Today nothing in the
suite turns payslips into a bank payment: OCA's payment orders only see payables, and
`l10n_do_payroll` leaves net pay on a liability account (survey E9, §3.4). This spec
adds the path from a pay run to an OCA payment order and, for Dominican companies, to
Banesco's payroll (`PN`) file. It guards against paying a salary twice, shows the person
who approves the payment every salary account that changed, and lets someone handle the
bank side without seeing who earns what.

It also gives employees their own confirmed payslips in the portal, which
`l10n_do_payroll` does not (its R91, R94), and lets each business decide, with a
recorded choice, how long a former employee keeps that access.

Users: the **payroll officer** and **payroll manager** (prepare and correct payments),
the **approver** (releases a payroll payment after checking changed accounts), the
**payment handler** (the treasurer who deals with the bank and must not see salaries),
the **accountant**, and **employees**, current and former.

### Terms used in this spec

| Term                   | Meaning                                                                                                                                                                                                                            |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Payslip, pay run       | OCA `payroll`'s `hr.payslip` and `hr.payslip.run`. A payslip is **confirmed** in state `done`. A **refund** is a payslip with `credit_note` set, made by OCA's refund (`refund_sheet`), linked from the original by `refunded_id`. |
| Net-pay rule           | The salary rule whose result is what the employee receives (R5).                                                                                                                                                                   |
| Net-pay item           | The journal item (`account.move.line`) that `payroll_account` posts for a payslip's net-pay rule, linked to that payslip (R7).                                                                                                     |
| Payment order          | OCA `account_payment_batch_oca`'s `account.payment.order`, with its payment lines, lots and payments. States: draft, confirmed (`open`), file generated, file uploaded, cancelled.                                                 |
| Payroll order          | A payment order created to pay net-pay items (R10). Every other order is a **supplier order**.                                                                                                                                     |
| Live order             | A payroll order in state draft, confirmed or file generated.                                                                                                                                                                       |
| Available amount       | For a net-pay item: its residual, minus what live orders already include for it, minus what is held (R19, R24).                                                                                                                    |
| Salary account         | A bank account (`res.partner.bank`) in the employee's Community field `bank_account_ids`, which must belong to the employee's work contact.                                                                                        |
| Payroll user           | A user in OCA `payroll`'s Officer or Manager group. Officer: `payroll.group_payroll_user`; manager: `payroll.group_payroll_manager`.                                                                                               |
| Payment handler        | A user in OCA's "Payment and Debit Orders: Manage" group (`account_payment_batch_oca.group_account_payment`) who is not a payroll user.                                                                                            |
| Approver               | A user in this spec's group **Aprobar pagos de nómina** (R29).                                                                                                                                                                     |
| Accountant             | A user in any Community accounting group (`account.group_account_invoice`, `account.group_account_readonly`, `account.group_account_user`, `account.group_account_manager`) who is not a payroll user.                             |
| Former employee        | R69.                                                                                                                                                                                                                               |
| Decision               | A legal reading the business records, with who chose it and when, as `l10n_do_payroll` section C defines.                                                                                                                          |
| Marks                  | **[official]**: from an official source in `specs/_sources/payroll_payment_batch.md` (cited S1, S2…). **(our design)**: a choice no source prescribes. **[inferred]**: our conclusion from sources, with the reasoning.            |
| Fixture names, numbers | Every person, company, account number and identity number in this spec is fictional.                                                                                                                                               |

### What this rests on

| Piece                       | Where                                                   | What this spec uses                                                                                                                                                                                                         |
| --------------------------- | ------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `payroll`                   | OCA, LGPL-3, 19.0.1.0.2.8 [S4]                          | payslips, runs, states, refunds (`refund_sheet`, `refunded_id`, `credit_note`), the `paid` field ("Made Payment Order?"), the officer record rule, the payslip report `payroll.action_report_payslip`                       |
| `payroll_account`           | OCA, LGPL-3, 19.0.1.0.0.2 [S4]                          | one posted entry per payslip; a line's partner chosen by account type (employee for receivable and current liability, contribution-register partner for payable); no link from a journal item to its payslip line [checked] |
| `account_payment_batch_oca` | OCA bank-payment-alternative, AGPL-3, 19.0.2.2.0.3 [S3] | payment orders, lines, lots, payments; the "create lines from journal items" wizard, which proposes only payable and receivable items not in another draft, confirmed or generated order [checked]                          |
| Community `hr`              | 19.0 [S5]                                               | `bank_account_ids`, `salary_distribution` (per account: sequence, amount, percentage or fixed), `work_contact_id`, `user_id` (may be a portal user), `departure_date`, archiving                                            |
| Community `account`         | 19.0 [S6]                                               | trusted accounts (`allow_out_payment`, set only by `account.group_validate_bank_account`), number and partner locked while trusted, changes to bank accounts tracked in the partner's chatter                               |
| Community `portal`          | 19.0 [S7]                                               | `/my` pages, the portal home counters, report download helpers                                                                                                                                                              |
| `l10n_do_payroll`           | this repository, built I1–I4                            | decisions (its section C, R104 lookup), the stored identity document on each payslip (its R98), `DO_NETO`, holidays; I6, I8, I9 are still to build (see Implementation steps)                                               |
| `l10n_do_bank_payment_file` | this repository, built                                  | Banesco file, `PN`/`PP`, bank directory, Dominican account type, checks, text normalisation                                                                                                                                 |

## Behaviour

### A. Modules, licences, dependencies

- **R1.** Three modules, each version `19.0.1.0.0`, author
  `open-erp-suite contributors`, `development_status` `Alpha`, with `readme/`, tests and
  `CLEANROOM.md`:

  | Module                    | Purpose                                                                                                                                       | Depends on                                                                                    | Licence |
  | ------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | ------- |
  | `payroll_payment_batch`   | Pays the net pay of confirmed payslips through OCA payment orders, never twice, with approval of changed accounts and payroll confidentiality | `payroll_account`, `account_payment_batch_oca`                                                | AGPL-3  |
  | `l10n_do_payroll_payment` | Dominican glue: `DO_NETO` is the net-pay rule, Banesco `PN` file for payroll orders with the payslip's identity document, decision DB1        | `payroll_payment_batch`, `l10n_do_payroll`, `l10n_do_bank_payment_file`; `auto_install: True` | AGPL-3  |
  | `payroll_portal`          | Employees see and download their own confirmed payslips in the portal; the former-employee access policy                                      | `payroll`, `portal`                                                                           | LGPL-3  |

- **R2.** `payroll_payment_batch` and `l10n_do_payroll_payment` are **AGPL-3** because
  they depend on AGPL-3 modules (`account_payment_batch_oca`; `l10n_do_payroll` and
  `l10n_do_bank_payment_file` are AGPL-3). This departs from AGENTS.md rule 14's
  `LGPL-3` for the reason `standards/licences.md` gives. They copy no OCA code.
- **R3.** `payroll_payment_batch` and `payroll_portal` contain nothing Dominican in code
  and work for a company of any country. `payroll_portal` does not depend on
  `payroll_payment_batch` or on `l10n_do_payroll`.
- **R4.** Supplier orders behave exactly as without these modules, except R10's
  exclusion of net-pay items. OCA's, `l10n_do_payroll`'s and
  `l10n_do_bank_payment_file`'s own tests keep passing with the modules installed.

### B. Net pay in accounting (`payroll_payment_batch`)

- **R5.** A salary rule gets a flag **Neto a pagar al empleado** (our design). A payslip
  can be paid by bank only when exactly one of its lines with a non-zero total comes
  from a flagged rule (otherwise skip reason P-S10).
- **R6.** The credit account of a flagged rule must be reconcilable. If it is not, the
  payslip is skipped with P-S12 and the rule form shows a warning (our design).
- **R7.** When a payslip is confirmed and `payroll_account` posts its entry, the journal
  item made for the net-pay line (the credit item; for a refund, the debit item) gets
  the employee's work contact as partner, whatever the account type, and a link to the
  payslip. This is the **net-pay item**. Other items keep `payroll_account`'s partner.
  Basis: `payroll_account` puts no employee on a payable account such as `l10n_do`'s
  21010600 "Nóminas por Pagar", so no payment could be matched to an employee [checked,
  S4, S8]. `l10n_do_payroll` R83 and R103 make the same choice for `DO_NETO`; both
  overrides give the same result. An employee with no work contact cannot have a payslip
  confirmed (error P-E12).
- **R8.** A module that groups payroll entries (for example `l10n_do_payroll`'s "one
  entry per pay run", its R86) must keep one net-pay item per payslip, with the link. A
  payslip with no linked net-pay item is never matched by amount or account: it is
  skipped with P-S9.
- **R9.** On each confirmed payslip, payroll users see **Pendiente de pago** (the
  net-pay item's residual), **Retenido** (R24) and **Pagado**. `paid` is true when the
  net-pay item is fully reconciled (residual 0) and at least one reconciliation is with
  a payment or with a refund's net-pay item (our design; it replaces OCA's manual
  meaning of the field for payslips that have a net-pay item).

### C. Payroll orders

- **R10.** An order is a **payroll order** when it is created by **Pagar por banco**
  (R11). The flag is set at creation and never changes. A payroll order's lines must
  each point to a net-pay item; a supplier order refuses any line pointing to a net-pay
  item (error P-E4, at line creation and at confirmation). OCA's "create lines from
  journal items" wizard never proposes net-pay items for supplier orders, and proposes
  only net-pay items for payroll orders.
- **R11.** **Pagar por banco** is a button on a pay run and an action on a selection of
  payslips, for payroll users. Its form asks for: the payment method line (outbound,
  usable in payment orders, of a bank journal of the payslips' company); the execution
  date (required; default the run's end date, or today if that is past); the description
  (default "Nómina " followed by the run's name, or by the period of the first payslip
  when started from a selection); and, optionally, an existing draft payroll order of
  the same journal to add to. It creates the order (or adds to it) with the lines of
  R12, and shows a summary: number of payslips added, and each skipped payslip with its
  reason (P-S1 to P-S12, DO-S1, DO-S2). When nothing can be added, no order is created
  and error P-E5 lists the reasons. Before computing, it applies R20.
- **R12.** **Lines.** For each payslip that is confirmed, not a refund and has an
  available amount above zero:
  1. If nothing of its net-pay item has been paid, offset, held or put in a live order
     yet, the net pay is split over the employee's active salary accounts: with one
     account, all of it; with several, following Community's `salary_distribution`:
     accounts with a fixed amount first, in sequence order, each receiving min(fixed
     amount, what remains); then the remainder is split by the percentage accounts, each
     share rounded half up to the cent, and the last percentage account takes the
     rounding difference; if no percentage account exists, what remains goes to the
     first account in sequence (our design: Community stores the split but defines no
     payment rule).
  2. Otherwise the whole available amount goes to the first salary account in sequence
     (our design: a split of a remainder has no meaning).
  3. If any account that step 1 or 2 would use is unusable (P-S5 to P-S7), the payslip
     is skipped entirely, never paid in part (our design).

  Each line has: partner = the work contact; the salary account; the amount; the net-pay
  item; the payslip; the communication of R13; the order's execution date.

- **R13.** **Communication** (our design): `Nómina AAAA-MM` when the payslip covers one
  whole calendar month, otherwise `Nómina AAAA-MM-DD a AAAA-MM-DD` (its first and last
  day). When the line pays what remains of a corrected payslip after R20 offset an
  original that had been paid, the text starts with `Ajuste nómina` instead of `Nómina`.
  No communication, description or reference contains an amount, a wage, a job or a pay
  item name.
- **R14.** A payroll order has one company, one bank journal, the company's currency,
  and one fixed execution date, so it has one lot. OCA's grouping of lines (same
  partner, account, date) into one payment applies.
- **R15.** Payroll users create, edit, confirm and cancel payroll orders without OCA's
  payment group (this module grants it for payroll orders only). They cannot create
  supplier orders unless they hold OCA's group.
- **R16.** While an order is draft, a payroll user may lower a line's amount (above
  zero), change its salary account to another of the same employee's salary accounts, or
  remove it. The partner and the net-pay item cannot change. Lines cannot be typed by
  hand without a net-pay item.
- **R17.** **Execution date** [official, CT art. 196: salary is paid on a working day]
  (S2): when the date is a Sunday or a global time-off day of the company's working
  calendar, the order shows warning P-W1. It does not block: the bank decides when funds
  move, and the date stays the user's choice (our design).
- **R18.** A pay run shows, for payroll users, a **Pago** summary: number and total of
  payslips paid, partly paid, in live orders, held, and not paid.

### D. A salary is never paid twice

- **R19.** **Invariant.** For every net-pay item: (sum of its lines in live orders) +
  (its held amount) ≤ (its residual). It is checked when a line is created or its amount
  changes, when an order is confirmed, approved and its file generated. A violation
  raises P-E1, naming the payslip, the employee and the other orders. Uploading an order
  reconciles its payments with the net-pay items (OCA), so the residual falls by what
  was paid. A reconciliation or a payment made by hand that would break the invariant is
  refused with P-E1 too.
- **R20.** **Corrections** (our design within CT art. 201, which lists what may be
  deducted from salary [official, S2]): before lines are computed, for each employee of
  the payslips concerned:
  1. the net-pay item of each refund R of an original O is reconciled first with O's
     net-pay item while O's residual is above zero; this step is skipped while O's
     amount is held (R24) or in a live order, so that the employee cannot be paid both O
     and its corrected payslip in full;
  2. what remains of R is reconciled with the net-pay item of O's **corrected payslip**:
     a confirmed, non-refund payslip of the same employee and company with the same
     first and last day as O, confirmed after R and not itself refunded (the oldest if
     several);
  3. nothing is ever reconciled across employees or periods. What remains of R after
     step 2 is money the employee owes: the payslip shows it, skip reason P-S8 names it,
     and it is neither paid nor deducted automatically (recovering it from another
     period's pay would be a deduction that art. 201 does not plainly cover; see Q5).

  So after a correction, the employee receives in total exactly the corrected net pay
  (tests 7–9). These steps also run when a payslip is confirmed or refunded.

- **R21.** Refunding or cancelling a payslip whose net-pay item has a line in a live
  order is refused with P-E2, naming the order. (`l10n_do_payroll` R77 already refuses
  cancelling a paid payslip.)
- **R22.** Registering any other payment (Community's payment registration from journal
  items) against a net-pay item that has a line in a live order is refused with P-E3.
  Otherwise it is allowed, and the residual falls by that payment.
- **R23.** **Cancelling after the file.** Cancelling a payroll order in state file
  generated or file uploaded first asks **¿Se envió el archivo o la orden al banco?**
  with three answers, **No se envió**, **Sí se envió**, **No lo sé**, and a note. The
  answer, note, user and moment are stored on the order. A payroll officer may cancel a
  generated order; only a payroll manager may cancel an uploaded one (P-E9). Without an
  answer nothing is cancelled (P-E10).
- **R24.** **Held amounts.** With **Sí se envió** or **No lo sé**, each line's amount
  becomes a **held** amount on its net-pay item, naming the order. Held amounts are not
  available (R19). A payroll manager resolves each held amount in one of two ways, each
  with a required reason, and the user and moment are stored:
  - **Liberar**: the bank did not pay it; the amount becomes available again;
  - **Confirmar pagado**: the bank paid it; a payment is created and posted as the order
    would have (same journal, execution date, salary account, amount), reconciled with
    the net-pay item.
- **R25.** **Files made again.** Every time a payroll order's file is generated, a file
  record is kept: its number within the order (1, 2…), the file's sha256, size, number
  of payments, total, user and moment, and later the R23 answer if the order is
  cancelled. Generating again after a cancellation shows the earlier records of the
  order on the confirmation dialog. Together with R19 and R24, no net-pay item can be in
  two files that the bank might both execute.
- **R26.** **Rejected by the bank.** On an uploaded payroll order, a payroll officer may
  mark one of its payments **Pago rechazado por el banco** with a required reason. The
  payment is unreconciled and cancelled, the net-pay item's residual returns, and the
  order's chatter records the rejection without the amount (our design: the module does
  not read bank answer files, like `l10n_do_bank_payment_file` R49).
- **R27.** **Paid in parts.** A run can be paid over several orders (some employees now,
  others later) and a payslip can be paid in several parts (R16 lowers a line; the rest
  stays available). R12 step 2 pays any remainder.

### E. Approval and changed bank accounts

- **R28.** `payroll_payment_batch` adds the group **Aprobar pagos de nómina**, which
  implies only Internal User.
- **R29.** A confirmed payroll order has an approval status: **Por aprobar**, then
  **Aprobada** or **Rechazada**. Only an approver may approve or reject. Generating the
  file (or moving to "file generated" with a method that makes no file) requires
  **Aprobada** (P-E8), and so does marking the order as uploaded.
- **R30.** When the company setting **Aprobador distinto de quien prepara** is on (the
  default; our design), the user who confirmed the order cannot approve it (P-E6).
- **R31.** Rejecting needs a reason; the order goes back to draft (OCA removes its
  payments and lot) and the reason is recorded.
- **R32.** **Changed accounts.** For each line, the module compares its salary account
  with the employee's **last paid account**: the account of the most recent line of that
  employee, in the same company, in an uploaded payroll order, whose payment was not
  rejected (R26). Each line falls in at most one kind:
  - **Primera vez**: there is no last paid account;
  - **Cuenta distinta**: the account is another record than the last paid account;
  - **Cuenta modificada**: same record, but its sanitised number, bank or holder name
    differs from the snapshot stored when that last line was uploaded (R36).
- **R33.** The approval view lists every line with a kind, one row per employee and
  account: employee name; kind; bank; account shown as `••••` and its last four digits;
  the previous account the same way, with its bank; who created or last changed the
  account and when (from the account's creation and its tracked changes); and, when the
  account was marked trusted after the last paid order, who did it and when. The list
  shows **no amounts**. Lines with no kind are not listed.
- **R34.** When the list is not empty, approving requires ticking **Revisé los cambios
  de cuenta bancaria** (P-E7). The approval stores: user, moment, number of listed
  changes, the tick, and a fingerprint: the SHA-256 of the order's lines sorted by
  net-pay item, each as (net-pay item id, account id, sanitised number, bank id, holder
  name, amount in cents).
- **R35.** If the fingerprint no longer matches (a line or amount changed, an account's
  number, bank or holder name was edited), the approval is void: status back to **Por
  aprobar**, a chatter message says so without amounts, and R29 blocks the file until a
  new approval; an order whose file was already generated can be approved again.
  Community's own lock (number and partner of a trusted account cannot change while
  trusted) stays.
- **R36.** When an order is uploaded, each line stores a snapshot of its account:
  sanitised number, bank, holder name.

### F. Who sees what

- **R37.** What each role sees of a payroll order (enforced by access rights and record
  rules, not only by views; a field or record marked "no" raises an access error or is
  absent from searches, also through RPC):

  | Item                                                                                                                                                                                                                                              | Payroll manager            | Payroll officer                     | Approver (no payroll group)         | Payment handler               | Accountant (no payroll group, no payment group) |
  | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------- | ----------------------------------- | ----------------------------------- | ----------------------------- | ----------------------------------------------- |
  | Order summary: reference, description, company, bank journal, company bank account, method, execution date, state, approval status and who/when, who confirmed and when, file date and user, upload date, number of employees, number of payments | yes                        | yes                                 | yes                                 | yes                           | no                                              |
  | Order total                                                                                                                                                                                                                                       | yes                        | yes                                 | only if employees ≥ threshold (R38) | only if employees ≥ threshold | no                                              |
  | Changed-account list (R33): names, banks, masked numbers, no amounts                                                                                                                                                                              | yes                        | yes                                 | yes                                 | no                            | no                                              |
  | Payment lines (names with amounts), lots, the order's payments (`account.payment`)                                                                                                                                                                | yes                        | lines of payslips it can read (R42) | no                                  | no                            | no                                              |
  | The file, its attachment, the printed payment order                                                                                                                                                                                               | yes                        | yes (R42)                           | no                                  | no                            | no                                              |
  | Payslips, net-pay items' payroll view (R9)                                                                                                                                                                                                        | yes                        | as OCA's officer rule               | no                                  | no                            | no                                              |
  | Journal entries of payslips and of the order's payments (R40)                                                                                                                                                                                     | as accounting groups allow | as accounting groups allow          | as accounting groups allow          | as accounting groups allow    | as accounting groups allow                      |

- **R38.** Company setting **Mínimo de empleados para mostrar el total** (default 5; our
  design: a total over few people reveals their pay). Below it, the total reads "Oculto
  (menos de N empleados)".
- **R39.** **Actions.** Payroll users: create, edit, confirm, cancel (R23), generate and
  download the file, mark uploaded, mark rejected (R26). Approvers: approve, reject.
  Payment handlers: mark an approved order with a generated file as uploaded (the
  payments are posted with elevated rights; they see only the summary). Nobody without a
  payroll group can generate or download a payroll order's file.
- **R40.** **What this cannot hide** [inferred]: journal items are readable by every
  Community accounting group, and Community has no per-journal restriction. The payslip
  entries and the payment entries show net pay per employee on the net-pay account (as
  `l10n_do_payroll` R90 accepts). Hiding journal items would make accounting reports
  wrong for those users, so this module does not. The settings page says it in our own
  words (Appendix A, P-I1): whoever must handle payments without seeing salaries gets
  only Internal User, OCA's payment group and, if they approve, **Aprobar pagos de
  nómina**, and no accounting group.
- **R41.** A user with only Internal User plus OCA's payment group and/or the approver
  group can do their R39 actions: a menu **Pagos de nómina** lists the payroll orders of
  their companies with the R37 summary, and every action works without an accounting
  group (tested).
- **R42.** A payroll officer sees the lines whose payslip OCA's officer rule lets them
  read; other lines of the same order count only in the summary. Pagar por banco used by
  an officer takes only the payslips they can read. A payroll manager sees all.
- **R43.** Payroll orders never send OCA's payment notification emails, whatever the
  method line says, and nothing this module posts in an order's chatter contains an
  amount of a single employee.
- **R44.** Payments created by payroll orders are absent from payment lists and searches
  for every user without a payroll group (accountants included); their journal entries
  stay readable as R40 says, and opening such an entry works without error.

### G. Dominican companies (`l10n_do_payroll_payment`)

- **R45.** On install, `l10n_do_payroll`'s `DO_NETO` rule is flagged as the net-pay rule
  (R5). No other shipped rule is.
- **R46.** **Decision DB1** is added to `l10n_do_payroll`'s decisions (its R19–R27, same
  mechanism, same rule: nothing pre-selected). Question: **¿Cómo consta que el salario
  puede pagarse por transferencia bancaria?** Options and basis:
  - **aceptacion_individual**: each employee's acceptance is recorded on the employee
    (date and optional document) before their salary is paid by transfer. Basis: ILO
    Convention 95, ratified by the Dominican Republic, art. 5: salary is paid directly
    to the worker unless national law, a collective agreement or an arbitral award
    provides otherwise, or the worker accepts another method [official, S2]; CT art. 196
    (salary paid personally; place "salvo convención en contrario") [official, S2].
  - **convenio_colectivo**: a collective agreement or arbitral award provides payment by
    transfer; its reference is required in the answer's notes. Basis: the same art. 5
    [official, S2].

  Needed when: Pagar por banco for a Dominican company, on the execution date. With no
  answer in force, Pagar por banco stops with `l10n_do_payroll`'s D-E4 naming DB1.

- **R47.** The employee gets **Aceptó el pago por transferencia el** (date) and an
  optional document, readable and editable by payroll users only. With
  `aceptacion_individual`, an employee without a date on or before the execution date is
  skipped with DO-S1.
- **R48.** Payroll orders with the Banesco method always write `PN` in the file header,
  whatever the method line's transaction type; supplier orders keep the method line's
  type (`l10n_do_bank_payment_file` R19, R36 item 3; survey §3.4 point 3).
- **R49.** **Identification** in a payroll order's detail records is the identity
  document number stored on the line's payslip (`l10n_do_payroll` R98), not the
  partner's tax ID; for a payment grouping several payslips, the latest payslip's. It is
  normalised and checked (1–15 characters) as `l10n_do_bank_payment_file` R26 and R43
  do. This needs a hook in `l10n_do_bank_payment_file` that returns the identification
  of a payment line and of a payment (default: today's behaviour), added by step 5.
- **R50.** **Email and phone** in payroll detail records: company setting **Datos de
  contacto del empleado en el archivo del banco**, **Ninguno** (default) or **Correo y
  móvil de trabajo** (the employee's work email and work mobile, under
  `l10n_do_bank_payment_file` R45 and R46) (our design: survey §3.4 point 5).
- **R51.** Pagar por banco skips a payslip whose salary account has no Dominican account
  type (DO-S2), instead of letting the Banesco check fail at confirmation.
- **R52.** The execution-date warning (R17) uses the holidays `l10n_do_payroll` loads
  into the company calendar (its R5).
- **R53.** Everything else in the Banesco file follows `l10n_do_bank_payment_file`
  unchanged: name from the account holder, description from R13 normalised, one date,
  DOP.

### H. Payslips in the portal (`payroll_portal`)

- **R54.** A logged-in user (portal or internal) sees the payslips of every employee
  record whose `user_id` is that user, in any company, active or archived, that are
  confirmed (`done`), not cancelled, published (R56) and allowed by the former-employee
  policy (section I). Nothing else.
- **R55.** The portal home shows a card **Volantes de pago** with the count. The page
  `/my/payslips` lists them, newest period first, 20 per page, filterable by year, with
  columns **Número**, **Período** (`dd/mm/aaaa – dd/mm/aaaa`), **Empresa** (only when
  the user has payslips in more than one company), **Tipo** (**Volante** or **Reverso**)
  and **Pago** (**Pagado** or **Pendiente**, from `paid`). The list shows **no amounts**
  (our design: fewer places where pay can be read over a shoulder).
- **R56.** Company setting **Publicar el volante**: **Al confirmarlo** (default) or **Al
  pagarlo** (only once `paid` is true) (our design).
- **R57.** `/my/payslips/<id>` shows the same fields, a link **Reverso de …** or
  **Reversado por …** between a payslip and its refund, and the PDF embedded, with a
  **Descargar** button (`/my/payslips/<id>/pdf?download=1`).
- **R58.** The PDF is the report chosen in the company setting **Formato del volante en
  el portal**: any `qweb-pdf` report on `hr.payslip` (others are refused); default OCA's
  `payroll.action_report_payslip`. A Dominican company chooses `l10n_do_payroll`'s
  "Volante de pago" (`l10n_do_payroll.report_volante_pago`, its R97) when it exists. It
  is rendered for that one payslip with elevated rights, never stored as an attachment,
  sent with `Cache-Control: no-store`, and named `Volante <número>.pdf` with `/`
  replaced by `-`.
- **R59.** Any other id (another person's payslip, a draft, a cancelled, unpublished or
  hidden one, or no record) gives the same "not found" answer (HTTP 404), so the answer
  never tells whether the payslip exists (our design).
- **R60.** Payslips have no share links and no access tokens: an `access_token`
  parameter is ignored; anonymous visitors are sent to the login page.
- **R61.** Nothing changes in the back office: a user without a payroll group still
  cannot read `hr.payslip` or its lines, through views or RPC (`l10n_do_payroll` R91,
  R94). The portal pages read through their own ownership check.
- **R62.** A payroll user's own `/my/payslips` shows only their own payslips.
- **R63.** The first time the employee opens a payslip's PDF in the portal, the payslip
  stores **Visto por el empleado el** (date and time), shown to payroll users; later
  openings and back-office prints do not change it (our design: it shows the employee
  was informed of the elements of their pay, ILO C95 art. 14 b [official, S2]).
- **R64.** Company setting **Avisar por correo** (default off; our design). When on,
  each time a payslip becomes visible (R54, R56) the user gets an email: subject **Nuevo
  volante de pago disponible**, body P-N1 with the company, the period and the link, no
  amount and no attachment. It is not sent when the former-employee policy hides the
  payslip.
- **R65.** Payroll managers edit the settings of R56, R58, R64 and section I on a page
  **Nómina › Configuración › Volantes en el portal**.

### I. Former employees

- **R66.** A former employee's access to their payslips is a choice of each business
  (survey H11). The module ships the options below with their basis; **none is
  pre-selected** and none is applied silently.
- **R67.** The policy has these values:
  - **Sin decidir**: the initial value; it cannot be chosen back once left.
  - **Termina al salir de la empresa** (`al_terminar`): the last day of access is the
    end date. Basis: the holder of personal data must prevent unauthorised access and
    give access only to those entitled (Ley 172-13 arts. 5.5, 13.2, 13.6); the former
    employee can still ask for copies, to be given within five working days (art. 10)
    [official text read from a non-official copy, S1; see Q7].
  - **Sigue durante un plazo** (`plazo`), with a number of days N from 1 to 3650 that
    the business sets: the last day of access is the end date plus N days. Basis: labour
    claims prescribe one to three months after the contract ends and cannot reach rights
    born more than a year before it ended (CT arts. 701–704), and the employer bears the
    burden of the records it must keep (CT art. 16) [official, S2]; the business sizes N
    to that.
  - **Sin límite** (`sin_limite`): access stays as long as the user can log in. Basis:
    every person may access the data kept about them, and data must be stored so that
    this is possible (Ley 172-13 arts. 5.2 d, 10) [S1].
- **R68.** While the policy is **Sin decidir**, former employees see no payslips: the
  list shows message P-M1 and every payslip page answers 404. The settings page shows
  warning P-I2 with the number of former employees who have a portal login. Current
  employees are unaffected. (Our design: no access is granted before the business
  decides; the state is visible, not silent. See Q2.)
- **R69.** **Former employee**: an employee record that is archived, or whose Community
  `departure_date` is before today. **End date**: the departure date; for an archived
  record with no departure date, the date it was archived, which the module stores when
  it happens (our design).
- **R70.** **Choosing.** A payroll manager chooses an option, N when needed, the date
  from which it applies, the adviser's name and role (free text, required), and an
  optional note and attachment. The module stores the user and the moment. Choices are
  never edited or deleted: a new choice replaces the previous one from its start date,
  and the history stays readable to payroll managers (same pattern as `l10n_do_payroll`
  R20; our design for a module that does not depend on it).
- **R71.** The policy is applied when each page is requested, with the policy in force
  today and today's date: a former employee sees their payslips up to and including the
  last day of access, and from the next day the list shows P-M2 with that last day, and
  payslip pages answer 404.
- **R72.** An employee record that is unarchived or whose departure date is cleared
  becomes current again and sees all of its payslips (our design).
- **R73.** Whether a former employee can still log in at all (Community's departure
  wizard may archive the user) is outside this module.

### J. Language and tests

- **R74.** All user-visible text is written in English in the source and translated in a
  complete Spanish (`es`) translation shipped with each module, using the Spanish texts
  of Appendix A. Codes (`DB1`, `P-E1`, option keys) are not translated.
- **R75.** Tests use only the fictional data of "Acceptance tests", run without network
  access, cite the requirement they cover, compare amounts to the cent and bank files
  byte for byte (expected files written by hand from this spec, kept in `tests/files/`
  and excluded from formatting, as `l10n_do_bank_payment_file` R54 does).

## Data

In our own terms; technical names are suggestions under each module's prefix
(`standards/naming.md`).

`payroll_payment_batch`:

- **Salary rule**: net-pay flag (R5).
- **Journal item** (`account.move.line`): link to the payslip of a net-pay item (R7).
- **Payslip**: pending, held, paid (computed, R9); money owed after a correction (R20).
- **Payment order**: payroll flag (R10); approval status and the approval record (user,
  moment, changes count, tick, fingerprint) (R29–R35); cancellation answer, note, user,
  moment (R23); file records (number, sha256, size, count, total, user, moment) (R25).
- **Payment line**: payslip link; account snapshot at upload (R36).
- **Held amount** (new): net-pay item, order, amount, state held / released / confirmed
  paid, reason, user, moment (R24).
- **Payment**: rejected flag, reason, user, moment (R26).
- **Company**: approver-different flag (R30), total threshold (R38).
- **Group**: Aprobar pagos de nómina (R28).

`l10n_do_payroll_payment`:

- **Decision DB1** record in `l10n_do_payroll`'s decisions (R46).
- **Employee**: accepted-transfer date and document (R47).
- **Company**: contact data in the bank file (R50).

`payroll_portal`:

- **Payslip**: first viewed by the employee (R63).
- **Employee**: archive date (R69).
- **Company**: publication, report, email setting (R56, R58, R64).
- **Former-employee policy** (new, per company, history): option, days, start date,
  adviser, note, attachment, user, moment (R67, R70).

## Acceptance tests

### Fixtures for `payroll_payment_batch` (tests 1–20)

- Today is frozen at **2026-03-30** unless a test says otherwise.
- Company **"Prueba Pagos SRL"**, currency DOP, the generic chart Community's account
  tests install. Accounts created by the test: **Sueldos** (expense) and **Nóminas por
  Pagar** (payable, reconcilable). Journal **Nómina** (general). Bank journal **Banco
  Nómina** with company account `1234567890` at bank "Banco Uno", and an outbound
  payment method line **Transferencia** (manual method, usable in payment orders, bank
  account required, grouping on).
- Structure **"Estructura de prueba"**: `BASIC` = version wage (debit Sueldos); input
  rules `BONO` (debit Sueldos) and `DESC` (credit Sueldos); `NET` = `BASIC` + `BONO` −
  `DESC`, credit Nóminas por Pagar, **flagged** net-pay rule.
- Employees (monthly versions from 2025-01-01, Darío's from 2026-03-01), each with a
  work contact and salary accounts trusted by the test:
  - **Ana Ficticia Pérez**, wage 60,000.00, department Ventas; account `001234500011` at
    "Banco Uno".
  - **Bruno Inventado Gómez**, wage 300,000.00, department Administración; accounts
    `0712300022` at "Banco Dos" (percentage 100 %, sequence 2) and `0712300099` at
    "Banco Dos" (fixed 50,000.00, sequence 1).
  - **Darío Muestra Peña**, wage 40,000.00, department Ventas; accounts `2345670033` at
    "Banco Tres" (70 %, sequence 1) and `9600123445` at "Banco Cuatro" (30 %, sequence
    2).
- Pay run **"Marzo 2026"** (2026-03-01 to 2026-03-31) with Ana, Bruno and Darío,
  confirmed; payslip numbers set by the test: `SLIP/101` (Ana), `SLIP/102` (Bruno),
  `SLIP/103` (Darío). Pay run **"Febrero 2026"** with Ana (`SLIP/091`) and Bruno
  (`SLIP/092`), confirmed, paid by an uploaded payroll order `PAY-FEB` to the accounts
  above.
- Users (all Internal User): **Oficial de nómina** (payroll officer; OCA's officer rule
  lets them read Ventas payslips only), **Gerente de nómina** (payroll manager, and
  `account.group_validate_bank_account`), **Recursos Humanos** (`hr.group_hr_manager`),
  **Tesorera** (OCA payment group only), **Aprobadora** (Aprobar pagos de nómina only),
  **Contador** (`account.group_account_user` only). Orders are confirmed by the payroll
  manager unless a test says otherwise, approved by Aprobadora, generated by the payroll
  manager and uploaded by Tesorera.
- A vendor bill of 1,000.00 from supplier "Suplidora Ficticia SRL", due 2026-03-31.

### Net pay and orders

1. (R5, R7, R9) After the March run: each payslip has one net-pay item on Nóminas por
   Pagar, with the employee's work contact as partner and a link to the payslip: credit
   60,000.00 (Ana), 300,000.00 (Bruno), 40,000.00 (Darío). The `BASIC` items have no
   partner. Each payslip shows Pendiente de pago equal to its net pay and Pagado false.
2. (R11–R14) Pagar por banco on "Marzo 2026", method Transferencia, execution date
   2026-03-31. One payroll order, draft, description "Nómina Marzo 2026", with 5 lines,
   each with communication "Nómina 2026-03":

   | Employee | Account        | Amount     |
   | -------- | -------------- | ---------- |
   | Ana      | `001234500011` | 60,000.00  |
   | Bruno    | `0712300099`   | 50,000.00  |
   | Bruno    | `0712300022`   | 250,000.00 |
   | Darío    | `2345670033`   | 28,000.00  |
   | Darío    | `9600123445`   | 12,000.00  |

   Total 400,000.00; nothing skipped. Confirming gives one lot and 5 payments.

3. (R12 step 3, R14, R27) Bruno's account `0712300022` untrusted. Pagar por banco: the
   order has Ana's and Darío's 3 lines (100,000.00); Bruno is skipped with P-S6 naming
   `0712300022`. Confirm, approve, generate, upload. Trust the account; Pagar por banco
   again: a new order with Bruno's 2 lines (300,000.00); Ana and Darío are skipped with
   P-S2.
4. (R19, R11) With the order of test 2 still draft, Pagar por banco again: no order is
   created; P-E5 lists each payslip with P-S3 naming the first order. Adding a line for
   Ana's net-pay item to another draft payroll order fails with P-E1.
5. (R10) A supplier order with method Transferencia: OCA's wizard (due date up to
   2026-03-31, all journal items) proposes the vendor bill and no net-pay item. Creating
   a line on it for Ana's net-pay item fails with P-E4.
6. (R16, R19, R27, R12 step 2) In the draft order of test 2, set Ana's line to
   20,000.00: accepted; 60,000.01: P-E1 (60,000.00 available). Confirm, approve,
   generate, upload: Ana's Pendiente de pago is 40,000.00, Pagado false. Pagar por banco
   with Ana's payslip: one line of 40,000.00 to `001234500011`. After its upload Ana's
   Pagado is true.

### Corrections, files, rejections

7. (R20, R13) Test 2's order uploaded (Ana paid 60,000.00). The manager refunds
   `SLIP/101` (refund `SLIP/104`) and confirms a corrected payslip `SLIP/105` for March
   with input `BONO` 2,500.00 (net 62,500.00). Pagar por banco with `SLIP/105`: the
   refund's item is reconciled with `SLIP/105`'s; one line of 2,500.00, communication
   "Ajuste nómina 2026-03". After its upload, `SLIP/101`, `SLIP/104` and `SLIP/105` have
   residual 0, and Ana's two payments total 62,500.00.
8. (R20) As test 7 but `SLIP/105` has input `DESC` 2,000.00 (net 58,000.00). Pagar por
   banco: no order; P-E5 shows P-S8 "Ana … debe 2,000.00 por la corrección de SLIP/101".
   `SLIP/105` residual 0; the refund's item residual 2,000.00 (debit).
9. (R20, R13) `SLIP/101` in no order. Refund it, confirm `SLIP/105` with `BONO`
   2,500.00. Pagar por banco on the run and `SLIP/105`: `SLIP/101` and its refund are
   reconciled together; the order has one line for Ana of 62,500.00 with communication
   "Nómina 2026-03"; `SLIP/101` is skipped with P-S2.
10. (R21) `SLIP/101` in a draft order: refunding it fails with P-E2 naming the order;
    cancelling it fails with P-E2.
11. (R22) `SLIP/101` in a draft order: registering a payment on its net-pay item from
    the journal items fails with P-E3. Remove the line; registering 60,000.00 works;
    Pagar por banco then skips Ana with P-S2.
12. (R23, R24) Test 2's order generated, not uploaded. (a) The officer cancels with "No
    se envió": cancelled; Pagar por banco re-adds all three payslips. (b) Same, with "No
    lo sé" and note "Sin confirmación del banco": one held amount per line, 60,000.00
    (Ana), 50,000.00 and 250,000.00 (Bruno), 28,000.00 and 12,000.00 (Darío); Pagar por
    banco skips all three payslips with P-S4. The officer's "Liberar" on Ana fails
    (access error). The manager releases Ana's with reason "El banco confirma que el
    lote no se ejecutó (ref. 7781)": Ana is available again. The manager confirms
    Bruno's two held amounts paid with reason "Débito visto en el estado de cuenta": two
    posted payments of 50,000.00 and 250,000.00 dated 2026-03-31 in Banco Nómina, to
    `0712300099` and `0712300022`, reconciled; Bruno's Pagado true. Each record shows
    user, moment and reason. (c) An uploaded order: the officer's cancel fails with
    P-E9; the manager must answer.
13. (R25) Generate test 2's order, cancel with "No se envió", back to draft, confirm,
    approve, generate again: two file records, numbers 1 and 2, each with a sha256,
    count 5, total 400,000.00, user and moment; record 1 has the answer "No se envió";
    the second generation dialog listed record 1.
14. (R26, R12 step 2) Test 2's order uploaded. The officer marks Ana's payment "Pago
    rechazado por el banco", reason "Cuenta cerrada": the payment is cancelled, Ana's
    residual is 60,000.00, the order's chatter names the rejection without the amount.
    Pagar por banco: one line for Ana of 60,000.00 to `001234500011`.

### Approval and changed accounts

15. (R28–R36) On 2026-03-20 Recursos Humanos creates Ana's account `001234500099` at
    "Banco Uno", sets it as her only salary account; on 2026-03-21 Gerente de nómina
    trusts it. The officer (who reads Ventas payslips only, R42) uses Pagar por banco on
    the March run: the order has Ana's line (`001234500099`) and Darío's two lines; the
    officer confirms it. The approval list shows, with no amount:
    - Ana Ficticia Pérez — Cuenta distinta — Banco Uno — `••••0099` — antes `••••0011`
      (Banco Uno) — creada por Recursos Humanos el 20/03/2026 — confiada por Gerente de
      nómina el 21/03/2026;
    - Darío Muestra Peña — Primera vez — Banco Tres — `••••0033`;
    - Darío Muestra Peña — Primera vez — Banco Cuatro — `••••3445`.

    The officer cannot approve (P-E6: they confirmed it, and they are not an approver).
    Aprobadora approving without the tick: P-E7; with it: Aprobada, record with 3
    changes. Then the manager untrusts `001234500099`, edits its holder name to "Ana F.
    Pérez" and trusts it again: status back to Por aprobar with a chatter message;
    generating the file fails with P-E8; the new approval list shows Ana as Cuenta
    distinta again (the last paid account is still `001234500011`).

16. (R32, R36) Before the March run, the manager untrusts Ana's `001234500011`, edits it
    to `001234500012` and trusts it. The March order's list shows Ana — Cuenta
    modificada — `••••0012` — antes `••••0011`, and Darío's two Primera vez rows. Bruno
    is not listed (same accounts as `PAY-FEB`, unchanged).

### Who sees what

17. (R37–R44) The order of test 2 (3 employees), confirmed and approved:
    - As Tesorera: reading the summary works (journal Banco Nómina, execution date
      2026-03-31, 3 employees, 5 payments, approval Aprobada); the total reads "Oculto
      (menos de 5 empleados)"; with the company threshold set to 3 it reads 400,000.00.
      Reading its payment lines, lots or payments raises an access error, and searching
      payments of the order returns none. Reading the file field or attachment raises an
      access error; generating the file raises an access error. After the manager
      generates it, Tesorera marks it uploaded: the order is uploaded and its payments
      posted. Tesorera can do all of this with no accounting group, from the menu Pagos
      de nómina.
    - As Aprobadora: the summary and the changed-account list; lines raise an access
      error.
    - As Contador: no payroll order in searches; searching payments of the order returns
      none; opening Ana's payment's journal entry works and shows 60,000.00 (R40).
    - As Oficial de nómina: reading Ana's and Darío's lines works; reading Bruno's
      (Administración) raises an access error; the summary counts 3 employees.
    - No chatter message of the order, in tests 2–17, contains "60,000", "300,000",
      "250,000", "50,000", "40,000", "28,000" or "12,000".
18. (R17) Execution date 2026-03-29 (a Sunday): warning P-W1. 2026-04-03 with a global
    time-off day "Viernes Santo" on the company calendar: P-W1. 2026-03-31: no warning.
    Confirming works in all three cases.
19. (R18) After test 3: the run's Pago summary reads 3 paid (400,000.00), 0 in orders, 0
    held, 0 not paid.
20. (R15) The officer creates and confirms a payroll order without OCA's payment group;
    creating a supplier order raises an access error.

### Fixtures for `l10n_do_payroll_payment` (tests 21–28)

- `l10n_do_payroll`'s shared fixtures (company "Prueba Nómina SRL", RNC `199000013`, Ana
  and Darío with cédulas `99900000011` and `99900000045`), with its I8 accounts
  (`DO_NETO` credits 21010600 "Nóminas por Pagar"), one entry per payslip.
- Bank journal **Banesco Nómina**, company account `1234567890` at the directory's
  Banesco; a method line with method `l10n_do_banesco`, transaction type **`PP`**,
  channel ACH.
- Ana's salary account `001234500011` at Banesco, savings; Darío's `0712300044` at
  Popular (routing `101010708`), savings; both trusted; holder names filled by Community
  from the work contacts ("Ana Ficticia Pérez", "Darío Muestra Peña").
- March 2026 payslips confirmed: Ana net 52,967.35 (survey example A), Darío net
  37,193.35 (40,000.00 − SFS 1,216.00 − AFP 1,148.00 − ISR 442.65, computed with
  `l10n_do_payroll`'s 2026 figures).
- DB1 answered `convenio_colectivo` from 2026-01-01, note "Convenio colectivo 2025-2027,
  cláusula 12 (ficticio)", unless a test says otherwise. Today 2026-03-30.

21. (R45) After install, `DO_NETO` is flagged; `DO_SFS`, `DO_AFP` and the ISR rule are
    not.
22. (R46) No DB1 answer: Pagar por banco fails with D-E4 naming DB1.
23. (R46, R47) DB1 answered `aceptacion_individual` from 2026-01-01; Ana accepted on
    2025-01-02, Darío has no date: the order has Ana only; Darío is skipped with DO-S1.
24. (R48, R49, R53, R13) Pagar por banco, description "Nómina marzo 2026", execution
    date 2026-03-31. Confirm, approve, generate. The file is exactly these three records
    (shown between `|` bars, which are not in the file; each record ends with CR LF),
    461 bytes in all:

    ```text
    |CNOMINA MARZO 2026             PN1234567890  31/03/2026DOP000009016070000000002|
    |DBANA FICTICIA PEREZ            001234500011        S            00000529673599900000011    NOMINA 2026 03                                                                                  |
    |DADARIO MUESTRA PENA            0712300044          S101010708   00000371933599900000045    NOMINA 2026 03                                                                                  |
    ```

25. (R50) Setting "Correo y móvil de trabajo"; Ana's work email `ana@prueba.example`,
    work mobile `+1 809-555-0111`; Darío has none. Ana's record becomes:

    ```text
    |DBANA FICTICIA PEREZ            001234500011        S            00000529673599900000011    NOMINA 2026 03                ana@prueba.example                                8095550111      |
    ```

    Darío's record is unchanged.

26. (R48) A supplier order on the same method line gives a header with `PP`, as
    `l10n_do_bank_payment_file` test 9.
27. (R49) After Ana's March payslip is confirmed, her cédula on the employee is changed
    to `99900000103`: the file still writes `99900000011`.
28. (R51) Ana's account without a Dominican account type: Pagar por banco skips her with
    DO-S2; Darío's line is created.

### Fixtures for `payroll_portal` (tests 29–40)

- Company "Prueba Pagos SRL" and the structure of the first fixtures; report setting
  default; publication "Al confirmarlo"; email off; policy Sin decidir.
- **Ana** linked to a **portal** user `ana.portal@prueba.example`. Her payslips:
  `SLIP/091` (Feb 2026, done), `SLIP/101` (Mar 2026, done), `SLIP/111` (Apr 2026,
  draft), `SLIP/095` (Feb 2026, cancelled).
- **Bruno** linked to an **internal** user with no HR or payroll group; `SLIP/102` (Mar
  2026, done).
- **Elena Supuesta Ruiz** linked to a portal user; departure date 2026-06-30; `SLIP/121`
  (May 2026) and `SLIP/131` (June 2026), done.
- **Gerente de nómina** is also linked to employee "Gerardo Prueba Soto", who has
  `SLIP/141` (Mar 2026, done).

29. (R54, R55) As Ana: the portal home card "Volantes de pago" shows 2; `/my/payslips`
    lists `SLIP/101` then `SLIP/091`, period "01/03/2026 – 31/03/2026" for the first,
    type Volante, no Empresa column; the page contains neither "60,000" nor "60.000".
30. (R59, R60) As Ana, `/my/payslips/<id>` answers 404 for `SLIP/102`, `SLIP/111`,
    `SLIP/095` and an id with no record, also with `?access_token=abc`. Anonymous
    `/my/payslips` redirects to the login page.
31. (R57, R58, R63) As Ana, `/my/payslips/<SLIP/101>/pdf?download=1`: HTTP 200,
    `application/pdf`, `Cache-Control: no-store`, file name `Volante SLIP-101.pdf`, the
    text contains "Ana Ficticia Pérez" and "60,000.00"; no attachment is created.
    `SLIP/101` now has Visto por el empleado el set; a second request leaves it
    unchanged; the manager printing it in the back office leaves it unchanged.
32. (R61) As Ana's portal user and as Bruno's internal user, RPC `search_read` on
    `hr.payslip` and on `hr.payslip.line` raises an access error.
33. (R57) The manager refunds `SLIP/091` (refund `SLIP/092`). Ana's list shows
    `SLIP/092` type Reverso with link "Reverso de SLIP/091"; `SLIP/091` shows "Reversado
    por SLIP/092".
34. (R56) Publication "Al pagarlo": `SLIP/101` (paid false) is not listed and answers
    404; once `paid` is true it is listed.
35. (R58) Setting the report to `payroll.payslip_details_report` changes the PDF; a
    report on another model is refused with an error.
36. (R66–R72) Today 2026-07-15. (a) Sin decidir: Elena's list is empty with P-M1, her
    payslip pages answer 404, the settings page shows P-I2 with "1". (b) The manager
    chooses Sigue durante un plazo, N = 90, from 2026-07-01, adviser "Abogada laboral
    (ficticia)": Elena sees both payslips on 2026-07-15 and on 2026-09-28, and none on
    2026-09-29 (P-M2 with "28/09/2026"). (c) Then Termina al salir de la empresa from
    2026-07-15: hidden on 2026-07-15. (d) Then Sin límite from 2026-07-16: visible on
    2030-01-01. (e) The history lists the three choices with user, moment and adviser;
    editing or deleting one raises an error; saving a choice without an adviser raises
    an error; choosing Sin decidir is not offered.
37. (R69) Employee "Felipe Ejemplo Núñez", with a portal user and one done payslip, no
    departure date, archived on 2026-07-10, policy `al_terminar`: on 2026-07-11 his
    payslip is hidden; his stored archive date is 2026-07-10. Unarchived: visible again
    (R72).
38. (R64) Email on: confirming Ana's `SLIP/111` sends one email to
    `ana.portal@prueba.example` with subject "Nuevo volante de pago disponible", a link
    to `/my/payslips/<id>` and no "60,000" and no attachment. With email off, none.
39. (R62) As Gerente de nómina, `/my/payslips` lists only `SLIP/141`.
40. (R55) Ana also has an employee record in a second company "Prueba Dos SRL" with a
    done payslip: the list shows the Empresa column with both companies.

### Browser tours

41. (R11, R29, R33, R39; tour) The manager opens the March run, clicks Pagar por banco,
    confirms the order; Aprobadora opens Pagos de nómina, sees the changed-account list
    of test 15, ticks the box and approves; the manager generates the file; Tesorera
    marks it uploaded. All labels in Spanish.
42. (R55, R57; tour) Ana logs into the portal, opens Volantes de pago, opens `SLIP/101`
    and sees the PDF and the Descargar button.
43. (R58, with `l10n_do_payroll` I9) In "Prueba Nómina SRL" with the report set to
    "Volante de pago", Ana's March 2026 PDF from the portal contains "Volante de pago"
    and "52,967.35" and not "4,254.00" (employer SFS).

## Integrations

None. The modules call no outside service. Bank files are uploaded to the bank by a
person (`l10n_do_bank_payment_file` R47); bank answers are typed in by hand (R24, R26).
Email uses the instance's outgoing mail server.

## Implementation steps (issues)

Each step is one issue. Steps in the same "can run with" cell touch different files and
can be done at the same time by different sessions.

| Step | Content                                                                                                                                                                                                                                                             | Requirements               | Tests               | Depends on                                                                | Can run with |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------- | ------------------- | ------------------------------------------------------------------------- | ------------ |
| 1    | `payroll_payment_batch` base: net-pay flag, partner and link, paid; payroll orders and Pagar por banco; split, communication, skips; invariant; supplier-order exclusion; refund, cancel and payment-registration blocks; date warning; run summary; officer access | R1–R19, R21, R22, R27, R42 | 1–6, 10, 11, 18–20  | —                                                                         | 5, 7         |
| 2    | Corrections offset, cancellation answers, held amounts, file records, rejected payments                                                                                                                                                                             | R20, R23–R26               | 7–9, 12–14          | 1                                                                         | 3, 4, 7, 8   |
| 3    | Approval, approver group, changed accounts, fingerprint, snapshots                                                                                                                                                                                                  | R28–R36                    | 15, 16              | 1                                                                         | 2, 7, 8      |
| 4    | Confidentiality: rules, summary fields, menu, threshold, notifications off, payments hidden                                                                                                                                                                         | R37–R41, R43, R44          | 17                  | 1; its approver part after 3                                              | 2, 7, 8      |
| 5    | `l10n_do_bank_payment_file`: a hook for the beneficiary identification of a payment line and of a payment, with no change in behaviour                                                                                                                              | R49 (hook)                 | that module's tests | —                                                                         | 1–4, 7, 8    |
| 6    | `l10n_do_payroll_payment`                                                                                                                                                                                                                                           | R45–R53                    | 21–28               | 1–3, 5; `l10n_do_payroll` I8 (accounts), and I6 for Dominican corrections | 7, 8         |
| 7    | `payroll_portal`: pages, PDF, access, publication, report setting, first view, email                                                                                                                                                                                | R54–R65                    | 29–35, 38–40        | —                                                                         | 1–6          |
| 8    | Former-employee policy                                                                                                                                                                                                                                              | R66–R73                    | 36, 37              | 7                                                                         | 2–6          |
| 9    | Browser tours, readmes, `docs/module-names.md` entries, Spanish translations completed                                                                                                                                                                              | R74, R75                   | 41–43               | 4, 6, 8; `l10n_do_payroll` I9 for test 43                                 | —            |

Steps 1, 5 and 7 can start at once. After step 1, steps 2, 3 and 4 can run in parallel
(3 and 4 both change the payroll order's form view; the second to merge rebases). Step 8
needs only step 7. Step 6 waits for `l10n_do_payroll` I8, which puts `DO_NETO` on
account 21010600.

## Out of scope

- Bank formats other than Banesco's (`l10n_do_bank_payment_file` Q1, Q2); payroll orders
  with a manual method work for every bank without a file.
- Reading bank answer files or statements to find rejected payments.
- Recovering money an employee owes after a correction from another period's pay (R20,
  Q5).
- Payments in cash or by cheque; salary advances; loans.
- Restricting journal items by journal or account (R40).
- Payslip content: the PDF is the chosen report (`l10n_do_payroll` section M for the
  Dominican one).
- Time-off, attendance or any other self-service than payslips in the portal.
- Archiving or keeping portal users of former employees (R73).

## Open questions

Each has the default this spec uses, so implementation can start. They are also in the
PR's questions.

- **Q1. Journal items.** Accountants see net pay per employee in journal items (R40).
  Fully hiding it would need a different posting model (net pay of a run on one line
  without employee, with the per-employee ledger kept in payroll records), which changes
  `l10n_do_payroll` R83, R86 and R103. _Default: accept it, say it on the settings page,
  and make the payment-handler role workable without accounting groups (R41)._
- **Q2. Former employees before a choice.** While the policy is "Sin decidir", former
  employees see nothing (R68). _Default: as written; the state and the count are shown
  to payroll managers._
- **Q3. Total threshold.** The order total is hidden from non-payroll users below 5
  employees (R38). _Default: 5, editable per company._
- **Q4. Four eyes.** The person who confirms cannot approve (R30). _Default: on,
  editable per company._
- **Q5. Money owed after a correction.** CT art. 201 lists allowed deductions and does
  not name the recovery of an overpaid salary (only salary advances). Should a later
  item add a decision for it? _Default: no automatic recovery; the payroll officer uses
  an input (for example `l10n_do_payroll`'s `DO_DESC`) on the employee's advice._
- **Q6. Salary split.** R12's rule for Community's split (fixed amounts first, then
  percentages of the rest) is our design. _Default: as written._
- **Q7. Ley 172-13 text.** The official copy found (on migracion.gob.do) answered HTTP
  403, so the text was read from a copy a bank publishes (S1). _Default: cite it with
  that caveat; the maintainer may supply the Gaceta Oficial text._
- **Q8. Dominican references in a generic module.** The basis texts of R67 cite
  Dominican laws, though `payroll_portal` is not Dominican. _Default: ship them as
  editable data in `payroll_portal` now; move them to a Dominican module if
  `payroll_portal` is offered to OCA._
- **Q9. Licence.** `payroll_payment_batch` and `l10n_do_payroll_payment` are AGPL-3
  (R2). _Default: AGPL-3, as `l10n_do_bank_payment_file`._

## Appendix A. Spanish texts

Placeholders are in `{}`. Amounts in messages shown to payroll users use the company's
number format.

### Labels

- Menu: **Pagos de nómina**. Button and action: **Pagar por banco**. Rule flag: **Neto a
  pagar al empleado**. Group: **Aprobar pagos de nómina**.
- Payslip fields: **Pendiente de pago**, **Retenido**, **Pagado**, **Visto por el
  empleado el**. Run summary: **Pago** — **Pagadas**, **Pagadas en parte**, **En
  órdenes**, **Retenidas**, **Sin pagar**.
- Approval: **Por aprobar**, **Aprobada**, **Rechazada**; **Aprobar**, **Rechazar**,
  **Motivo**; **Cambios de cuenta**; kinds **Primera vez**, **Cuenta distinta**,
  **Cuenta modificada**; **Revisé los cambios de cuenta bancaria**; "antes", "creada por
  {usuario} el {fecha}", "modificada por {usuario} el {fecha}", "confiada por {usuario}
  el {fecha}".
- Cancellation: **¿Se envió el archivo o la orden al banco?** — **No se envió**, **Sí se
  envió**, **No lo sé**; **Nota**.
- Held amounts: **Liberar**, **Confirmar pagado**. Rejection: **Pago rechazado por el
  banco**.
- Total: **Oculto (menos de {n} empleados)**.
- Settings (payments): **Aprobador distinto de quien prepara**, **Mínimo de empleados
  para mostrar el total**, **Datos de contacto del empleado en el archivo del banco** —
  **Ninguno**, **Correo y móvil de trabajo**. Employee: **Aceptó el pago por
  transferencia el**, **Documento de aceptación**.
- Portal: **Volantes de pago**; columns **Número**, **Período**, **Empresa**, **Tipo**
  (**Volante**, **Reverso**), **Pago** (**Pagado**, **Pendiente**); **Descargar**;
  **Reverso de {número}**, **Reversado por {número}**; **Año**.
- Settings (portal), page **Volantes en el portal**: **Publicar el volante** — **Al
  confirmarlo**, **Al pagarlo**; **Formato del volante en el portal**; **Avisar por
  correo**; **Acceso de ex empleados** — **Sin decidir**, **Termina al salir de la
  empresa**, **Sigue durante un plazo**, **Sin límite**; **Días después de la salida**;
  **Desde**; **Asesor (nombre y cargo)**; **Nota**; **Adjunto**; **Historial**.

### Decision DB1

- Question: **¿Cómo consta que el salario puede pagarse por transferencia bancaria?**
- **aceptacion_individual** — "Cada empleado acepta cobrar por transferencia; se anota
  la fecha en su ficha. Base: Convenio 95 de la OIT, art. 5 (el salario se paga
  directamente al trabajador, salvo que la ley, un contrato colectivo o un laudo
  dispongan otra cosa o que el trabajador acepte otro medio); Código de Trabajo, art.
  196."
- **convenio_colectivo** — "Un contrato colectivo o un laudo arbitral dispone el pago
  por transferencia; anote su referencia. Base: Convenio 95 de la OIT, art. 5."

### Former-employee options (basis texts)

- **Termina al salir de la empresa** — "Menos exposición de datos de salario: quien
  guarda datos personales debe impedir accesos no autorizados (Ley 172-13, arts. 5.5 y
  13). El ex empleado puede pedir copias, que deben darse en cinco días hábiles (art.
  10)."
- **Sigue durante un plazo** — "Cubre el tiempo en que aún puede reclamar: las acciones
  laborales prescriben entre uno y tres meses después del fin del contrato y no alcanzan
  derechos nacidos más de un año antes (Código de Trabajo, arts. 701 a 704)."
- **Sin límite** — "Toda persona puede acceder a los datos que se guardan sobre ella, y
  deben guardarse de modo que pueda hacerlo (Ley 172-13, arts. 5.2 d y 10)."

### Messages

- **P-E1** "El neto de la nómina {número} de {empleado} ya está comprometido: quedan
  {disponible} por pagar y las órdenes {órdenes} ya incluyen {en_órdenes}."
- **P-E2** "La nómina {número} está en la orden de pago {orden}. Quítela de la orden o
  cancele la orden antes de reversar o cancelar la nómina."
- **P-E3** "Este neto está en la orden de pago de nómina {orden}. Páguelo desde esa
  orden o quítelo de ella antes de registrar otro pago."
- **P-E4** "Una orden de pago a proveedores no puede incluir netos de nómina. Use «Pagar
  por banco» desde la nómina."
- **P-E5** "No se agregó ninguna nómina a la orden:" followed by one line per payslip:
  "{número} ({empleado}): {motivo}".
- **P-E6** "Esta orden debe aprobarla una persona distinta de quien la confirmó, con el
  permiso «Aprobar pagos de nómina»."
- **P-E7** "Marque «Revisé los cambios de cuenta bancaria» antes de aprobar."
- **P-E8** "La orden no está aprobada, o su aprobación se anuló porque cambiaron sus
  líneas o cuentas. Debe aprobarse antes de generar el archivo."
- **P-E9** "Solo un gerente de nómina puede cancelar una orden de nómina ya cargada en
  el banco."
- **P-E10** "Indique qué pasó con el archivo en el banco antes de cancelar la orden."
- **P-E12** "El empleado {empleado} no tiene contacto de trabajo; no se puede registrar
  a quién se debe su neto."
- **P-W1** "La fecha de ejecución {fecha} no es día laborable (domingo o feriado). El
  Código de Trabajo (art. 196) pide pagar el salario en día de trabajo."
- **P-I1** "Quien tenga acceso a la contabilidad ve el neto de cada empleado en los
  asientos. Para que alguien gestione los pagos sin ver salarios, dele solo «Órdenes de
  pago y de débito: gestionar» y, si aprueba, «Aprobar pagos de nómina», sin permisos de
  contabilidad."
- **P-I2** "Aún no se ha decidido si los ex empleados pueden ver sus volantes. Mientras
  tanto no los ven. Ex empleados con acceso al portal: {n}."
- **P-M1** "Tus volantes de pago no están disponibles en este momento. Consulta con
  Recursos Humanos de {empresa}."
- **P-M2** "Tu acceso a los volantes de pago de {empresa} terminó el {fecha}. Puedes
  pedir copias a Recursos Humanos."
- **P-N1** (email body) "{empresa} publicó tu volante de pago del período {período}.
  Puedes verlo aquí: {enlace}"

Skip reasons (after "{número} ({empleado}): "):

- **P-S1** "no es una nómina confirmada que se pueda pagar (borrador, cancelada o
  reverso)."
- **P-S2** "ya está pagada."
- **P-S3** "ya está en la orden {orden}."
- **P-S4** "{monto} está retenido por la orden {orden}: el archivo pudo llegar al
  banco."
- **P-S5** "el empleado no tiene cuenta bancaria para el salario."
- **P-S6** "la cuenta {cuenta} no está marcada como de confianza para enviar dinero."
- **P-S7** "la cuenta {cuenta} no es del contacto de trabajo del empleado."
- **P-S8** "debe {monto} por la corrección de {número_original}; no se paga ni se
  descuenta automáticamente."
- **P-S9** "no tiene partida de neto a pagar enlazada."
- **P-S10** "su estructura tiene {n} reglas marcadas como neto a pagar."
- **P-S11** "es de otra empresa o de otra moneda que el diario."
- **P-S12** "la cuenta de neto {cuenta} no es conciliable."
- **DO-S1** "no consta que el empleado aceptara cobrar por transferencia (decisión
  DB1)."
- **DO-S2** "la cuenta {cuenta} no tiene tipo de cuenta dominicano (ahorro o
  corriente)."
