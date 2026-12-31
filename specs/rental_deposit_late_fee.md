---
module:
  rental_return, rental_late_fee, rental_deposit, rental_deposit_demo_test,
  l10n_do_ecf_rental
status: ready
spec_session: ededb69d-62ba-47e6-a869-7cce04d8c7b2
date: 2026-12-31
---

# Late returns, late fees and security deposits for rentals

## Purpose

Rental businesses lend equipment against a promise to bring it back on time and in good
condition. Staff need to see what is overdue, remind customers before and after the due
date, charge for late, damaged and lost items, and hold a refundable security deposit
that is returned, in whole or in part, when the rental ends. The accountant needs the
deposit to sit in a liability account until it is earned or returned, and every amount
kept to be backed by a document. In the Dominican Republic the fiscal documents (e-CF)
of `l10n_do_ecf` must keep working.

Users: rental staff (salespeople and warehouse users), a new "charges and deposits
manager" role, accountants, and customers (by email and in the portal).

This spec covers issue #220. It adds four modules of ours and one test-only module on
top of the rental modules ported from OCA (`sale_rental`, `rental_base`,
`rental_pricelist`). It changes none of those three.

"(our design)" marks behaviour that no source prescribes and that this spec chose.
"(legal setting)" marks a question of law or tax that is open to interpretation. The
spec does not answer it: the business chooses at setup (section C).

### What the rental modules do today (read at `eb9efda`)

- `sale_rental` keeps one rental (`sale.rental`) per confirmed "new rental" order line.
  A rental has a start date and an end date (dates, not times), a rented quantity, an
  outgoing move (Rental In → Rental Out) and a return move (Rental Out → Rental In)
  chained to it. `end_date` already includes confirmed extensions. An extension is an
  order line of type "rental extension" for the same quantity, starting the day after
  the current end date. Selling a rented item cancels its return move and moves it from
  Rental Out to Customers. A daily job emails a reminder a set number of days **before**
  the end date (`sale_rental.send_return_reminder`, `sale_rental.reminder_days`).
- `rental_base` adds the rental order type (`sale.order.type.is_rental_type`,
  `sale.order.is_rental_order`), the "Rentals" menu, and a wizard that moves dates.
- `rental_pricelist` adds hourly, daily, weekly and monthly rental services and their
  prices.
- None of them has late fees, deposits, damage or loss handling, or reminders after the
  due date.
- Finding: `sale.rental.state` is computed from the **first** return move only. After a
  partial return with a backorder, the rental shows "Back In" although items are still
  out. This spec does not rely on that state. It computes its own quantities (R12), and
  the defect should be its own issue (question Q3).

### Terms

| Term             | Meaning                                                                                                                                           |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| Rental           | A `sale.rental` record of `sale_rental`.                                                                                                          |
| Due moment       | The date and time when a rental's items must be back: its end date at the company's return cut-off time, in the company's rental time zone (R10). |
| Return moment    | When items actually came back: the `date_done` of the validated return transfer (R11).                                                            |
| Lateness         | Return moment minus due moment, when positive.                                                                                                    |
| Pending quantity | Items delivered and not yet returned, declared lost or sold (R12).                                                                                |
| Charge           | An amount the customer owes for a rental beyond the order: late fee, damage, loss or other. Our `rental.charge` (section B).                      |
| Charge invoice   | A customer invoice made from charges. It is not linked to the order's lines (R25).                                                                |
| Late-fee policy  | The rules that turn lateness into an amount: period, rate, grace, rounding, cap. Our `rental.late.fee.policy` (section D).                        |
| Deposit          | A refundable security amount asked for an order. Our `rental.deposit` (section E).                                                                |
| Deposit account  | A reconcilable current-liability account of the company where deposits received are held (R92).                                                   |
| Settlement       | Closing a deposit: the part applied to the customer's charge invoices or unpaid invoices, and the part returned (R101).                           |
| Legal setting    | A per-company choice of tax or fiscal treatment that the sources leave open. It has no default, and every choice is logged (section C).           |

---

## 1. Modules and order of work

| Step | Module                     | What it does                                                                                                                                                                                                         | `depends`                                          |
| ---- | -------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------- |
| 1    | `rental_return`            | Due moments, the return wizard, partial returns, pending quantities, the overdue list, reminders after the due date, late extensions, damaged and lost items, charges and charge invoices, legal settings (A, B, C). | `rental_base`                                      |
| 2    | `rental_late_fee`          | Late-fee policies by company, category and product; computing the fee; showing it before charging; waivers (D).                                                                                                      | `rental_return`                                    |
| 3    | `rental_deposit`           | Deposit rules, deposit requests, payment by any enabled method, the liability, blocking, receipts, settlement (E).                                                                                                   | `rental_return`, `account_payment`                 |
| 3b   | `rental_deposit_demo_test` | Test-only: the online payment tests of `rental_deposit`, with the demo payment provider (T23).                                                                                                                       | `rental_deposit`, `payment_demo`                   |
| 4    | `l10n_do_ecf_rental`       | Dominican glue: e-CF behaviour of charge invoices and deposit documents, and the 30-day rule on deposit credit notes (F). Installs itself.                                                                           | `l10n_do_ecf`, `rental_late_fee`, `rental_deposit` |

**Order and parallel work.** Step 1 comes first: steps 2 and 3 build on its charges,
return wizard and legal settings. Steps 2 and 3 do not depend on each other and **may be
done at the same time** by two implementers. Step 3b goes with step 3, in the same issue
or right after it. Step 4 needs steps 2 and 3.

Common facts for all of them (our design unless noted):

- Names follow `standards/naming.md`. They use the `rental_` prefix of the OCA modules
  they extend, and the `l10n_do_` prefix for the Dominican glue. OCA's `vertical-rental`
  has no module with these names on any branch from 12.0 to 19.0, and PyPI has no
  `odoo-addon-<name>` package for them (sources file, section 2). None contains "Odoo"
  or equals an Odoo Enterprise app name.
- Licence **AGPL-3**. All of them depend on `rental_base`, which is AGPL-3
  (`standards/licences.md`). Author "open-erp-suite contributors", development status
  Alpha, version `19.0.1.0.0`, a `readme/` folder with DESCRIPTION.md, USAGE.md,
  CONTRIBUTORS.md and CONFIGURE.md, tests in `tests/`, and a `CLEANROOM.md` naming this
  spec.
- No new Python library and no external service. Online payment uses Community's
  `payment` and `account_payment` with whatever providers the company has enabled.
- `docs/module-names.md` needs one line per module. Spec sessions may not write it, so
  each implementation PR adds its own line.

## 2. Rules for all modules

- **R1. No change to the ported modules or to Community.** No file of `sale_rental`,
  `rental_base`, `rental_pricelist` or Community is changed or copied. All behaviour
  comes from inheritance.
- **R2. No effect on ordinary sales.** An order without rental lines (no line with
  `rental_type` set) gets no deposit, no charge, no block and no reminder, and shows
  none of the new fields. With all modules installed, the tests of `sale_rental`,
  `rental_base`, `rental_pricelist`, `sale`, `sale_stock` and `account_payment` still
  pass. Community's down-payment flow (the "create invoice" wizard with a down payment,
  and the deposit invoice that online payment makes for a partly paid order) is
  unchanged: our deposits are never down payments (R96). (T18)
- **R3. No change to the order's figures.** Charges and deposits never add, change or
  remove order lines. They never change the order's `amount_untaxed`, `amount_tax`,
  `amount_total`, `invoice_status`, `amount_to_invoice` or `invoice_ids`. (T12, T17)
- **R4. Multi-company.** Every new record has a company: the order's company for
  rentals, charges and deposits, and a required company for policies, reminder steps and
  legal choices. Record rules limit each one to the user's allowed companies
  (`company_id in company_ids`). Many2one fields use `check_company`. Company-specific
  settings on products and categories are company-dependent fields (R67, R86), so a
  product shared by two companies can have different rules in each. (T25)
- **R5. Rights.** A new group `rental_return.group_rental_charge_manager`, "Alquiler:
  gestor de cargos y depósitos", implies `sales_team.group_sale_salesman`. On install it
  is given to `base.user_admin` only.

  | Action                                                                                                | Who                                                                                       |
  | ----------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
  | See rentals, the overdue list, charges and deposits of orders they can read                           | Salespeople (`sales_team.group_sale_salesman`) and stock users (`stock.group_stock_user`) |
  | Record a return, damage or loss; create a draft charge                                                | Salespeople and stock users                                                               |
  | Confirm, waive or reduce a charge; edit policies and reminder steps; stop reminders                   | Charges and deposits managers                                                             |
  | Make a charge invoice                                                                                 | Charges and deposits managers who also have `account.group_account_invoice`               |
  | Register a deposit received                                                                           | Users with `account.group_account_invoice`                                                |
  | Change a deposit's amount after confirmation; exempt an order or partner; hand over without a deposit | Charges and deposits managers                                                             |
  | Settle a deposit (apply, refund)                                                                      | Charges and deposits managers who also have `account.group_account_invoice`               |
  | Choose a legal setting                                                                                | `account.group_account_manager`                                                           |
  | See their own deposits, receipts and settlements, and pay a deposit online                            | The customer, in the portal and by the emailed link                                       |

  A forbidden action raises `AccessError`, or is hidden in the form. (T26)

- **R6. Spanish.** Every new user-visible string (fields, selections, menus, buttons,
  messages, mail templates, reports) is ours, translatable, and has a Spanish (`es`)
  translation in each module's `i18n/es.po`. The main terms are in section G. A test
  checks that `es.po` translates every term of the module's `.pot`, as other modules
  here do. Messages quoted in this spec are the Spanish texts. The source (English)
  strings are the implementer's own wording. (T27)
