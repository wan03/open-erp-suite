---
module: account_bill_receipt_match, account_bill_receipt_match_payment_batch
status: ready
spec_session: fc14a61b-6f9f-406b-8cb2-5f253ce8ecb3
date: 2026-11-30
---

# Stop paying vendor bills for goods that have not arrived (account_bill_receipt_match)

## Purpose

A company that buys goods on purchase orders wants to pay a vendor only for what has
actually arrived. Today a vendor bill can be posted and paid for 100 units when the
warehouse has received 60, or when 30 of them were sent back. These modules compare,
line by line, what each posted vendor bill charges with what was received on the linked
purchase order line. A bill that charges more than was received is put **on hold**: it
cannot be paid through Community's payment registration or through OCA payment orders
until the goods arrive, a credit note arrives, or an accounting manager releases it with
a written reason.

Users:

- **Buyer** (Community purchase user): owns the purchase order; is asked to chase the
  vendor when a bill of their order goes on hold.
- **Billing user** (Community `account.group_account_invoice`): posts vendor bills, sees
  why a bill is on hold, cannot release it.
- **Hold releaser** (new group, R40; Accounting administrators have it): releases a hold
  with a reason, or puts a released bill back on hold.
- **Accounting administrator** (`account.group_account_manager`): sets the company's
  tolerance and options (R38).

This is survey item P6 (feature I5 of `specs/oca-replacements.md`). Its behaviour is our
own design, as the survey says.

### Terms used in this spec

| Term              | Meaning                                                                                                                                                                            |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Vendor bill       | An `account.move` with `move_type = 'in_invoice'`.                                                                                                                                 |
| Vendor credit     | An `account.move` with `move_type = 'in_refund'`.                                                                                                                                  |
| PO line           | A `purchase.order.line`. A bill line is linked to it through Community's `account.move.line.purchase_line_id`.                                                                     |
| Checked line      | A bill line that this module compares with receipts (R2).                                                                                                                          |
| Received quantity | What has arrived for a PO line, in the PO line's unit (R5).                                                                                                                        |
| Allowed quantity  | How much may be billed in total on a PO line before bills go on hold (R7).                                                                                                         |
| Billed to date    | Running total of billed quantities on a PO line, up to and including one bill line (R8).                                                                                           |
| Excess            | The part of one bill line's quantity that goes beyond the allowed quantity (R9).                                                                                                   |
| Check state       | The bill-level result: _Not checked_, _Matched_, _On hold_ or _Released_ (R11).                                                                                                    |
| Payment order     | An `account.payment.order` of OCA `account_payment_batch_oca` (bank-payment-alternative). Its lines are `account.payment.line` records, each pointing at one payable journal item. |

### 0. Background (informative)

**What Community 19.0 already has** (read from the local Community source, see sources
§2):

- Each PO line keeps `qty_received` and `qty_invoiced`, both in the PO line's unit. With
  `purchase_stock`, goods (`product_id.type = 'consu'`) get `qty_received` from done
  stock moves: receipts add, returns to the vendor subtract
  (`qty_received_method = 'stock_moves'`). Services keep a manually typed received
  quantity (`qty_received_method = 'manual'`).
- `qty_invoiced` counts bills and credits in **any state except cancelled**, including
  drafts. It cannot serve as "posted and billed" for this module, which computes its own
  totals from posted documents only (R8).
- Each product has a bill-control policy (`purchase_method`): bill on ordered quantities
  (`purchase`) or on received quantities (`receive`). With "on received", the **Create
  Bill** button proposes only what was received and not yet billed. Nothing stops a user
  from typing a larger quantity, and with "on ordered" a bill for the full order is
  proposed before anything arrives.
- Reversing a bill copies `purchase_line_id` onto the credit's lines, so vendor credits
  made by reversal stay linked to the PO line.
- Community 19.0 has a **manual** payment block: a bill's `payment_state` can be set to
  `blocked` with the "(Un)Block Payment" action (`action_toggle_block_payment`). Then
  `action_force_register_payment` and the payment registration wizard refuse the bill.
  Nothing sets it automatically. Section 6 explains why this module keeps its own state
  next to it.
- The Purchase settings show an upgrade toggle for an Enterprise module that does
  three-way matching. Our module is unrelated to it, has a different name, and was
  designed without its source.

**What OCA has for 19.0:**

- `purchase_reception_status` (purchase-workflow, AGPL-3, 19.0.1.0.0) adds the stored
  `purchase.order.receipt_status` (nothing / partially / fully received) and
  `force_received`. A purchase manager can set `force_received` on a locked order to
  declare the order fully received. This module uses both (R5, R33).
- `account_payment_batch_oca` (bank-payment-alternative, AGPL-3, 19.0.2.2.0) adds
  payment orders. Bills get into an order in three ways: the bill's **Add to Payment
  Order** button (`account.move.create_account_payment_line`), the order's
  line-selection wizard (`account.payment.line.create`, whose candidate journal items
  come from `_prepare_move_line_domain`), and creating an `account.payment.line`
  directly. Confirming the order (`draft2open`) creates the `account.payment` records.
  The wizard already skips bills whose `payment_state` is not `not_paid` or `partial`.
  Nothing in it looks at receipts.
