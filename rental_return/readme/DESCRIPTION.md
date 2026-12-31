Returns of rented items, for the rental orders of `rental_base`:

- a due moment for each rental: its end date at the company's return cut-off time, in
  the rental time zone;
- the quantities delivered, returned, lost, sold and still pending, and a return status
  that follows partial returns;
- a list of overdue returns, and reminders by email a number of days after the due date;
- a wizard to record returns, damaged items and lost items, with stock moves done for
  you;
- extensions agreed after the due date;
- rental charges (late return, damage, loss, other) that a manager reviews, waives or
  invoices, without changing the order's figures;
- per-company legal settings for the tax treatment of deposits and charges, with no
  default and a log of every choice.

`rental_late_fee` and `rental_deposit` build on this module.