- **R7. Times.** Every computation uses timezone-aware datetimes in UTC and converts
  through the company's rental time zone (R10). Tests freeze the clock (`freezegun`, as
  Community tests do) and never depend on the server's zone.
- **R8. Money.** Policy and product amounts are in the company's currency. They are
  converted to the order's currency with `res.currency._convert` at the date of the
  computation (the charge's date, or the order's date for a deposit), and rounded to the
  order's currency, half up.

---

## A. Returns, overdue rentals and reminders (`rental_return`)

- **R10. Due moment.** Company settings (section "Alquileres" of the settings) add:
  - **return cut-off time** (`rental_return_cutoff`, a float in hours, from 0 to 23.99,
    default 18.0);
  - **rental time zone** (`rental_tz`, a selection of tz names). It defaults to the
    company partner's `tz`, else `UTC`.

  A rental's due moment is its `end_date` (which includes confirmed extensions) at the
  cut-off time, in that zone, stored in UTC. Example: end date 2027-03-03, cut-off
  18:00, zone America/Santo_Domingo (UTC−4) → 2027-03-03 22:00:00 UTC. A rental without
  an end date has no due moment and is never overdue. The due moment is recomputed when
  the end date, the cut-off or the zone changes (our design). (T1)

- **R11. Return moment.** Returns are the done moves of the rented product whose
  `move_orig_ids` include the rental's outgoing move, going to the warehouse's Rental In
  location. Each return transfer validated is one **return event**, with its quantity
  and its moment = the transfer's `date_done`. Returns may be recorded in two ways:
  - with our return wizard (R14);
  - by validating the return transfer in Inventory, as before. Its validation time is
    then the return moment, and the user may correct it on the transfer (`date_done`)
    while no charge of that event is confirmed (R23). The draft late-fee charge of the
    event is then recomputed (R79). Once a charge of the event is confirmed, changing
    `date_done` is refused with "La devolución ya tiene cargos confirmados: no se puede
    cambiar su fecha."

  Both ways give the same result. Community splits a partly validated move and keeps
  `move_orig_ids` on the backorder's move, so partial returns are found the same way
  (Community `stock.move._prepare_move_split_vals`).

- **R12. Quantities.** Each rental gets these stored, computed fields, in the rented
  product's unit:
  - **delivered**: done quantity of its outgoing moves;
  - **returned**: done quantity of its return moves (R11);
  - **lost**: quantity declared lost (R20);
  - **sold**: quantity sold by `sale_rental`'s "sell rented product" flow (done or
    confirmed sell moves);
  - **pending** = delivered − returned − lost − sold, never below 0.

  It also gets a **return status**: "Sin entregar" (nothing delivered), "Fuera" (pending
  = delivered), "Devuelto en parte" (0 < pending < delivered), "Devuelto" (pending 0 and
  lost 0), "Cerrado con pérdida" (pending 0 and lost > 0), and "Cancelado" when the
  rental's state is cancelled. This status does not use `sale.rental.state` (see Q3).

- **R13. Overdue.** A rental is **overdue** when its pending quantity is above 0 and now
  is after its due moment. It shows the **time late** (now − due moment) in hours and in
  days (hours / 24, one decimal). Grace periods (R70) concern fees only: a rental is
  overdue from its due moment. `is_overdue` is searchable, so lists can filter on it.
  (T2)
- **R14. Return wizard.** The rental form, the order form (for rental orders) and the
  overdue list have a button "Registrar devolución". It opens a wizard with:
  - **return moment** (default now, in the user's zone). It may not be in the future or
    before the outgoing delivery's `date_done`;
  - one line per rental of the order with pending > 0: product, delivered, pending,
    **returned in good condition**, **returned damaged**, **lost**, and a note;
  - for each line where the late-fee module is installed, the **estimated late fee** for
    the quantities being returned or declared lost at that moment (R76). It updates when
    the moment or the quantities change;
  - for damaged quantities: a **damage amount** (required, ≥ 0) and a **reason**
    (required text);
  - for lost quantities: a **loss amount**, which defaults to the product's replacement
    value (R21) × quantity, and a reason, required when the amount differs from that
    default.

  The sum of good, damaged and lost on a line may not exceed pending. On confirmation,
  in one transaction:
  1. the good and damaged quantities are set as done on the rental's open return
     transfer(s), oldest first, and the transfer is validated with a backorder for the
     rest (Community's backorder flow, without asking). Its `date_done` is set to the
     return moment;
  2. lost quantities are handled by R20;
  3. damaged quantities create a damage charge (R22);
  4. the late-fee module, when installed, creates late-fee charges (R75);
  5. one message is posted on the order listing what was returned, damaged and lost, the
     moment, and the charges created.

  Products tracked by lot or serial number are not handled by the wizard: for them the
  button opens the return transfer, and the user validates it in Inventory (R11). Damage
  and loss are then recorded with the button "Registrar daño o pérdida", which opens the
  same wizard without the "returned" columns (our design; see Out of scope). (T3–T7,
  T15, T16)

- **R15. Overdue list.** A menu "Alquileres › Devoluciones › Devoluciones atrasadas"
  opens a list of overdue rentals (R13), oldest due moment first: customer, order,
  product, pending, due moment, time late (hours and days), estimated late fee to date
  (R76, when installed), deposit held for the order (R110, when installed), last
  reminder sent, and salesperson. Filters: "Atrasadas" (default), "Vencen hoy" (due
  moment today in the rental zone, not yet late), "Vencen en 3 días", "Devueltas en
  parte". Group by customer and by salesperson. The same menu has "Todas las
  devoluciones pendientes" (pending > 0). (T2)
- **R16. Reminders after the due date.** Each company has **reminder steps**
  (`rental.reminder.step`): days after the due date (integer ≥ 1, unique per company),
  an email template, active, and "crear actividad para el vendedor" (boolean). On
  install, each company gets three active steps, at 1, 3 and 7 days, all with the
  template "Aviso de devolución atrasada", and the activity on for the 7-day step (our
  design; Q6). A daily job (`ir.cron`, "Alquileres: avisos de devolución atrasada") does
  this for each overdue rental whose reminders are not stopped:
  - days late = (today in the rental zone) − end date, in calendar days;
  - take the active steps with days ≤ days late that have not been sent for this rental
    and this due moment. If there are any, send **only the one with the most days**, and
    mark it and every smaller step as done. A job that did not run for a while therefore
    sends one email, not a burst (our design);
  - the email goes to the order's customer (`partner_id`) in their language, and is
    logged in the order's chatter. Each send is recorded (`rental.reminder.log`: rental,
    step, due moment, date, mail message);
  - when the step asks for it, a "To Do" activity "Devolución atrasada" is created for
    the order's salesperson, due today.

  **Rentals already overdue at installation get no email** (our design): the module
  records its installation time, and the job skips every rental whose due moment is
  before it, until that due moment changes. Those rentals still show in the overdue
  list, and a user can send a reminder by hand from the rental. The acceptance test: a
  rental due the day before installation gets no email from the job, and one due the day
  after gets its first reminder. (T14)

  When the due moment changes (an extension, R18), steps already sent do not count for
  the new due moment. A manager may tick "No enviar avisos" on a rental (for example in
  a dispute). The job skips it, and the change is logged in the order's chatter. (T14)

- **R17. Reminders before the due date.** They stay those of `sale_rental` (R1), with
  its settings and template. This module does not send its own before-due reminders. Its
  settings section shows `sale_rental`'s two settings next to the after-due steps (our
  design).
- **R18. Extensions agreed after the due date.** The rental form gets a button "Extender
  alquiler". It opens a new quotation for the order's customer, of the rental order
  type, with one "rental extension" line for the rental (`extension_rental_id`), the
  same rental service and quantity, start date = current end date + 1 day (as
  `sale_rental` requires), and an end date the user chooses. When that start date is
  before today, the quotation shows the banner "Esta extensión cubre días ya
  transcurridos: el tiempo de retraso hasta la nueva fecha de fin se factura como
  alquiler y no como cargo por retraso." (our design). Once the extension is confirmed,
  `sale_rental` moves the rental's end date and return move. The due moment follows
  (R10), the rental leaves the overdue list if the new due moment is in the future, and
  reminders restart from the new due moment (R16). Draft late-fee charges of the rental
  are recomputed (R79). (T13)
- **R19. Damaged items.** Damaged quantities are returned like good ones (R14 step 1)
  and create a damage charge (R22). When the warehouse has a **damaged-items location**
  (new optional field `rental_damaged_location_id` on `stock.warehouse`, an internal
  location of the same company), an internal transfer of the damaged quantity from
  Rental In to that location is created and validated at once, so damaged items cannot
  be rented out again by mistake (our design). (T15)
- **R20. Lost items.** Declaring a quantity lost (R14, or "Registrar daño o pérdida"):
  1. reduces the rental's open return move(s) by that quantity. A move whose quantity
     reaches 0 is cancelled; otherwise it is split and the lost part is cancelled;
  2. moves the lost quantity out of Rental Out, depending on the legal setting
     "pérdidas" (R31):
     - `compensation`: a scrap (`stock.scrap`) from Rental Out, validated, with origin
       the order's name;
     - `sale_of_goods`: a done move from Rental Out to the customers location, like
       `sale_rental`'s sale of a rented item, with origin the order's name;
  3. creates a loss charge (R22);
  4. records the moment of the declaration. Late fees for lost items run until that
     moment (R75). (T16)
- **R21. Replacement value.** Products get a **replacement value**
  (`rental_replacement_value`, monetary in the company's currency, company-dependent,
  default 0). It is the default loss amount (R14) and a possible deposit base (R86). It
  is shown on the product form's rental section.

## B. Charges and charge invoices (`rental_return`)

