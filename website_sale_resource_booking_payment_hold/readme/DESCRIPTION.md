Some online payments take time to be confirmed: a crypto payment, for example,
waits for confirmations on its network. A booking sold in the shop is only held
for a short time (the bookable product's pre-booking timeout), so without this
module the booking can be released while the payment is still being confirmed,
and the payment then confirms an order whose booking is gone.

This module, which works with any payment provider:

- holds the shop order's bookings again for the product's timeout when the
  customer starts a payment;
- holds them longer while the payment is pending, for the number of hours set on
  the payment provider (24 hours by default for BTCPay Server providers, 0 for the
  others);
- changes nothing when the payment is cancelled or fails: the bookings are
  released when their hold ends, and the slot is free for other customers;
- when a payment confirms an order whose booking was already released, posts a
  note on the order and gives its salesperson an activity to reschedule the
  appointment or refund the payment. The order stays confirmed.
