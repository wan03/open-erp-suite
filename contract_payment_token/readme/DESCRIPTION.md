Automatic charging of OCA contracts with a saved payment method (a Community payment
token):

- contract templates and contracts get a **Charge automatically** option, and customer
  contracts a **Payment method**; only a payment method of the customer, of the
  contract's company, whose provider is active, allows saved payment methods and does
  not capture manually can be chosen;
- each invoice that the scheduled contract invoicing creates is queued; an hourly job
  posts it, then charges the payment method through Community's payment framework, and
  the payment is reconciled with the invoice;
- declined charges are retried a set number of times, days apart; the customer gets an
  email each time, and once the retries run out the contract is marked as failing and
  the responsible user gets an activity; a contract left unpaid can be terminated
  automatically after a set number of days;
- a charge whose outcome is unknown puts the contract's charges on hold until a billing
  user checks at the provider and resumes them;
- a **Charge saved payment method** button on posted invoices;
- on the contract's portal page the customer sees and changes the payment method;
- every attempt is recorded, with its outcome and reason.

Charging works with any Community provider that can save payment methods.