- **R22. Charges.** A charge (`rental.charge`, "Cargo de alquiler") has: company,
  rental, order (the rental's start order), customer (the order's `partner_invoice_id`),
  currency (the order's), **kind** ("Retraso", "Daño", "Pérdida", "Otro"), quantity of
  items concerned, description, **computed amount**, **amount** (what will be invoiced),
  **state** ("Por revisar", "Confirmado", "Facturado", "Condonado"), the return event or
  declaration that created it, the details of the computation (text, R74), the tax
  treatment it was created under (R32), and the invoice line. Charges are created only
  by the wizards of R14 and R20, by the late-fee module, or by hand ("Otro") by a
  salesperson or stock user, always in state "Por revisar". A computed amount of 0
  creates no charge.
- **R23. Review.** A charge "Por revisar" shows its details and can be edited (amount,
  description) by a manager. Managers confirm it ("Confirmar"). The company setting
  "Confirmar automáticamente los cargos por retraso" (default off) confirms late-fee
  charges as soon as they are created. Damage, loss and other charges always wait for a
  manager (our design). Only managers may delete a charge, and only while it is "Por
  revisar".
- **R24. Waiver.** A manager may waive a charge in state "Por revisar" or "Confirmado"
  ("Condonar"). This opens a wizard with a **reason category** ("Extensión acordada",
  "Gesto comercial", "Error o responsabilidad nuestra", "Otro") and a **reason** text
  (at least 10 characters). The wizard has two modes:
  - full waiver: the state becomes "Condonado" and the amount 0;
  - reduction: a new amount, at least 0 and below the current amount; the state stays.

  Either way, the charge keeps the original amount, the category, the text, the user and
  the time, and the order's chatter gets one line: "Cargo %(kind)s de %(order)s
  condonado por %(user)s: %(old)s → %(new)s. Motivo: %(reason)s". A charge already
  invoiced cannot be waived: the invoice is credited with Community's credit note
  instead (R27). (T11)

- **R25. Charge invoice.** "Facturar cargos", from a charge, from the order's "Cargos"
  button, or from a list of selected charges, makes **draft** customer invoices from the
  confirmed charges with an amount above 0. It makes one invoice per order. Each invoice
  has:
  - customer: the order's `partner_invoice_id`; company and currency: the order's;
  - journal: the company's default sales journal; payment terms and fiscal position: the
    order's;
  - `invoice_origin`: the order's name; `ref`: "Cargos de alquiler <order>";
  - one line per charge: the product of R26, quantity 1, unit price = the charge's
    amount, taxes per R32 mapped by the fiscal position, and as label the charge's
    description (R74 gives the late-fee label).

  The lines are **not** linked to order lines (no `sale_line_ids`), so the order's
  figures do not change (R3). The charges point to their invoice lines. Each charge's
  state becomes "Facturado" when its invoice is posted. It goes back to "Confirmado" if
  the invoice is deleted or cancelled before being posted again. Posting and sending the
  invoice is left to the user (our design). The order gets a "Cargos" button (count and
  total), and the invoice a button back to its order. (T12)

- **R26. Charge products.** Company settings name one product per kind: "Producto para
  cargos por retraso", "… por daños", "… por pérdida", "… otros". They must be services,
  sellable, of the company or shared. On install, the module creates for each company
  four service products: "Cargo por devolución tardía", "Cargo por daños en alquiler",
  "Cargo por pérdida de artículo alquilado" and "Otro cargo de alquiler", with no taxes
  and no account (Community's defaults). The business adds its accounts and taxes (our
  design). For a loss under `sale_of_goods` (R31), the invoice line uses the **rented
  product** itself instead.
- **R27. Credits.** A posted charge invoice is corrected with Community's credit note.
  The charge stays "Facturado", and the credit note shows the charge it reverses
  (through its reversed entry). There is no special flow (our design).

## C. Legal settings (`rental_return`)

- **R30. No silent choice.** The questions in R31 are open to interpretation in the
  sources read for this spec. Each is a company setting with **no default**. While a
  setting is empty, every action that needs it is refused with: "Falta elegir
  «%(setting)s» en los ajustes de alquiler de %(company)s. Solo un administrador
  contable puede elegirlo." The settings form shows each choice with its options, a
  neutral one-line explanation and the sources of each option (the table in R31, in
  Spanish), and "Elegido por %(user)s el %(date)s". (T24)
- **R31. The settings.**

  | Setting (Spanish label)                    | Needed by                               | Options                                                                                                                                                                                                                                                                                | Sources of each option                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
  | ------------------------------------------ | --------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | **L1. Depósitos de garantía al cobrarlos** | requesting or registering a deposit (E) | `guarantee` — a refundable guarantee: a liability, no fiscal document when it is received, a non-fiscal deposit receipt (R98). `fiscal_document` — a collection linked to the rental: a customer invoice for the deposit when it is requested, its lines on the deposit account (R97). | `guarantee`: IAS 32 (an obligation to deliver cash is a financial liability) and IFRS 9 (recognised when the entity becomes party to the contract); a refundable deposit is not consideration under IFRS 15 until it is kept. `fiscal_document`: Reglamento 293-11 Art. 7, as cited by DGII (2026): the ITBIS obligation arises at invoicing, at partial or full collection, or at the service, whichever is first, so a collection must be backed by a fiscal document. |
  | **L2. Cargos por retraso**                 | creating a late-fee charge (D)          | `additional_rent` — the price of the extra time: the taxes of the rental service of the late line. `compensation` — a penalty for late return (compensation for damages), not the price of a service: the company's compensation tax (L5).                                             | `additional_rent`: Código Tributario (Ley 11-92) Título III, ITBIS on services, and Reglamento 293-11 Art. 7 (DGII 2026). `compensation`: Código Civil, penalty clause as compensation for the damage of non-performance (Arts. 1226 and 1229; not verified against an official text, Q10).                                                                                                                                                                              |
  | **L3. Cargos por daños**                   | creating a damage charge (R22)          | `service` — the taxes of the damage charge product. `compensation` — compensation for damage: the compensation tax (L5).                                                                                                                                                               | `service`: Ley 11-92 Título III (taxable services). `compensation`: Código Civil (liability for damage to a thing lent or rented; Q10).                                                                                                                                                                                                                                                                                                                                  |
  | **L4. Pérdidas**                           | declaring a loss (R20)                  | `sale_of_goods` — the customer keeps the item: a sale of the rented product, its own taxes, stock to Customers. `compensation` — compensation for the lost item: the loss charge product with the compensation tax (L5), stock scrapped.                                               | `sale_of_goods`: Ley 11-92 Título III (ITBIS on the transfer of goods); `sale_rental` already sells rented items this way. `compensation`: Código Civil (Q10).                                                                                                                                                                                                                                                                                                           |
  | **L5. Impuesto para indemnizaciones**      | L2, L3 or L4 = `compensation`           | A sale tax of the company, or "ninguno" (explicitly chosen, not left empty).                                                                                                                                                                                                           | The business's choice of the tax line that represents an amount outside the tax's scope. In the Dominican Republic, a line without ITBIS is written as exempt in the e-CF (`l10n_do_ecf` R30).                                                                                                                                                                                                                                                                           |

  The options are listed in neutral order. The explanations state facts, such as "con
  esta opción se emite un comprobante fiscal al solicitar el depósito", and recommend
  nothing.

- **R32. Snapshot.** Each charge and each deposit stores the value of the settings it
  was created under. A later change of a setting does not change existing records.
- **R33. Log.** Each choice creates a log entry (`rental.legal.choice`): company,
  setting, value (and the tax, for L5), chosen by (user), chosen at (datetime), and the
  sources text shown at the time. Changing a setting adds a new entry and keeps the old
  one. The log is read-only, shown under the settings ("Historial de decisiones") to
  `account.group_account_manager`, and never deleted (unlink refused). (T24)
- **R34. Clear rules built in and editable.** Where the sources give a clear rule, it is
  built in as an editable default:
  - Ley 358-05 Art. 83 (contracts of adhesion in Spanish, clear and expressly accepted):
    the printed quotation and order of a rental order carry a "Condiciones de
    devolución, retraso y depósito" block. Its text comes from an editable company
    field, prefilled with our Spanish text, and placeholders are filled in: due cut-off
    time, late-fee policies of the order's products (R78), deposit amount and when it is
    due (R88). The customer's signature or acceptance stays Community's
    (`require_signature`).
  - Ley 358-05 Art. 105 d) 4 (not giving a deposit receipt when required or asked for in
    writing is an infraction): a deposit receipt is issued for every deposit payment
    received (R98), and is sent by email by default (an editable setting).
  - Reglamento 293-11 Arts. 8 and 28 (credit notes after 30 days return the price
    without ITBIS) are applied by `l10n_do_ecf` (its R123, R124). Section F adds the
    deposit side (R124 here).

## D. Late fees (`rental_late_fee`)