- `account_invoice_block_payment` and `account_invoice_blocking` (account-invoicing) are
  manual block flags on 16.0 and 17.0. They are not on the 19.0 branch, which is
  consistent with Community 19.0 now having its own manual block. Neither compares bills
  with receipts.

**Public description of the comparable proprietary feature.** Odoo's public
documentation on bill control (sources §3) describes an Enterprise-only option: a
payability status on vendor bills, set automatically from the purchase order and
receipts, that a user can also change by hand. We took only that general idea (an
automatic status plus a manual override). The quantities compared, the allocation
between several bills, the tolerance, the release with a reason, the enforcement on
payments, and every label in this spec are our own design.

### 0.1 Modules

| Module                                     | Depends on                                                | Auto-install | What it does                                                                                                                                |
| ------------------------------------------ | --------------------------------------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `account_bill_receipt_match`               | `account`, `purchase_stock`, `purchase_reception_status`  | no           | The check, the check state, release, notifications, screens, settings, and the block on Community's payment registration (R1–R31, R35–R44). |
| `account_bill_receipt_match_payment_batch` | `account_bill_receipt_match`, `account_payment_batch_oca` | yes          | Keeps held bills out of payment orders (R45–R50).                                                                                           |

Splitting the payment-order part into a glue module is our design, so that a company
that does not use OCA payment orders does not have to install them
(`specs/oca-replacements.md` puts `purchase_reception_status` in the `inventory` profile
and `account_payment_batch_oca` in `do-accounting`). See Q1.

## Behaviour

### 1. Which bills and lines are checked

- **R1. Checked bills.** Only vendor bills (`in_invoice`) get a check state other than
  _Not checked_. Customer invoices, vendor credits, purchase receipts (`in_receipt`) and
  journal entries are never checked, and always show _Not checked_.
- **R2. Checked lines.** A line of a vendor bill is a checked line when all of these
  hold:
  1. it is a product line (`display_type = 'product'`);
  2. it is linked to a PO line (`purchase_line_id` set);
  3. it is not a down-payment line (`is_downpayment` false on the bill line and on the
     PO line);
  4. the PO line's `qty_received_method` is `stock_moves` (goods), **or** it is
     `manual`, the product is a service, and the bill's company has _Check service
     lines_ on (R38).

  Every other line is ignored by the check. It shows nowhere in the Receipt check tab
  and never causes a hold.

- **R3. Bills with no checked line.** A vendor bill with no checked line (for example a
  bill typed without a purchase order, or a bill of services only while _Check service
  lines_ is off) is _Not checked_.
- **R4. Draft and cancelled bills.** Draft and cancelled bills are _Not checked_, and
  their lines count in no other bill's totals (R8). A draft bill still shows its figures
  as a preview (R12).

### 2. Quantities

All quantities of one PO line are in **that PO line's unit of measure**. A bill line in
another unit is converted with Community's unit conversion (`uom.uom._compute_quantity`,
without rounding). Comparisons use the decimal precision "Product Unit" (2 digits by
default). A result that rounds to 0 counts as 0.

- **R5. Received quantity.** The received quantity of PO line L is `L.qty_received`
  (receipts minus returns to the vendor, as Community computes it). When L's order has
  `force_received` set (`purchase_reception_status`) and `L.product_qty` is greater than
  `L.qty_received`, the received quantity is `L.product_qty` (our design: a manager who
  declares the order fully received accepts the ordered quantity as received).
- **R6. Credited quantity.** The credited quantity of L is the sum of:
  - the quantities of all lines linked to L on **posted** vendor credits (`in_refund`);
  - the absolute value of every **negative** quantity on lines linked to L of **posted**
    vendor bills (a bill line of −5 corrects the bill down by 5).
- **R7. Allowed quantity.** Allowed(L) = received + credited + tolerance, where
  tolerance = received × _Over-billing tolerance (%)_ of the bill's company / 100 when
  received > 0, and 0 otherwise. The tolerance quantity is not rounded before it is
  added.
- **R8. Billed to date (allocation between bills).** Take every line with a **positive**
  quantity linked to L on a **posted** vendor bill. Sort them by the bill's
  `invoice_date`, then the bill's id, then the line's `sequence`, then the line's id.
  The _billed to date_ of a line is the sum of the quantities of all lines up to and
  including it in that order (our design: older bills use up the received quantity
  first, so the latest bill, which tipped the total over, is the one held).
- **R9. Excess.** For a checked line ℓ with a positive quantity q on PO line L:
  excess(ℓ) = min(q, max(0, billed_to_date(ℓ) − Allowed(L))). A line with quantity ≤ 0
  has excess 0.
- **R10. Same PO line twice on one bill.** Several lines of one bill on the same PO line
  are ranked by R8 like lines of different bills. The bill's result is the combination
  of its lines (R11).

### 3. Check state

- **R11. Check state.** Each vendor bill has one check state:

  | State           | When                                                                                                                                        |
  | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
  | **Not checked** | The bill is not a posted vendor bill (R1, R4), or it has no checked line (R3).                                                              |
  | **Matched**     | Posted, at least one checked line, and every checked line has excess 0.                                                                     |
  | **On hold**     | Posted and at least one checked line has an excess greater than the quantity released on that line (R17). Unreleased lines have 0 released. |
  | **Released**    | Posted, at least one checked line has excess > 0, and every checked line's excess is ≤ its released quantity.                               |

  The state applies whatever the bill's payment state is. A bill already paid can go _On
  hold_ (for example after a return), which tells the buyer to claim a credit (R22).

