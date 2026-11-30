Compares each posted vendor bill, line by line, with what was received on the
linked purchase order lines. A bill that charges more than has arrived (after
returns to the vendor, vendor credits and an optional tolerance) is put **on
hold**: it cannot be paid through payment registration until the goods arrive,
a credit is posted, or a member of the *Release receipt holds* group releases
it with a written reason.

Each vendor bill gets a *Receipt check* state (Not checked, Matched, On hold,
Released). When several bills share a purchase order line, older bills (by bill
date) use up the received quantity first, so the bill that goes over is the one
held. The buyer gets a *Receipt mismatch* activity and the bill's chatter
explains each change.

The hold acts on payment proposals only. Bills are always posted, and
reconciling a bill with an existing payment, credit or bank statement line is
not blocked. The hold is independent of the manual payment block of vendor
bills.

The companion module `account_bill_receipt_match_payment_batch` (installed
automatically with OCA `account_payment_batch_oca`) keeps held bills out of
payment orders.