- **R65. Policies.** A late-fee policy (`rental.late.fee.policy`, "Política de cargos
  por retraso") has a name, a company (required), active, and:

  | Field (Spanish)      | Values                                                                                                                                             | Default     |
  | -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ----------- |
  | Periodo              | `hour` (por hora), `day` (por día), `month` (por mes)                                                                                              | `day`       |
  | Tarifa               | amount per period per item, in the company's currency, > 0                                                                                         | —           |
  | Tolerancia (horas)   | grace, ≥ 0, two decimals                                                                                                                           | 0           |
  | Uso de la tolerancia | `tolerance` (if lateness is within the grace, no fee; otherwise the whole lateness counts), `deducted` (the grace is subtracted from the lateness) | `tolerance` |
  | Redondeo             | `started` (each started period counts in full), `exact` (fraction of periods, two decimals, half up; not allowed with `month`)                     | `started`   |
  | Tope                 | `none`, `amount` (maximum per item, company currency), `percent_rental` (maximum per item = % of the rental amount per item, R72)                  | `none`      |
  | Valor del tope       | amount or percent (> 0, percent ≤ 1000) when the cap is not `none`                                                                                 | —           |
  | Producto del cargo   | optional service product; empty = the company's late-fee product (R26)                                                                             | empty       |

  A constraint refuses `exact` with `month`, and a cap value missing or ≤ 0 when the cap
  is not `none`.

- **R66. Where a policy applies (company default).** Company settings: "Política de
  cargos por retraso por defecto" (optional).
- **R67. Policy by product and by category.** Product templates and product categories
  get "Política de cargos por retraso" (company-dependent many2one, R4). For a rental,
  the policy is the first found among:
  1. the **rented product**'s template (the stocked item, `rented_product_id`);
  2. its category, then each parent category, nearest first;
  3. the company default;
  4. none, which means no late fee.

  The rented product is used rather than the rental service, because `rental_pricelist`
  gives one item several services (hour, day, month) (our design). The rental form and
  the return wizard show which policy applies and where it came from ("del producto",
  "de la categoría Equipos", "de la compañía"). (T9)

- **R70. Lateness.** For a return event or a loss declaration at moment _t_ on a rental
  with due moment _d_: lateness _L_ = _t_ − _d_, in seconds. If _L_ ≤ 0, there is no
  fee. With grace _g_:
  - `tolerance`: if _L_ ≤ _g_, no fee; otherwise the counted lateness is _L_, from _d_;
  - `deducted`: the counted lateness is _L_ − _g_, from _d_ + _g_. If it is ≤ 0, no fee.
- **R71. Periods.** The number of periods _n_ for the counted lateness _C_, which starts
  at _s_:
  - `hour`: _C_ / 3600 s; `day`: _C_ / 86400 s. Days are 24-hour periods from _s_, not
    calendar days (our design);
  - `started`: _n_ = the ceiling of that ratio; `exact`: _n_ = the ratio rounded to two
    decimals, half up;
  - `month`: _n_ = the smallest integer ≥ 1 such that _s_ + _n_ months ≥ _t_. Months are
    added to _s_ in the rental zone with `relativedelta` (2027-01-31 18:00 + 1 month =
    2027-02-28 18:00; + 2 months = 2027-03-31 18:00), always from _s_, not chained.
- **R72. Amount.** Fee per item = _n_ × rate. Cap per item:
  - `amount`: the cap value;
  - `percent_rental`: cap value % × the **rental amount per item** = (the untaxed
    subtotal of the rental's start line + the untaxed subtotals of its confirmed
    extension lines) / the rental quantity.

  Fee per item = min(fee, cap). Each item belongs to exactly one return event or loss
  declaration, so the cap bounds what any one item pays (our design). Charge amount =
  fee per item × quantity of that event, converted and rounded per R8. (T4–T8)

- **R73. Quantities and events.** Each return event (R11) and each loss declaration
  (R20) is computed separately for its own quantity and moment. Items sold through
  `sale_rental` while late are charged until the confirmation (`date_order`) of the
  order that sells them, as one event (our design). (T5, T16)
- **R74. Charge details and label.** A late-fee charge stores and shows: policy, where
  it came from (R67), due moment, return moment, lateness (hours and minutes), grace and
  its use, number of periods, rate, items, cap per item and whether it applied, and the
  amount. Its description, used as the invoice line label, is: "Cargo por devolución
  tardía — %(product)s: %(qty)s unidad(es), %(periods)s %(unit)s de retraso (vencía
  %(due)s, devuelto %(returned)s)". Dates are shown in the rental zone as
  `dd/mm/aaaa HH:MM`, and units are "hora(s)", "día(s)" or "mes(es)". (T4)
- **R75. When charges are created.** The return wizard (R14) and returns validated in
  Inventory (R11), the loss declaration (R20), and the confirmation of a sale of a late
  rented item (R73) each create **one late-fee charge** per rental and event, in state
  "Por revisar" (or "Confirmado" under R23's setting). Nothing is charged while items
  are still out (our design; see Out of scope). Creating a late-fee charge needs the
  legal setting L2 (R30). Its taxes then follow L2: the rental service's taxes (the
  rental's start line product) for `additional_rent`, and L5 for `compensation`.
- **R76. Shown before it is charged.** The estimate uses the same rules as R70–R72, with
  "now" (or the wizard's moment) as _t_ and the pending quantity, and minus nothing
  already charged. It is shown:
  - in the return wizard for the quantities on the line (R14), before confirming;
  - on the rental form and in the overdue list as "Cargo estimado a la fecha" (all
    pending items, now);
  - in after-due reminders, when the company setting "Mostrar el cargo estimado en los
    avisos" is on (default off, our design).

  The estimate is not stored (a non-stored computed field). (T10)

- **R77. Waiver.** Late-fee charges are waived or reduced with R24. In addition, the
  return wizard has a manager-only checkbox "No cobrar retraso en esta devolución" with
  a required reason. The charge is then created already "Condonado", with its computed
  amount kept, so the waiver is visible and logged (our design). (T11)
- **R78. Terms on documents.** The block of R34 lists, for each rented product of the
  order with a policy: "%(product)s: %(rate)s por %(unit)s y unidad a partir de
  %(due_time)s del día de fin%(grace)s%(cap)s", where `grace` reads ", con %(g)s hora(s)
  de tolerancia" and `cap` reads ", hasta un máximo de %(cap)s por unidad" when they are
  set.
- **R79. Recompute.** When a rental's due moment changes (an extension, R18, or the
  "Update Times" wizard of `rental_base`), or a return event's moment is corrected
  (R11), its late-fee charges still "Por revisar" are recomputed with the new moments. A
  charge whose new amount is 0 is deleted. Charges "Confirmado" or "Facturado" are left
  alone, and a warning on the order lists them. (T13)

## E. Deposits (`rental_deposit`)

- **R85. What has a deposit.** Only rental orders (`is_rental_order`) with at least one
  "new rental" line. Extension orders and ordinary orders have none (R2).
- **R86. Deposit rules by product.** Product templates get company-dependent fields (R4)
  in their rental section:
  - "Depósito": `none` (default), `fixed` (amount per item), `percent_rental` (% of the
    line's untaxed subtotal), `percent_value` (% of the replacement value (R21) per
    item);
  - "Valor del depósito": an amount or a percent (> 0, percent ≤ 1000).

  The rule of the **rented product** applies to each new-rental line, with the line's
  rental quantity.

- **R87. Deposit mode of the order.** A rental order has a "Modo de depósito":
  - `products` (default): the sum over the new-rental lines of R86;
  - `fixed`: an amount for the whole order ("Importe del depósito");
  - `percent`: a percent of the untaxed subtotal of the order's new-rental lines (other
    lines are not counted);
  - `none`: no deposit. Only a manager may choose it, with a reason (logged in the
    chatter).

  The company setting "Modo de depósito por defecto" gives the default (`products`).
  Partners get "Sin depósito" (manager-only, with a reason). For their orders the mode
  defaults to `none` with that reason. The **required deposit** is computed in the
  order's currency (R8), is shown on the form and in the portal as "Depósito de
  garantía" next to, **not inside**, the totals, and is recomputed while the order is a
  quotation. (T17)

- **R88. When it is due.** Company setting "Cobro del depósito" (default
  `before_pickup`), which an order can override:
  - `before_confirmation`: the order cannot be confirmed until the deposit is received
    in full (R93);
  - `before_pickup` (default): delivery transfers of the order's rentals cannot be
    validated until it is received in full;
  - `no_block`: only a warning banner ("Depósito pendiente de cobro: %(amount)s").

  A block is refused with: "El depósito de garantía del pedido %(order)s no se ha
  cobrado por completo (pendiente: %(amount)s). Regístrelo o pida a un gestor que
  autorice la entrega sin depósito." A manager can lift the block once per order with
  "Autorizar sin depósito" and a required reason. The user, time and reason are logged
  in the chatter, and the deposit stays requested. (T19)

- **R89. The deposit record.** A deposit (`rental.deposit`, "Depósito de garantía") has:
  number (sequence `DEP/%(year)s/`, per company), company, order, customer (the order's
  invoice partner's commercial entity), currency, **required**, **received** (sum of the
  linked inbound payments, or the paid part of the deposit invoice under L1
  `fiscal_document`), **outstanding** = max(required − received, 0), **applied**,
  **refunded**, **held** = received − applied − refunded, the L1 snapshot (R32), and a
  state: "Borrador" (quotation), "Solicitado", "Cobrado en parte", "Cobrado",
  "Liquidado", "Cancelado". One deposit per order. It is created when the order is
  confirmed, or when the quotation is sent or "Solicitar depósito" is pressed under
  `before_confirmation`. Its required amount follows the order (R87) until the deposit
  is "Liquidado". Changes after confirmation (lines added or removed) update it. If it
  rises above what was received, the deposit is outstanding again and R88 blocks the
  next delivery only.
- **R90. Request.** When a deposit becomes "Solicitado", and if the company setting
  "Enviar la solicitud de depósito" (default on) is set, an email "Solicitud de depósito
  de garantía — %(order)s" goes to the customer. It holds the amount, the due rule
  (R88), the conditions (R34) and a payment link (R94). A PDF "Solicitud de depósito de
  garantía" can be printed.
- **R91. Payment by staff.** "Registrar depósito" (needs
  `account.group_account_invoice`) opens a wizard: journal (bank or cash journals of the
  company), payment method line, amount (default: outstanding; more is allowed, with the
  warning "El importe supera el depósito requerido"), date, memo (default "Depósito
  %(deposit)s — %(order)s"). It creates and posts an inbound customer `account.payment`:
  partner = the deposit's customer, destination account = the deposit account (R92),
  linked to the deposit (`rental_deposit_id`). Any payment method the journal offers can
  be used (cash, cheque, transfer, card terminal). Under L1 `fiscal_document`, the
  wizard instead registers the payment of the deposit invoice (Community's "Register
  Payment", R97). (T20)
- **R92. The deposit account.** Company setting "Cuenta de depósitos de clientes"
  (required before the first deposit): an account of the company with type "current
  liability" (`liability_current`) and `reconcile` on. The settings form offers "Crear
  cuenta", which asks for a code and creates "Depósitos de clientes en garantía" with
  that type and reconciliation (our design: charts differ, so no code is guessed). Every
  journal item on this account made by this module carries the customer as partner and
  the deposit (`rental_deposit_id` on `account.move.line`).
- **R93. Before-confirmation mode.** Under `before_confirmation`, `action_confirm` of a
  rental order with an outstanding deposit is refused with R88's message, unless a
  manager lifted the block. Paying the deposit online does **not** confirm the order
  (our design: confirmation stays a separate decision).
- **R94. Online payment by any enabled method.** The deposit has a payment link, made
  with Community's `payment.link.wizard` (the deposit gives
  `_get_default_payment_link_values`: amount = outstanding, `amount_max` = outstanding,
  currency, customer). The link opens Community's `/payment/pay` page with a
  `rental_deposit_id` parameter and the deposit's access token, and offers every
  provider and saved payment method enabled for the company and the amount. The customer
  portal's order page shows a "Depósito de garantía" block with the state, the amounts,
  a "Pagar depósito" button while outstanding, and the receipts and settlement (R98,
  R105). The transaction (`payment.transaction`) gets `rental_deposit_id` and its
  reference starts with the deposit's number.
- **R95. When the online payment is done.** For a done transaction with a deposit, the
  payment Community creates (`_create_payment`) gets the deposit account as destination
  (R92) and the deposit link. The customer, amount, journal and provider stay
  Community's. Under L1 `fiscal_document` the transaction is linked to the deposit
  invoice (`invoice_ids`) instead, and Community reconciles it. (T23)
- **R96. Never a down payment.** A deposit transaction is **never** linked to the order
  (`sale_order_ids` stays empty), so Community neither confirms the order nor makes a
  down-payment invoice from it (`_check_amount_and_confirm_order`,
  `_invoice_sale_orders`). A deposit invoice (R97) has no line linked to an order line
  and no `is_downpayment` line, so the order's later invoice deducts nothing (R2). (T18,
  T23)
- **R97. L1 = `fiscal_document`.** When the deposit is requested, a draft customer
  invoice is made: customer and currency of the deposit, the company's sales journal,
  `invoice_origin` = order, `ref` = the deposit's number. It has one line: the company's
  "Producto para depósitos" (a service, created on install as "Depósito de garantía"
  with no tax), quantity 1, its taxes mapped by the order's fiscal position, and
  **account = the deposit account** (forced on the line, so the amount is a liability,
  not income). When the line has taxes, the unit price is set so that the invoice total
  equals the required deposit (the taxes are computed as included). The invoice is
  posted when the deposit is requested (our design: a fiscal document must exist when
  the deposit is collected, which is the reason for choosing this option).
  Required-amount changes (R89) are made by a second invoice for an increase, or by a
  credit note for a decrease. (T22)
- **R98. Receipt.** Each payment received for a deposit (staff or online) issues a
  **deposit receipt**: a PDF "Recibo de depósito en garantía" numbered from the
  deposit's sequence (`DEP/2027/00001-1`, `-2` …). It shows company, customer, order,
  items rented, amount received, method, date, the total held, and the conditions of
  return. Under L1 `guarantee` it also says "Este recibo no es un comprobante fiscal."
  The receipt is attached to the deposit and, if the setting "Enviar el recibo de
  depósito" (default on, R34) is set, emailed to the customer. (T20)
- **R99. Accounting under `guarantee`.** Receiving: Dr the payment's outstanding or
  liquidity account / Cr the deposit account (partner = customer). Nothing goes to
  income, and no tax is computed. (T20)
- **R100. Settlement: when.** "Liquidar depósito" is available to managers with
  `account.group_account_invoice` when the deposit holds an amount (> 0) and either
  every rental of the order has pending 0, or the order is cancelled. Before that, it is
  refused with "Aún hay artículos pendientes de devolución en %(order)s." If the company
  setting "Días para liquidar el depósito tras la devolución" (default 7) passes after
  the last return without a settlement, a "To Do" activity "Liquidar depósito" is
  created for the order's salesperson (our design).
- **R101. Settlement: the wizard.** It shows the amount held, then one line per **open
  customer document** of the same customer and company with a residual amount: the
  charge invoices of the order's charges (R25) and the order's own posted invoices. For
  each it shows number, date, kind, residual, and **amount to apply** (default:
  residual, oldest first, up to the amount held). Then:
  - **refund** = held − total applied (read-only);
  - refund method: journal and payment method line (default: the journal of the first
    deposit payment). When the deposit was paid through a provider that supports refunds
    and the refund is ≤ that payment, "Reembolsar por el proveedor" is offered (R104);
  - a note.

  Every amount kept must be applied to a document. Keeping part of the deposit without a
  document is not possible: the wizard has no such field. If a damage, loss or other
  amount is not yet invoiced, the user must first create its charge and invoice (R22,
  R25), and the wizard says so when the order has confirmed charges not yet invoiced:
  "Hay cargos confirmados sin facturar: facture los cargos antes de aplicar el
  depósito." (our design, Q2). Charges still "Por revisar" block the settlement with
  "Revise los cargos pendientes de %(order)s antes de liquidar el depósito." (T21)

- **R102. Settlement under `guarantee`.**
  1. **Apply.** One journal entry in the company setting "Diario de aplicación de
     depósitos" (default: the company's miscellaneous journal), dated the settlement
     date, with Dr deposit account / Cr the customer's receivable for each amount
     applied (partner = customer). Each receivable line is reconciled with its document.
  2. **Refund.** One outbound customer payment of the refund amount, with destination
     account = the deposit account, posted.
  3. **Close.** All the deposit's lines on the deposit account (receipts, application,
     refund) are reconciled together. Their balance is then 0, and the deposit becomes
     "Liquidado".

  (T21)