- **R12. Draft preview.** On a draft vendor bill each checked line shows received,
  credited, billed to date and excess as if the bill were posted and ranked after every
  posted line of the same PO line. The bill's state stays _Not checked_ until posting.
- **R13. Kept up to date.** The check state and the line figures are correct at the end
  of every transaction that changes one of their inputs:
  - a vendor bill or vendor credit is posted, reset to draft or cancelled;
  - a stock move linked to the PO line is done (a receipt, a return or a backorder);
  - a PO line's manual received quantity changes;
  - a purchase order's `force_received` changes, or a forced order's ordered quantity
    changes (R5);
  - the company's tolerance or _Check service lines_ changes (R39);
  - a release is given or withdrawn (R15–R19).

  A change on one PO line re-evaluates **every** posted vendor bill with a checked line
  on it, not only the bill just posted (R8 moves the excess between bills).

- **R14. Posting is never refused.** The check never stops a bill from being posted,
  reset to draft, cancelled or reconciled. It acts only on payments (sections 6 and 10).

### 4. Release

- **R15. Release a hold.** On a bill _On hold_, a member of the hold-releaser group
  (R40) clicks **Release hold**. A dialog asks for a reason (required text). Blank or
  whitespace-only reasons are refused. On confirm:
  - each checked line's released quantity is set to its current excess;
  - the bill keeps the reason, the releasing user and the date and time;
  - the bill's state becomes _Released_;
  - a note is posted on the bill (R21).
- **R16. Release is per bill.** Release works on one bill at a time. The button is not
  offered in list views.
- **R17. Release covers the excess as it was.** If a line's excess later grows beyond
  its released quantity (another return, an earlier-dated bill posted, a credit
  cancelled), the bill goes back to _On hold_. All its release data (reason, user, date,
  line quantities) is cleared and the note of R21 says why.
- **R18. Release ends when no longer needed.** When a released bill becomes _Matched_ or
  _Not checked_, its release data is cleared. This includes a reset to draft, so a bill
  posted again starts with no release.
- **R19. Put back on hold.** On a _Released_ bill, a hold releaser can click **Hold
  again**. It clears the release data, and the bill becomes _On hold_ (or _Matched_ if
  the excess has meanwhile disappeared).
- **R20. Release data is protected.** The reason, user, date and released quantities are
  read-only in every view. Only R15–R19 change them. A write to them from any other
  path, or a call of the release or hold-again methods by a user outside the group,
  raises an access error.

### 5. Notifications

- **R21. Notes on the bill.** A note (internal, subtype `mail.mt_note`) is posted on the
  bill when its state:
  - becomes _On hold_ (from any state);
  - leaves _On hold_ for _Matched_ or _Not checked_;
  - becomes _Released_ (R15), with the reason;
  - leaves _Released_ because the excess grew (R17) or because of **Hold again** (R19).

  The hold note lists each checked line with excess > 0: product, purchase order,
  received, allowed, billed to date and excess, each with the PO line's unit. No note is
  posted when a draft bill is posted as _Matched_ or _Not checked_.

- **R22. Activity for the buyer.** When a bill becomes _On hold_ and has no open
  activity of the type _Receipt mismatch_ (a `mail.activity.type` this module ships for
  `account.move`), one such activity is scheduled on the bill, due today. It is assigned
  to the buyer (`purchase.order.user_id`) of the order of the first over-billed line (by
  line sequence, then id). If that order has no buyer, it goes to the bill's
  `invoice_user_id`. If there is none either, no activity is scheduled.
- **R23. Activity closed automatically.** When a bill leaves _On hold_ for any state,
  its open _Receipt mismatch_ activities are marked done, with a feedback line naming
  the new state.
- **R24. Messages from background triggers.** When the trigger is not an action on the
  bill itself (a stock move, a PO change, another bill, a setting; R13), the note and
  activity of R21–R23 are still created. They are written with superuser rights, so that
  a warehouse user who cannot read bills can still validate a receipt or a return.

### 6. Community payment registration (core module)

- **R25. Register payment refused.** "Register Payment" and "Pay" on vendor bills
  (`action_register_payment`, `action_force_register_payment`) refuse, with a user
  error, any selection that contains a bill _On hold_. The error names every held bill
  in the selection and says that it bills more than was received. Nothing is opened, and
  no payment is created for the other bills in the selection.
- **R26. Same from journal items.** Opening the payment registration wizard
  (`account.payment.register`) on journal items refuses any selection containing a
  payable line of a bill _On hold_, with the same error.
- **R27. Released and matched bills pay normally.** Bills _Matched_, _Released_ or _Not
  checked_ behave exactly as without the module.
- **R28. Independent of the manual block.** The check never reads or writes
  `payment_state`. A bill can be both _On hold_ and blocked by Community's manual block;
  Community's own refusal still applies. Releasing a hold does not lift a manual block,
  and lifting a manual block does not release a hold (our design, see Q2).
