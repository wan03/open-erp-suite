Lets a salesperson ask for payment straight from an opportunity, with the charges of
`payment_charge_request`.

**Cobrar** on an opportunity proposes its customer and its name as the concept. When the
opportunity has exactly one open quotation or order, the charge is made for that order
(its amount, currency and customer, and "Cotización S00010" or "Pedido S00010" as the
concept unless the salesperson typed another), and Community confirms and invoices the
order as for any order charge. When the opportunity has no customer yet, Community makes
one from the opportunity's contact details when the link is created.

The opportunity shows what its charges brought in: a **Cobros** smart button with the
number of charges and the amount collected, the field **Cobrado** under the expected
revenue, the same amount on the kanban card and as an optional column of the list, and
a filter for opportunities with open charges. Charges made from a quotation of the
opportunity count too. The amount collected is in the company's currency, each payment
converted at the rate of its date, and goes down with refunds.

The notes of the charges reach the opportunity's chatter, and the follow-up task of a
paid charge is put on the opportunity.

A sales team can name a **stage on payment**: when a charge of one of its opportunities
is paid in full, the opportunity moves forward to that stage (never backwards). A won
stage marks the opportunity as won through Community's own logic.