- **R103. Settlement under `fiscal_document`.**
  1. A **credit note** of the deposit invoice(s) for the amount held (Community's
     reversal, with its line on the deposit account and the same taxes), posted. The
     customer's receivable now has a credit.
  2. **Apply**: the credit note is reconciled with each document for its amount applied.
  3. **Refund**: an outbound customer payment of the refund amount, reconciled with the
     rest of the credit note.
  4. If the credit note's total is smaller than the amount held (a localisation removed
     taxes from it, as `l10n_do_ecf` does after 30 days, R124 here), the difference is
     posted by a journal entry Dr the company setting "Cuenta de diferencias en
     liquidación de depósitos" (an expense account; required in that case) / Cr
     receivable. The customer still gets back everything not applied. The wizard shows
     this difference before confirming, as "Diferencia a cargo de la empresa:
     %(amount)s".

  (T22)

- **R104. Refund through the provider.** With "Reembolsar por el proveedor", the refund
  is made with Community's refund of the original payment's transaction (the provider's
  refund operation). The payment Community creates for that refund gets the deposit
  account as destination and the deposit link. If the provider reports an error, the
  settlement is not done and the error is shown (our design). (T23)
- **R105. Settlement statement.** A PDF "Liquidación de depósito" lists: the deposit
  received (receipts), each document applied (number, kind, amount), the refund (method,
  date, amount), and the difference of R103.4 if any. It is attached to the deposit and,
  if the setting "Enviar la liquidación" (default on) is set, emailed to the customer.
- **R106. Cancellation.** Cancelling an order cancels its unpaid deposit ("Cancelado")
  and, under `fiscal_document`, its unpaid deposit invoice. A deposit with money held
  stays, and the order shows "Depósito pendiente de devolver: %(amount)s" until it is
  settled (R100).
- **R107. Several currencies.** A deposit is in the order's currency. Payments and
  refunds use it. Exchange differences on the deposit account are Community's
  (reconciliation of lines in a foreign currency).
- **R110. Deposit on lists.** The order list and form, the rental form and the overdue
  list (R15) show the deposit required, received and held. A "Depósitos" menu under
  "Alquileres › Facturación" lists deposits, with filters "Pendientes de cobro", "En
  garantía", "Por liquidar" (held > 0 and all returned), and "Liquidados".

## F. Dominican Republic (`l10n_do_ecf_rental`)

Installs itself when `l10n_do_ecf`, `rental_late_fee` and `rental_deposit` are all
installed (`auto_install`).

- **R120. Charge invoices are ordinary e-CF.** Charge invoices (R25) and deposit
  invoices (R97) are customer invoices like any other. `l10n_do_ecf` gives them their
  e-CF type (31 or 32, by customer) and builds, signs and sends them unchanged. Lines on
  service products are written with `IndicadorBienoServicio` 2. The rented product line
  of a loss under `sale_of_goods` is written with 1. Lines without an ITBIS tax are
  exempt (indicator 4), as `l10n_do_ecf` R30 says. This module changes none of that. Its
  tests check it (T28).
- **R121. No e-CF for a guarantee.** Under L1 `guarantee`, receiving, applying and
  refunding a deposit create no invoice, so no e-CF and no 607 row. The deposit receipt
  (R98) carries "Este recibo no es un comprobante fiscal." (T28)
- **R122. Deposits are not down payments for e-CF.** The deposit invoice of R97 is not a
  "deposit invoice" in the sense of `l10n_do_ecf` section D3 (no `is_downpayment` line,
  no link to order lines). The order's later invoices therefore carry no `Anticipo`
  deduction and no `MontoAvancePago` from it. (T28)
- **R123. Credit notes on deposit invoices.** The credit note of R103.1 is an e-CF 34
  that references the deposit invoice (`NCFModificado`), with `IndicadorNotaCredito` per
  `l10n_do_ecf` R123 (0 within 30 days, 1 after).