- **R29. What a hold does not stop.** A hold does not prevent:
  - reconciling the bill with an existing payment, credit or bank statement line;
  - payments created from the Payments menu without going through the bill;
  - journal entries.

  The hold controls payment proposals, not the ledger.

- **R30. Bills list action.** The "Register Payment" action from the vendor bills list
  follows R25.
- **R31. Install on existing data.** Installing the module computes the check state of
  every existing posted vendor bill in every company. No notes or activities are created
  during installation (R21 and R22 apply only to changes after it). Uninstalling removes
  the hold, and every bill can be paid again.

### 7. Screens (core module)

- **R32. Status on the bill.** The vendor bill form shows the field **Receipt check** as
  a badge on posted vendor bills whose state is not _Not checked_: _Matched_ green, _On
  hold_ red, _Released_ orange. It sits next to the payment reference, in the bill's
  main information group.
- **R33. Banner.** A bill _On hold_ shows a red alert at the top of the form: "Payment
  on hold: this bill charges more than has been received. See the Receipt check tab." A
  _Released_ bill shows a yellow alert: "Hold released by {user} on {date}: {reason}".
- **R34. Receipt check tab.** A vendor bill with at least one checked line (draft or
  posted) has a **Receipt check** tab with one row per checked line and these columns:
  purchase order, product, the order's receipt status (`receipt_status` of
  `purchase_reception_status`), ordered (`product_qty`), received (R5), credited (R6),
  billed to date (R8), excess (R9), released (R15), and unit (the PO line's). Rows with
  excess > released are shown in red. The tab is read-only.
- **R35. Buttons.** **Release hold** shows only on bills _On hold_ and **Hold again**
  only on bills _Released_, both only to the hold-releaser group (R40).
- **R36. Vendor bills list and search.** The vendor bills list has a **Receipt check**
  column (badge, shown by default, optional). The search view has the filters **On
  receipt hold** (`On hold`) and **Receipt hold released** (`Released`), and a group-by
  on the check state.
- **R37. Recheck action.** An action **Recheck receipts** on vendor bills (list and
  form, for accounting administrators) re-runs the check on the selected bills and posts
  notes and activities per R21–R23 for any state change. It exists for data imported or
  changed outside the ORM.

### 8. Settings and security (core module)

- **R38. Company settings.** In Accounting settings, under vendor payments, an
  accounting administrator sets per company:

  | Setting                    | Type                | Default | Rule                                          |
  | -------------------------- | ------------------- | ------- | --------------------------------------------- |
  | Over-billing tolerance (%) | decimal, 2 decimals | 0.00    | 0 ≤ value ≤ 100; otherwise a validation error |
  | Check service lines        | boolean             | off     | R2 point 4                                    |

- **R39. Changing a setting rechecks.** Saving a new value of either setting re-runs the
  check on every posted vendor bill of that company whose `payment_state` is `not_paid`,
  `partial` or `blocked`. Notes and activities follow R21–R23. Paid, in-payment and
  reversed bills keep their state until their next trigger or R37.
- **R40. Hold-releaser group.** The module adds the group **Release receipt holds** in
  the Accounting category. `account.group_account_manager` implies it. No other group
  implies it.
- **R41. Who sees what.** Every user who can read vendor bills sees the check state, the
  banner and the tab. Only the hold-releaser group sees the release buttons (R35).
- **R42. Multi-company.** Each bill uses the settings of its own company. The check
  reads only PO lines, bills and credits of that company.

### 9. Packaging (both modules)

- **R43. Manifests.** Version `19.0.1.0.0`, licence `LGPL-3`, author
  `open-erp-suite contributors`, `development_status` `Beta`, dependencies as in §0.1.
  The glue module has `auto_install: True`. Both follow the OCA layout in `AGENTS.md`
  rule 14 and carry a `CLEANROOM.md`.
- **R44. Spanish.** Each module ships `i18n/es.po` with every string it adds. The
  intended translations of the main labels are in the Data section. Do not use
  "retención" or "retenida": in Dominican accounting those words mean tax withholding.

### 10. Payment orders (glue module `account_bill_receipt_match_payment_batch`)

- **R45. Add to Payment Order refused.** `account.move.create_account_payment_line`
  called on a selection containing a bill _On hold_ refuses with a user error naming
  every held bill. No payment line is created for **any** bill of the selection, and no
  payment order is created (our design, see Q4).
- **R46. Button hidden.** The bill form's **Add to Payment Order** button is hidden on
  bills _On hold_.
- **R47. Line-selection wizard.** In the payment order's line-selection wizard
  (`account.payment.line.create`), the candidate journal items exclude the payable lines
  of bills _On hold_. Released, matched and unchecked bills are proposed as before.
- **R48. Direct creation refused.** Creating an `account.payment.line`, or changing its
  `move_line_id`, so that it points at a journal item of a bill _On hold_ raises a
  validation error naming the bill.
- **R49. Confirming an order.** Confirming a payment order (`draft2open`) when any of
  its lines points at a bill that is _On hold_ at that moment raises a user error
  listing each such payment line's reference and bill. The order stays draft, and no
  payment or lot is created. This catches bills that went on hold after they were added.
- **R50. Bills already in an order.** When a bill becomes _On hold_ while it has payment
  lines in orders, the note of R21 also lists those orders and their states. For orders
  that are confirmed, file generated or uploaded, it adds that the payment may already
  be on its way to the bank and should be checked. The module changes nothing in those
  orders (our design).

## Data

All names are our design. "Stored" means a database column.

### `account.move` (extended by `account_bill_receipt_match`)

| Field                     | Type                                                                        | Stored | Notes                                                 |
| ------------------------- | --------------------------------------------------------------------------- | ------ | ----------------------------------------------------- |
| `receipt_check_state`     | selection `none` / `matched` / `hold` / `released`, default `none`, indexed | yes    | R11. Labels: Not checked, Matched, On hold, Released. |
| `receipt_release_reason`  | text                                                                        | yes    | R15. Read-only.                                       |
| `receipt_release_user_id` | many2one `res.users`                                                        | yes    | R15. Read-only.                                       |
| `receipt_release_date`    | datetime                                                                    | yes    | R15. Read-only.                                       |
| `receipt_check_line_ids`  | one2many to `account.move.line`, domain: checked lines                      | no     | Feeds the tab (R34).                                  |

### `account.move.line` (extended)

| Field                        | Type                                                          | Stored | Notes                             |
| ---------------------------- | ------------------------------------------------------------- | ------ | --------------------------------- |
| `receipt_checked`            | boolean                                                       | yes    | R2.                               |
| `receipt_received_qty`       | float, "Product Unit"                                         | no     | R5, in the PO line's unit.        |
| `receipt_credited_qty`       | float                                                         | no     | R6.                               |
| `receipt_billed_to_date_qty` | float                                                         | no     | R8 (or R12 for drafts).           |
| `receipt_excess_qty`         | float                                                         | yes    | R9. Drives `receipt_check_state`. |
| `receipt_released_qty`       | float, default 0                                              | yes    | R15, R17. Read-only.              |
| `receipt_uom_id`             | many2one `uom.uom`, related to the PO line's `product_uom_id` | no     | Unit for the tab.                 |

### `res.company` and `res.config.settings`

| Field                         | Type                   | Notes |
| ----------------------------- | ---------------------- | ----- |
| `receipt_match_tolerance`     | float, default 0.0     | R38   |
| `receipt_match_check_service` | boolean, default False | R38   |

Settings expose both as related fields.

### Other records

| Record                           | XML id (our design)                                                  | Notes                                                                |
| -------------------------------- | -------------------------------------------------------------------- | -------------------------------------------------------------------- |
| Group "Release receipt holds"    | `account_bill_receipt_match.group_receipt_hold_release`              | R40. Implied by `account.group_account_manager`.                     |
| Activity type "Receipt mismatch" | `account_bill_receipt_match.mail_activity_receipt_mismatch`          | R22. `res_model` `account.move`, category default, icon `fa-truck`.  |
| Release dialog                   | transient model `account.bill.receipt.release` (`move_id`, `reason`) | R15.                                                                 |
| Server action "Recheck receipts" | `account_bill_receipt_match.action_recheck_receipts`                 | R37. Bound to `account.move`, group `account.group_account_manager`. |

### Implementation notes (informative)

- `receipt_excess_qty` and `receipt_check_state` fit stored computes with dependencies
  on `purchase_line_id.qty_received`, `purchase_line_id.order_id.force_received`, the
  state, date, quantity and unit of the other bill and credit lines of the same PO line
  (`purchase_line_id.invoice_lines.*`), `receipt_released_qty` and the company settings.
  Notes and activities (R21–R23) should be produced by comparing old and new states in a
  hook (for example in `write`/`_post`, or a post-flush recompute listener), not inside
  compute methods.
- R31 needs an initial computation without side effects (a `post_init_hook` or a context
  key that R21–R23 honour).

### Labels and intended Spanish (R44)

| English                                                                                    | Spanish                                                                                    |
| ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------ |
| Receipt check                                                                              | Control de recepción                                                                       |
| Not checked / Matched / On hold / Released                                                 | Sin control / Conforme / Pago detenido / Detención liberada                                |
| Release hold / Hold again                                                                  | Liberar pago / Detener de nuevo                                                            |
| Payment on hold: this bill charges more than has been received. See the Receipt check tab. | Pago detenido: esta factura cobra más de lo recibido. Vea la pestaña Control de recepción. |
| Hold released by {user} on {date}: {reason}                                                | Detención liberada por {user} el {date}: {reason}                                          |
| Over-billing tolerance (%) / Check service lines                                           | Tolerancia de sobrefacturación (%) / Controlar líneas de servicio                          |
| Release receipt holds (group) / Receipt mismatch (activity)                                | Liberar pagos detenidos por recepción / Recepción no conforme                              |
| On receipt hold / Receipt hold released (filters) / Recheck receipts (action)              | Detenidas por recepción / Detenciones liberadas / Revisar recepciones                      |

## Acceptance tests

### Common fixture

All data is fictional.

- Company **Ferretería Modelo Demo SRL**, RNC `199900049`, currency DOP, tolerance 0.00,
  _Check service lines_ off. One warehouse with Community's default one-step receipt.
- Vendor **Suministros Ficticios del Caribe SRL**, RNC `199900014`. Second vendor
  **Distribuidora Imaginaria SRL**, RNC `199900022`.
- Users:
  - **Ana Compras**: purchase user, inventory user;
  - **Luis Cuentas**: billing user (`account.group_account_invoice`);
  - **Marta Contraloría**: accounting administrator (so in the hold-releaser group);
  - **Pedro Almacén**: inventory user only.
- Products:
  - **P1** "Saco de cemento 42.5 kg": goods (`type = 'consu'`, storable), unit Units,
    control policy on received quantities, cost 410.00;
  - **P2** "Tubo PVC 1/2 pulgada": goods, storable, unit Units, control policy on
    ordered quantities, cost 85.00;
  - **P3** "Servicio de instalación de tuberías": service, unit Units, control policy on
    ordered quantities, cost 15,000.00.
- Unless stated, a purchase order is to the first vendor, its buyer is Ana, and it is
  confirmed. "Receive n" means validating the receipt with done quantity n (creating a
  backorder for the rest). "Return n" means a return picking of n units from that
  receipt to the vendor, validated (`to_refund` true). Bills are created with
  Community's **Create Bill** on the order and then edited as stated, with
  `invoice_date` as given (default 2026-11-02).

### Tests

1. **(R2, R5, R8, R9, R11, R13, R21, R22, R23) Bill before receipt, then goods arrive.**
   PO-01: P2 × 100 at 85.00. Create the bill (100 proposed because of the "on ordered"
   policy) and post it as Luis.
   - Expected: state _On hold_. The line shows received 0.00, credited 0.00, billed to
     date 100.00, excess 100.00, unit Units. One open _Receipt mismatch_ activity
     assigned to Ana, due today. A note lists "Tubo PVC 1/2 pulgada", PO-01, received
     0.00, allowed 0.00, billed 100.00, excess 100.00 Units.
   - Pedro receives 60. Expected: still _On hold_, excess 40.00, still exactly one open
     activity, and no new note (the state did not change).
   - Pedro receives the backorder of 40. Expected: _Matched_, excess 0.00, the activity
     is done (no open _Receipt mismatch_ activity), and a note says the bill is matched.

2. **(R2, R9, R11, R12, R14, R34) Edited quantity on an "on received" bill.** PO-02: P1
   × 200 at 410.00. Receive 150. Create the bill: 150 proposed.
   - While draft, the Receipt check tab shows ordered 200.00, received 150.00, billed to
     date 150.00, excess 0.00. State _Not checked_.
   - Post. Expected: _Matched_. No note about the check is posted.
   - Reset to draft and set the quantity to 160. Expected while draft: billed to date
     160.00 and excess 10.00 (the preview of R12), state _Not checked_.
   - Post. Expected: _On hold_, excess 10.00, posting succeeded (R14).

   This bill is called **H** in later tests (amount 65,600.00 before tax).

3. **(R25, R26, R27, R28, R30) Payment registration.** H from test 2 (_On hold_), and M:
   PO-03 P1 × 10, receive 10, bill 10, posted, _Matched_.
   - `H.action_register_payment()` raises a user error containing H's name.
   - `(H + M).action_force_register_payment()` raises the same error. No
     `account.payment` exists afterwards for M.
   - `M.action_register_payment()` returns the wizard action, and registering the
     payment works.
   - Selecting H's payable journal item and opening `account.payment.register` on it
     raises the error.
   - A new bill M2 (PO-04 P1 × 5, receive 5, bill 5, _Matched_):
     `M2.action_toggle_block_payment()` sets `payment_state` to `blocked`, and
     `receipt_check_state` stays `matched`. H's `payment_state` is still `not_paid`.

4. **(R8, R9, R10, R11, R13) Allocation between bills and a cancelled bill.** PO-05: P1
   × 50, receive 50.
   - Bill A, invoice date 2026-11-10, quantity 50, posted. Expected: A _Matched_.
   - Bill B, 2026-11-12, quantity 20, posted. Expected: B _On hold_ with excess 20.00,
     and A still _Matched_.
   - Bill C, 2026-11-05, quantity 10, posted. Expected: C _Matched_ (billed to date
     10.00), A _On hold_ (billed to date 60.00, excess 10.00), B _On hold_ (billed to
     date 80.00, excess 20.00). A gets a hold note and an activity.
   - Reset C to draft and cancel it. Expected: C _Not checked_, A _Matched_ (its
     activity done), B _On hold_ excess 20.00.

5. **(R2, R6, R10) Two lines and a negative line on one bill.** PO-06: P1 × 30,
   receive 30. One bill with three lines on the same PO line: sequence 10 quantity 20,
   sequence 20 quantity 15, sequence 30 quantity −5. Post. Expected: line 1 excess 0.00,
   line 2 billed to date 35.00 and excess 0.00 (allowed 30 + 5 credited = 35.00), line 3
   excess 0.00. State _Matched_. Then change, through a reset to draft, line 3 to −4 and
   post. Expected: line 2 excess 1.00, state _On hold_.

6. **(R5, R6, R13) Return and vendor credit.** PO-07: P1 × 100, receive 100, bill 100,
   posted, _Matched_.
   - Return 30. Expected: received 70.00, bill _On hold_, excess 30.00.
   - Reverse the bill with a credit for 30 units (credit line linked to the PO line,
     quantity 30), posted. Expected: bill _Matched_ (allowed 70 + 30 = 100.00). The
     credit's own state is _Not checked_.
   - Reset the credit to draft. Expected: the bill is _On hold_ again, excess 30.00.

7. **(R6, R9) Unit conversion.** PO-08: P2 in the PO line unit "Pack of 6" (activate the
   unit if needed), 10 packs at 480.00. Receive 10 packs. Bill with one line linked to
   the PO line, unit Units, quantity 63. Expected: the tab shows billed to date 10.50,
   received 10.00, excess 0.50, unit "Pack of 6"; state _On hold_. With quantity 60
   instead: excess 0.00, _Matched_.

8. **(R5) Order forced as received.** PO-09: P1 × 100, receive 95. Bill 100, posted.
   Expected: _On hold_, excess 5.00. A purchase manager locks PO-09 and sets
   `force_received`. Expected: received 100.00, the bill _Matched_. Unset
   `force_received`. Expected: _On hold_, excess 5.00.

9. **(R7, R38, R39) Tolerance.** Set the tolerance to 2.00.
   - PO-10: P1 × 100, receive 100, bill 102. Expected: _Matched_ (allowed 102.00).
   - PO-11: P1 × 100, receive 100, bill 103. Expected: _On hold_, excess 1.00.
   - Set the tolerance to 3.00 and save. Expected: PO-11's bill _Matched_ with no other
     change, and its activity done.
   - Saving 100.01 or −1 raises a validation error.
   - PO-12: P2 × 10, nothing received, bill 10. Expected: _On hold_, excess 10.00 (no
     tolerance on a zero receipt).

10. **(R2, R3, R38, R39) Services.**
    - PO-13: P3 × 1. Bill 1, posted. Expected: _Not checked_ and no Receipt check tab.
    - Turn _Check service lines_ on. Expected: that bill _On hold_, excess 1.00.
    - Set PO-13's line received quantity to 1. Expected: _Matched_.
    - Turn the setting off. PO-14: P1 × 10 and P3 × 1; receive 10; one bill with both
      lines. Expected: _Matched_, and the tab shows only the P1 row.

11. **(R2, R3) Lines without a purchase order.** A bill to Distribuidora Imaginaria with
    one P1 line of 5 and no PO link: _Not checked_. A bill for PO-15 (P1 × 10,
    receive 10) with the linked line of 10 plus an extra unlinked P1 line of 5:
    _Matched_, and the tab has one row.

12. **(R15, R16, R17, R18, R19, R20, R35, R40) Release.** Start from H (test 2, excess
    10.00).
    - As Luis: the Release hold button is not in the form, and calling the release
      method raises an access error. Writing `receipt_release_reason` raises an access
      error.
    - As Marta: Release hold with reason " " is refused. With reason "El proveedor
      emitirá nota de crédito por 10 sacos." the bill becomes _Released_, the line's
      released quantity is 10.00, release user Marta, the activity is done, a note shows
      the reason, and `H.action_register_payment()` now returns the wizard.
    - Return 5 from PO-02's receipt. Expected: excess 15.00, state _On hold_, reason,
      user, date and released quantity cleared, a note says the release was withdrawn
      because the excess grew, and a new activity is assigned to Ana.
    - Marta releases again (same reason), then clicks Hold again. Expected: _On hold_,
      release data cleared.

13. **(R18) Reset clears the release.** Release H as in test 12, then reset H to draft.
    Expected: _Not checked_, release data empty. Post it again. Expected: _On hold_ and
    a new activity.

14. **(R11, R22) Paid bill goes on hold.** PO-16: P1 × 20, receive 20, bill 20, posted
    and fully paid through Register Payment. Return 4. Expected: _On hold_, excess 4.00,
    activity for Ana. `payment_state` unchanged.

15. **(R22) Activity fallbacks.** PO-17 with no buyer: P2 × 1, bill 1 with
    `invoice_user_id` Luis. Expected: activity for Luis. A second bill with neither: _On
    hold_, and no activity.

16. **(R24) Background trigger by a user who cannot read bills.** Repeat the first two
    steps of test 6, with the return validated by Pedro. Expected: no access error, the
    bill goes _On hold_, and its hold note and activity exist.

17. **(R31) Install-time computation.** With a posted bill whose `receipt_check_state`
    was cleared by SQL to `none` and whose lines' `receipt_excess_qty` were set to 0,
    call the module's post-init hook. The bill is set up like H (P1 × 200 ordered, 150
    received, 160 billed). Expected: state `hold` and excess 10.00, and no new message
    or activity on the bill.

