Glue between `account_bill_receipt_match` and OCA `account_payment_batch_oca`,
installed automatically when both are present. Vendor bills on receipt hold
(they charge more than was received) stay out of payment orders:

- *Add to Payment Order* refuses a selection that contains a held bill, and the
  button is hidden on held bills;
- the payment order's line-selection wizard does not propose their journal
  items;
- a payment line cannot point at a held bill;
- a payment order cannot be confirmed while one of its lines pays a bill that
  went on hold after it was added.

When a bill goes on hold while it is already in payment orders, the note on the
bill names those orders and warns when one is already confirmed, since the
payment may be on its way to the bank. Those orders are not changed.