- **R124. After 30 days.** When the settlement date is more than 30 days after a deposit
  invoice that carries ITBIS, `l10n_do_ecf` R124 removes the ITBIS from the credit note.
  The settlement wizard shows, before confirming: "La factura del depósito %(ncf)s tiene
  más de 30 días: la nota de crédito no devuelve el ITBIS (%(itbis)s). La diferencia
  queda a cargo de la empresa (Reglamento 293-11, arts. 8 y 28)." The difference is then
  posted per R103.4. (T28)
- **R125. Settings help.** For companies whose country is the Dominican Republic, the
  legal settings form (R31) adds the Dominican sources of each option, as listed in R31.
  It adds no default (R30).

---

## Data

All new models have `company_id` and the record rules of R4.

| Model or field                                                                                                                                                                                                                                                                                                                                | Module            | What it holds                                                                     |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------- | --------------------------------------------------------------------------------- |
| `res.company`: `rental_return_cutoff`, `rental_tz`                                                                                                                                                                                                                                                                                            | `rental_return`   | Due moment (R10).                                                                 |
| `res.company`: `rental_charge_product_{late,damage,loss,other}_id`, `rental_late_fee_auto_confirm`                                                                                                                                                                                                                                            | `rental_return`   | Charge products (R26), auto-confirm (R23).                                        |
| `res.company`: `rental_tax_treatment_{deposit,late,damage,loss}`, `rental_compensation_tax_id`, `rental_compensation_tax_none`                                                                                                                                                                                                                | `rental_return`   | Legal settings L1–L5 (R31); empty until chosen.                                   |
| `res.company`: `rental_terms_text`                                                                                                                                                                                                                                                                                                            | `rental_return`   | Conditions block (R34).                                                           |
| `rental.legal.choice`                                                                                                                                                                                                                                                                                                                         | `rental_return`   | Log: company, setting, value, tax, user, datetime, sources text (R33).            |
| `sale.rental`: `due_at`, `qty_delivered_rental`, `qty_returned`, `qty_lost`, `qty_sold`, `qty_pending`, `return_status`, `is_overdue`, `late_hours`, `late_days`, `no_reminders`                                                                                                                                                              | `rental_return`   | R10–R13, R16.                                                                     |
| `rental.loss`                                                                                                                                                                                                                                                                                                                                 | `rental_return`   | Loss declarations: rental, quantity, moment, amount, reason, scrap or move (R20). |
| `stock.warehouse`: `rental_damaged_location_id`                                                                                                                                                                                                                                                                                               | `rental_return`   | R19.                                                                              |
| `product.template`: `rental_replacement_value`                                                                                                                                                                                                                                                                                                | `rental_return`   | R21 (company-dependent).                                                          |
| `rental.return.wizard`, `rental.return.wizard.line`                                                                                                                                                                                                                                                                                           | `rental_return`   | R14 (transient).                                                                  |
| `rental.reminder.step`, `rental.reminder.log`                                                                                                                                                                                                                                                                                                 | `rental_return`   | R16.                                                                              |
| `rental.charge`                                                                                                                                                                                                                                                                                                                               | `rental_return`   | R22–R27. `kind` is extended by other modules with `selection_add` if needed.      |
| `rental.charge.waive.wizard`                                                                                                                                                                                                                                                                                                                  | `rental_return`   | R24 (transient).                                                                  |
| `account.move.line`: `rental_charge_ids` (inverse of `rental.charge.invoice_line_id`)                                                                                                                                                                                                                                                         | `rental_return`   | R25.                                                                              |
| `rental.late.fee.policy`                                                                                                                                                                                                                                                                                                                      | `rental_late_fee` | R65.                                                                              |
| `res.company`: `rental_late_fee_policy_id`, `rental_reminder_show_estimate`                                                                                                                                                                                                                                                                   | `rental_late_fee` | R66, R76.                                                                         |
| `product.template`, `product.category`: `rental_late_fee_policy_id`                                                                                                                                                                                                                                                                           | `rental_late_fee` | R67 (company-dependent).                                                          |
| `rental.charge`: `late_policy_id`, `late_policy_origin`, `late_due_at`, `late_returned_at`, `late_seconds`, `late_periods`, `late_rate`, `late_cap_per_item`, `late_cap_applied`                                                                                                                                                              | `rental_late_fee` | R74.                                                                              |
| `product.template`: `rental_deposit_type`, `rental_deposit_value`                                                                                                                                                                                                                                                                             | `rental_deposit`  | R86 (company-dependent).                                                          |
| `res.partner`: `rental_no_deposit`, `rental_no_deposit_reason`                                                                                                                                                                                                                                                                                | `rental_deposit`  | R87 (company-dependent).                                                          |
| `sale.order`: `rental_deposit_mode`, `rental_deposit_fixed`, `rental_deposit_percent`, `rental_deposit_required`, `rental_deposit_due`, `rental_deposit_override_*`, `rental_deposit_id`                                                                                                                                                      | `rental_deposit`  | R87–R89, R93.                                                                     |
| `res.company`: `rental_deposit_account_id`, `rental_deposit_mode_default`, `rental_deposit_due_default`, `rental_deposit_product_id`, `rental_deposit_apply_journal_id`, `rental_deposit_difference_account_id`, `rental_deposit_send_request`, `rental_deposit_send_receipt`, `rental_deposit_send_settlement`, `rental_deposit_settle_days` | `rental_deposit`  | R87–R105.                                                                         |
| `rental.deposit`                                                                                                                                                                                                                                                                                                                              | `rental_deposit`  | R89. Inherits `mail.thread`, `portal.mixin`.                                      |
| `rental.deposit.register.wizard`, `rental.deposit.settle.wizard` (+ lines)                                                                                                                                                                                                                                                                    | `rental_deposit`  | R91, R101 (transient).                                                            |
| `account.payment`, `account.move`, `account.move.line`, `payment.transaction`: `rental_deposit_id`                                                                                                                                                                                                                                            | `rental_deposit`  | Links (R91–R104).                                                                 |

Names are ours. The implementer may adjust technical names, but not the behaviour.

---

## Acceptance tests

### Common data (T0)

All data is fictional. All times are local, America/Santo_Domingo (UTC−4, no daylight
saving), unless "UTC" is written.

- Company **C1** "Alquileres Ficticios del Caribe SRL", currency DOP (activated in the
  test), rental zone America/Santo_Domingo, cut-off 18:00. Warehouse **W1** with
  `rental_allowed`, damaged-items location **DAÑ** "W1/Alquiler/Dañados" (only where a
  test says so).
- Accounts of C1: **21059000** "Depósitos de clientes en garantía" (`liability_current`,
  reconcile), **41090000** "Ingresos por cargos de alquiler" (income), **61099000**
  "Diferencias en liquidación de depósitos" (expense). Journals: "Banco" (bank), "Caja"
  (cash), "Operaciones varias" (general).
- Categories: "Equipos" › "Equipos de energía"; "Andamios".
- **GEN** "Generador eléctrico 5 kW", storable, category "Equipos de energía",
  replacement value 60,000.00. Rental service **S-GEN** "Alquiler de generador (día)",
  unit Day, 1,500.00, no tax (generic tests).
- **AND** "Andamio modular", storable, category "Andamios", replacement value 8,000.00.
  Rental service **S-AND** "Alquiler de andamio (día)", unit Day, 300.00, no tax.
- **CAB** "Cable de extensión 20 m", ordinary consumable, 500.00, not rentable.
- Stock in W1's Rental In: 10 GEN, 50 AND.
- Customer **P1** "Eventos Imaginarios SRL", email `eventos.imaginarios@example.com`.
- Users: **U-SAL** (salesperson and stock user), **U-MGR** (charges and deposits manager
  - `account.group_account_invoice`), **U-ACC** "Contadora Ficticia"
    (`account.group_account_manager`).
- Legal settings chosen by U-ACC in set-up: L1 `guarantee`, L2 `additional_rent`, L3
  `service`, L4 `compensation`, L5 "ninguno". Tests that need other values change them.
- Charge products: the four of R26, with income account 41090000.
- Deposit account 21059000. Deposit due `before_pickup`.
- **RA**: order **SO-A** for P1, rental type, one new-rental line S-GEN, rental quantity
  2, 2027-03-01 → 2027-03-03 (3 days, `product_uom_qty` 6), subtotal 9,000.00. Confirmed
  on 2027-02-25. Delivery validated on 2027-03-01 09:00, after the deposit is received
  where a test needs it. Due moment 2027-03-03 18:00 = 2027-03-03 22:00 UTC.
- **RB**: order **SO-B** for P1, one new-rental line S-AND, rental quantity 10,
  2027-03-01 → 2027-03-02 (`product_uom_qty` 20), subtotal 6,000.00, delivered on
  2027-03-01 08:00. Due moment 2027-03-02 18:00.
- Policies:
  - **LP-DAY** "Generadores por día": day, 800.00, grace 2 h, `tolerance`, `started`,
    cap `percent_rental` 50 %. Set on the category "Equipos de energía".
  - **LP-HOUR** "Andamios por hora": hour, 100.00, grace 1 h, `deducted`, `started`, cap
    `amount` 1,000.00. Set on product AND.
- Deposit rules: GEN `fixed` 5,000.00; AND `percent_rental` 20 %.

### Returns and overdue (`rental_return`)

1. **(R10) Due moment.** RA.`due_at` = 2027-03-03 22:00:00 UTC. With the cut-off set to
   23.99 (23:59), it is 2027-03-04 03:59:00 UTC (rounded to the minute). With the zone
   set to UTC and the cut-off 18:00, it is 2027-03-03 18:00:00 UTC.