18. **(R37) Recheck action.** Same broken bill as test 17. Run **Recheck receipts** on
    it as Marta. Expected: _On hold_, and a hold note and activity exist.

19. **(R42) Multi-company.** A second company **Sucursal Demo Norte SRL**, RNC
    `199900032`, tolerance 5.00. A bill there for 104 units against 100 received:
    _Matched_. The same quantities in the first company (tolerance 0): _On hold_.

20. **(R45–R50) Payment orders** (glue module installed). On the bank journal "Banco
    Demo DOP", an outbound payment method line "Transferencia DOP" with
    `payment_order_ok` true and no bank account required. The vendor's bills use it as
    their preferred payment method.
    - `H.create_account_payment_line()` raises a user error naming H.
      `(H + M3).create_account_payment_line()`, where M3 is a _Matched_ bill (PO-18, P1
      × 10, receive 10, bill 10), raises the same error, and no `account.payment.line`
      and no `account.payment.order` were created.
    - `M3.create_account_payment_line()` creates a line in a new draft order O1.
    - The bill form hides **Add to Payment Order** on H and shows it on a matched bill.
    - Draft order O2, line-selection wizard filtered on the vendor: the candidate
      journal items contain the payable line of a matched bill M4 (PO-19, P1 × 8,
      receive 8, bill 8) and not H's.
    - Creating `account.payment.line` with `order_id` O2 and `move_line_id` H's payable
      line raises a validation error naming H.
    - Add M4's payable line to O2 through the wizard, then return 2 from PO-19. M4 goes
      _On hold_, and its note names O2 (draft). `O2.draft2open()` raises a user error
      naming M4 and the payment line. O2 is still draft, with no `account.payment` and
      no lot.
    - M5 (PO-20, P1 × 6, receive 6, bill 6) is added to a new draft order O3 through the
      wizard, and O3 is confirmed (open). Return 1 from PO-20. M5 goes _On hold_. Its
      note names O3 as confirmed and warns that the payment may be on its way. O3 is
      still open and its payments are unchanged.
    - Marta releases H. `H.create_account_payment_line()` now succeeds.

21. **(R32, R33, R34, R35, R36) Browser tour** (`HttpCase`, as Marta). Open Accounting ›
    Vendors › Bills, apply the **On receipt hold** filter, and open H. The red banner
    and the badge "On hold" are visible. Open the **Receipt check** tab: the row for
    "Saco de cemento 42.5 kg" shows excess 10.00 in red. Click **Release hold**, type
    the reason, and confirm. The badge reads "Released", the yellow banner shows the
    reason, and **Hold again** is visible.

22. **(R44) Spanish.** With Spanish installed, a user with language `es_DO` sees the
    states "Sin control", "Conforme", "Pago detenido" and "Detención liberada". The
    module's `es.po` contains no msgstr with "retenc" or "retenid".

## Integrations

None. No external service or protocol.

## Out of scope

- **Price and amount checks** (billed unit price against the PO price, or totals): only
  quantities are compared. A price-variance hold would be a separate module.
- **Over-receipt**: when more was received than ordered, billing up to the received
  quantity is accepted. Comparing bills with the ordered quantity is not done.
- **Bills without a purchase order** and bill lines not linked to a PO line: never held
  (R3). See Q8.
- **Blocking reconciliation, manual payments or journal entries** (R29).
- **Line-level forcing** from `purchase_reception_status_line` (purchase-workflow): it
  is not a dependency. Only the order-level `force_received` counts (R5). (On 19.0 that
  module reads the precision name "Product Unit of Measure", which Community 19.0
  renamed to "Product Unit". That is another reason not to depend on it now.)