2. **(R12, R13, R15) Overdue list.** At 2027-03-03 17:00, the list "Atrasadas" is empty
   and "Vencen hoy" shows RA. At 2027-03-04 08:00, "Atrasadas" shows RB first (due
   2027-03-02 18:00, 38 h, 1.6 days, pending 10), then RA (14 h, 0.6 days, pending 2).
   With LP-DAY, RA's "Cargo estimado a la fecha" is 1,600.00.
3. **(R14, R70) Back within the grace.** At 2027-03-03 19:30, U-SAL returns 2 GEN in
   good condition through the wizard. The estimate shows 0.00. After confirming: RA
   returned 2, pending 0, status "Devuelto"; the return transfer is done with
   `date_done` 2027-03-03 23:30:00 UTC; no charge exists.
4. **(R14, R70–R75) Late by one day.** Return of 2 GEN at 2027-03-04 10:00. The wizard
   shows the estimate 1,600.00 before confirming. After confirming, one late-fee charge
   "Por revisar": amount 1,600.00, policy LP-DAY "de la categoría Equipos de energía",
   lateness 16 h 0 min, 1 period, rate 800.00, 2 items, cap per item 2,250.00 not
   applied, description "Cargo por devolución tardía — Generador eléctrico 5 kW: 2
   unidad(es), 1 día(s) de retraso (vencía 03/03/2027 18:00, devuelto 04/03/2027
   10:00)".
5. **(R11, R12, R72, R73) Partial return and cap.** At 2027-03-04 10:00, 1 GEN is
   returned: charge 800.00. RA has status "Devuelto en parte", pending 1, and a
   backorder return transfer for 1. At 2027-03-07 09:00 the second GEN is returned by
   validating the backorder **in Inventory** (not the wizard): lateness 87 h → 4 periods
   → 3,200.00 → capped at 2,250.00. Second charge 2,250.00, cap applied. Total charged
   3,050.00.
6. **(R70, R71, R72) Hourly, grace deducted, cap.** RB, 10 AND returned at 2027-03-02
   21:20: lateness 3 h 20 min − 1 h = 2 h 20 min → 3 periods → 300.00 per item →
   3,000.00. With the policy changed to `tolerance`, the same return gives 4 periods →
   4,000.00. With `deducted` again and the return at 2027-03-03 08:00: 13 h → 1,300.00
   per item → capped at 1,000.00 → 10,000.00.
7. **(R71) Exact periods.** LP-DAY set to `exact`, RA returned at 2027-03-04 10:00: 16 /
   24 = 0.67 periods → 536.00 per item → 1,072.00. Setting LP-DAY to `exact` with period
   `month` raises a validation error.
8. **(R71) Months.** Policy **LP-MONTH** (month, 10,000.00, no grace, `started`, no cap)
   set on product GEN. Rental **RC**: 1 GEN, 2027-01-01 → 2027-01-31 (46,500.00), due
   2027-01-31 18:00, returned 2027-03-01 12:00. Since 2027-02-28 18:00 < return ≤
   2027-03-31 18:00, there are 2 periods → 20,000.00.
9. **(R67, R4) Where the policy comes from.** GEN with no product policy uses LP-DAY
   (category). With "Equipos de energía" cleared and LP-HOUR set on its parent
   "Equipos", it uses LP-HOUR "de la categoría Equipos". With all of those cleared and a
   company default LP-DAY, it uses "de la compañía". With nothing set, a return 3 days
   late creates no charge. A second company **C2** sharing GEN (no `company_id`) sets
   its own GEN policy; C1's rentals still use C1's.
10. **(R76) Shown before charging.** At 2027-03-05 08:00, RA (2 out) shows "Cargo
    estimado a la fecha" 3,200.00 (38 h → 2 periods). No charge exists. The wizard
    opened with moment 2027-03-04 10:00 and 2 good items shows 1,600.00. Cancelling the
    wizard creates nothing.
11. **(R24, R77, R5) Waiver.** On test 4's charge, U-SAL's "Condonar" raises
    `AccessError`. U-MGR reduces it to 800.00, category "Gesto comercial", reason
    "Primer retraso del cliente": amount 800.00, original 1,600.00, chatter line
    present. A full waiver then makes it "Condonado", amount 0.00. A reason of 9
    characters is refused. In a separate run, U-MGR ticks "No cobrar retraso en esta
    devolución" in the wizard with a reason: the charge is created "Condonado" with
    computed amount 1,600.00.
12. **(R25, R3, R75) Charge invoice and the order's figures.** U-MGR confirms test 4's
    charge and invoices it. There is a draft invoice for P1, `invoice_origin` "SO-A",
    one line "Cargo por devolución tardía", quantity 1, price 1,600.00, no tax (S-GEN
    has none), account 41090000, and no `sale_line_ids`. SO-A's `amount_total`
    (9,000.00), lines, `invoice_status` and `invoice_ids` are exactly as before. After
    posting, the charge is "Facturado". Variant: S-GEN gets a 18 % sale tax → the line
    carries that tax, total 1,888.00. With L2 `compensation` and L5 "ninguno" → no tax,
    total 1,600.00.
13. **(R18, R79, R16) Extension after the due date.** At 2027-03-05 10:00, from RA,
    "Extender alquiler" makes quotation **SO-E** with an extension line 2027-03-04 →
    2027-03-06, quantity 2, subtotal 9,000.00, and the banner of R18. A draft late-fee
    charge from an earlier partial event (1 GEN returned 2027-03-04 10:00, 800.00) is
    deleted when SO-E is confirmed, because the new due moment is 2027-03-06 18:00. RA
    leaves "Atrasadas". The other GEN, returned 2027-03-07 09:00, is 15 h late → 1
    period → 800.00, with cap per item 4,500.00 (50 % × 18,000.00 / 2).
14. **(R16) Reminders.** Steps 1, 3, 7 days. RA not returned. Cron at 2027-03-04 07:00 →
    one email of the 1-day step, logged; a second run that day sends nothing. At
    2027-03-06 07:00 → the 3-day step. In another run where no cron ran until 2027-03-12
    07:00 (9 days) → only the 7-day step is sent and the 1-, 3- and 7-day steps are all
    marked done; the salesperson gets the activity "Devolución atrasada". With "No
    enviar avisos" on, nothing is sent. Once returned, nothing is sent.
15. **(R14, R19, R22, R30) Damage.** With DAÑ set, at 2027-03-03 16:00, 1 GEN good and 1
    GEN damaged, amount 3,500.00, reason "Panel de control roto". There is a damage
    charge 3,500.00 "Por revisar", no late fee, and a done internal transfer of 1 GEN
    Rental In → DAÑ. With L3 empty, the same wizard refuses to confirm with R30's
    message naming "Cargos por daños".
16. **(R20, R73, R31) Loss.** At 2027-03-03 17:00, 1 GEN returned on time. At 2027-03-05
    10:00, 1 GEN declared lost, loss amount 60,000.00 (default). The open return move is
    cancelled; a done scrap of 1 GEN from Rental Out exists; RA has pending 0, lost 1,
    status "Cerrado con pérdida". There is a loss charge 60,000.00 with the loss product
    and no tax, and a late-fee charge of 1 item, 40 h → 2 periods → 1,600.00. Variant L4
    `sale_of_goods`: a done move of 1 GEN from Rental Out to Customers instead of a
    scrap, and the invoice line uses product GEN with GEN's sale taxes. Variant sale:
    the late GEN is instead sold by an order confirmed at 2027-03-05 10:00 → the same
    1,600.00 late-fee charge, and no loss charge.

### Deposits (`rental_deposit`)

17. **(R85–R87, R3) Required deposit.** SO-A quotation: deposit 10,000.00 (2 × 5,000),
    `amount_total` 9,000.00. SO-B: 1,200.00 (20 % × 6,000). SO-A in mode `fixed` 7,500 →
    7,500.00; in mode `percent` 10 % → 900.00. **SO-M** (1 GEN 2027-03-01 → 2027-03-03,
    4,500.00, + 1 CAB 500.00): `products` → 5,000.00; `percent` 10 % → 450.00. P1 marked
    "Sin depósito" by U-MGR → a new order has mode `none`, deposit 0, and no deposit
    record on confirmation. U-SAL cannot set mode `none` (`AccessError` or the field
    read-only).
18. **(R2, R96) Ordinary sales.** Order **SO-N** for P1 with only CAB: no deposit block
    on the form, no deposit after confirming, delivery validated without block.
    Community's down-payment wizard of 10 % on SO-N makes its usual down-payment invoice
    (one `is_downpayment` line). SO-A's final invoice (after a deposit was received) has
    no down-payment line.
19. **(R88, R93) Blocks.** SO-A confirmed: deposit DEP/2027/00001 "Solicitado",
    10,000.00 outstanding. Validating SO-A's delivery raises R88's message with "SO-A"
    and "10.000,00" (es) or "10,000.00". After U-MGR's "Autorizar sin depósito" with
    reason "Cliente con contrato marco", it validates, and the chatter has the reason.
    Under `before_confirmation`, confirming a copy of SO-A is refused until the deposit
    is received.
20. **(R89–R92, R98, R99) Receiving under `guarantee`.** On 2027-02-28, U-MGR registers
    10,000.00 in "Caja". There is one posted inbound payment for P1 whose journal items
    are a debit of 10,000.00 on the account Community picks for that payment method (its
    outstanding or liquidity account) and a credit of 10,000.00 on 21059000 with partner
    P1. The deposit is "Cobrado" (received 10,000.00, held 10,000.00). Receipt
    DEP/2027/00001-1 is attached, contains "Este recibo no es un comprobante fiscal.",
    and was emailed to P1. No income and no tax lines exist for it. A user without
    `account.group_account_invoice` does not see "Registrar depósito".