- Customer invoices against deliveries.
- OCA `account_payment_order` (bank-payment): it cannot be installed together with
  `account_payment_batch_oca`, and the suite pins the latter. A glue module for it could
  follow the same R45–R50 if ever needed.
- Changing Community's or OCA's own payment-state computation.

## Open questions

Each has a default, so implementation can start now.

- **Q1. One module or two?** The issue names one module. This spec splits the
  payment-order part into the auto-installed glue module
  `account_bill_receipt_match_payment_batch`, so the core needs only Purchase and
  Accounting. _Default: two modules as in §0.1._
- **Q2. Use Community's manual block instead of our own state?** Setting
  `payment_state = 'blocked'` would reuse Community's refusals and the existing wizard
  filter. But that value freezes the payment-state computation (a partly paid bill would
  no longer show "Partial"), and it would mix automatic and manual blocks. _Default: our
  own state, independent of the manual block (R28)._
- **Q3. Which bill uses up the received quantity first?** R8 ranks by invoice date, then
  creation. An earlier-dated bill posted late can push a later-dated, already matched
  bill on hold (test 4). The alternative is posting order, which Community does not
  store as a timestamp. _Default: invoice date, then id._
- **Q4. Partial selections.** When **Add to Payment Order** is used on many bills and a
  few are on hold, should it refuse everything (R45) or skip the held ones and report
  them? _Default: refuse everything, so that nobody misses a held bill._
- **Q5. Who may release?** _Default: a dedicated group implied by Accounting
  administrators (R40)._ Should purchase managers also get it?
- **Q6. Paid bills.** R11 puts paid bills on hold too, to prompt a credit claim. Should
  paid bills instead stay as they are? _Default: as written._
- **Q7. Tolerance basis.** R7 applies the percentage to the received quantity, so
  nothing can be billed before something arrives. Should it apply to the ordered
  quantity instead? _Default: received quantity._
- **Q8. Goods bills with no purchase order.** Should a company option hold goods bills
  that are not linked to any PO? _Default: no (out of scope)._