21. **(R100–R102, R105) Settlement under `guarantee`.** Before RA is returned, "Liquidar
    depósito" is refused with R100's message. After test 4's return and its charge
    invoiced and posted (1,600.00): the wizard shows held 10,000.00, one document (the
    charge invoice, 1,600.00 to apply) and refund 8,400.00. Settled on 2027-03-05 with
    "Banco": a journal entry in "Operaciones varias" with Dr 21059000 1,600.00 / Cr
    receivable 1,600.00 reconciled with the invoice (now paid); an outbound payment of
    8,400.00 with destination 21059000; all of the deposit's 21059000 lines fully
    reconciled, with balance 0; the deposit "Liquidado", applied 1,600.00, refunded
    8,400.00; statement PDF attached and emailed. With a charge still "Por revisar", the
    wizard refuses with R101's message.
22. **(R97, R103) Under `fiscal_document`.** L1 set to `fiscal_document` by U-ACC (log
    entry with U-ACC and the time). New order SO-A2 like SO-A, confirmed on 2027-02-25:
    a posted deposit invoice of 10,000.00, line account 21059000, no tax, no
    `sale_line_ids`. Paid in "Banco". After a 1,600.00 charge invoice is posted, the
    settlement on 2027-03-05: a credit note of 10,000.00 (reversed entry = the deposit
    invoice) on 21059000, reconciled 1,600.00 with the charge invoice; an outbound
    payment of 8,400.00 reconciled with it; the credit note fully reconciled. Variant:
    the deposit product with a 18 % tax gives an invoice total of 10,000.00 (base
    8,474.58, tax 1,525.42).
23. **(R94–R96, R104; module `rental_deposit_demo_test`) Online.** The payment link of
    DEP for SO-A has amount 10,000.00 and `amount_max` 10,000.00. A transaction with the
    demo provider for 10,000.00 set to done and post-processed gives a payment with
    destination 21059000 and the deposit link. The deposit is "Cobrado". The
    transaction's `sale_order_ids` and `invoice_ids` are empty. SO-A has no new invoice
    and its state is unchanged. Settlement with "Reembolsar por el proveedor" for
    8,400.00 creates a refund transaction through the demo provider and an outbound
    payment with destination 21059000.

### Settings, companies, rights, language

24. **(R30–R33) Legal settings.** In a fresh company C3 (no choices): confirming a
    rental order with a GEN deposit raises R30's message naming "Depósitos de garantía
    al cobrarlos" and C3. U-SAL and U-MGR cannot write the setting. U-ACC sets
    `guarantee` at 2027-02-01 10:00: one `rental.legal.choice` row (C3, L1, guarantee,
    U-ACC, 2027-02-01 14:00 UTC). Changing it to `fiscal_document` adds a second row and
    keeps the first; deleting a row is refused. A deposit created before the change
    keeps `guarantee` (R32).
25. **(R4) Two companies.** A user allowed only in C2 does not see C1's rentals,
    charges, deposits, policies or choices (search returns nothing). Setting the deposit
    account to an account of C2 in C1's settings raises a company error.
26. **(R5) Rights.** U-SAL: can record returns and draft charges; cannot confirm, waive,
    invoice charges, settle, lift a block or choose legal settings (`AccessError`).
    U-MGR without `account.group_account_invoice`: cannot register or settle a deposit.
27. **(R6) Spanish.** For each module, every msgid of its `.pot` has a non-empty msgstr
    in `i18n/es.po`. With the user's language `es_419`, the wizard's title is "Registrar
    devolución" and R88's message is in Spanish.

### Dominican Republic (`l10n_do_ecf_rental`)

28. **(R120–R124)** Company C-DO with the Dominican chart (`l10n_do`), `l10n_do_ecf`
    configured as in its tests (fictional RNC `199000101`, test certificate, fake DGII
    server, no network). Customer "Constructora Ficticia SRL", RNC `199009002`. S-GEN
    with `tax_18_sale`.
    - (a) L2 `additional_rent`: a late-fee charge of 1,600.00 invoiced and posted → e-CF
      31, one `Item` with `IndicadorBienoServicio` 2, `IndicadorFacturacion` 1,
      `MontoGravadoI1` 1600.00, `TotalITBIS1` 288.00, `MontoTotal` 1888.00.
    - (b) L2 `compensation`, L5 "ninguno": `IndicadorFacturacion` 4, `MontoExento`
      1600.00, `MontoTotal` 1600.00.
    - (c) L4 `sale_of_goods`, loss of 1 GEN (product with `tax_18_sale`) for 60,000.00 →
      `IndicadorBienoServicio` 1, `TotalITBIS1` 10800.00.
    - (d) L1 `guarantee`: receiving, applying and refunding a deposit create no move of
      type `out_invoice` or `out_refund`. The 607 of the period (module
      `l10n_do_dgii_formats`, when installed) has rows only for the charge invoices.
    - (e) L1 `fiscal_document`, deposit product with `tax_18_sale`: the deposit invoice
      is an e-CF 31 with `MontoTotal` 10000.00. SO-A's final invoice has no
      `DescuentosORecargos` entry "Anticipo". Settling 20 days later gives an e-CF 34
      with `NCFModificado` = the deposit invoice's e-NCF and `IndicadorNotaCredito` 0.
      Settling 45 days later: the wizard shows R124's message with ITBIS 1,525.42; the
      credit note has no ITBIS (total 8,474.58); a journal entry Dr 61099000 1,525.42 /
      Cr receivable 1,525.42; the customer is refunded the full amount held, less what
      was applied.

## Integrations

- Community payment providers through `payment` and `account_payment` (R94, R95, R104).
  No direct call to any provider. Tests use `payment_demo` only (T23).
- DGII e-CF through `l10n_do_ecf` only (section F). Tests use its fake DGII server.

## Out of scope

- Charging late fees **while items are still out**, in periodic invoices (R75 charges at
  return or loss). A later issue may add it.
- Extending only part of a rental's quantity. `sale_rental` refuses extensions with a
  different quantity.
- Returns of lot- or serial-tracked items inside our wizard (R14 sends the user to the
  transfer).
- Repair orders, maintenance planning and photos of damage beyond chatter attachments.
- Interest on late payment of charge invoices (a matter for follow-ups and payment
  terms).
- Fixing `sale.rental.state` after partial returns (Q3).
- Before-due reminders of our own (R17 keeps `sale_rental`'s).
- Deposits held by a third party (a card pre-authorisation that is never captured).
  Community's manual capture exists for some providers, but this spec takes the money
  (R95). A later issue may add authorisation-only deposits.

## G. Main Spanish terms (R6)

| Concept                                     | Spanish                                                |
| ------------------------------------------- | ------------------------------------------------------ |
| Security deposit                            | Depósito de garantía                                   |
| Deposit request / receipt                   | Solicitud de depósito / Recibo de depósito en garantía |
| Settle deposit / settlement                 | Liquidar depósito / Liquidación de depósito            |
| Register deposit                            | Registrar depósito                                     |
| Hand over without deposit                   | Autorizar sin depósito                                 |
| Rental charge                               | Cargo de alquiler                                      |
| Late-fee / damage / loss charge             | Cargo por devolución tardía / por daños / por pérdida  |
| To review / confirmed / invoiced / waived   | Por revisar / Confirmado / Facturado / Condonado       |
| Waive                                       | Condonar                                               |
| Overdue returns                             | Devoluciones atrasadas                                 |
| Record return                               | Registrar devolución                                   |
| Record damage or loss                       | Registrar daño o pérdida                               |
| Returned in good condition / damaged / lost | Devuelto en buen estado / Dañado / Perdido             |
| Late-fee policy                             | Política de cargos por retraso                         |
| Grace (hours)                               | Tolerancia (horas)                                     |
| Return cut-off time                         | Hora límite de devolución                              |
| Estimated charge to date                    | Cargo estimado a la fecha                              |
| Overdue reminder                            | Aviso de devolución atrasada                           |
| Decision history                            | Historial de decisiones                                |

## Open questions

Questions for the maintainer are also in the PR (`.fleet/questions.md`). Each has a
default that this spec already follows, so implementation can start.

- **Q1. Split and names.** Four modules plus a test-only module, named as in section 1.
  Default: as written.
- **Q2. Keeping a deposit without a document.** R101 lets the business keep money only
  by applying it to a charge invoice or an unpaid invoice, so every amount kept has a
  document and a reason. Default: as written. The alternative, a free "amount kept" with
  a reason and an income account, is not specified, because under L1 `guarantee` it
  would create income without any fiscal document.
- **Q3. `sale.rental.state` after partial returns.** It shows "Back In" after the first
  partial return. This spec works around it (R12). Default: open a separate issue to fix
  `sale_rental`. It also affects `sale_rental`'s own before-due reminder, which looks at
  that state.
- **Q4. Licence.** AGPL-3, because `rental_base` is AGPL-3. Default: as written.
- **Q5. Cut-off default.** 18:00 in the company's zone. Default: as written.
- **Q6. Reminder steps.** 1, 3 and 7 days after the due date, with an activity at 7
  days. Default: as written.
- **Q7. 607 payment columns for invoices settled from a deposit.** Under `guarantee`, a
  charge invoice paid by applying the deposit (a miscellaneous entry) falls in the 607's
  "other" column (`l10n_do_dgii_formats` R43 step 2), not in the column of the method by
  which the deposit was received. Default: leave `l10n_do_dgii_formats` unchanged. A
  change would be a separate issue on that module.
- **Q8. Refund through the provider.** Default: offered when the provider supports
  refunds (R104); otherwise a manual outbound payment.
- **Q9. Legal settings block until chosen.** Default: yes (R30). Nothing works until an
  accountant chooses L1–L5 in each company that uses rentals.
- **Q10. Civil Code text.** The "compensation" options cite the Dominican Civil Code
  (penalty clause, Arts. 1226 and 1229; liability for things lent or rented). The
  official copies tried returned HTTP 403 and were not worked around, so these citations
  come from general knowledge and must be checked before the help texts are final.
  Default: keep the citations and mark them "por verificar" in the help text until
  checked.
