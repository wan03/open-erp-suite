1. On a customer contract with *Charge automatically*, choose the customer's
   *Payment method*. Billing users who cannot edit contracts use **Change payment
   method**. Customers save cards at `/my/payment_method` (or by paying an invoice
   online) and choose one on the contract's portal page.
2. The scheduled contract invoicing queues each new invoice. The hourly job *Contracts:
   charge saved payment methods* posts and charges it. The contract's **Charges** button
   lists the attempts; *Invoicing ▸ Customers ▸ Automatic charges* lists them all.
3. If a charge is declined, it is retried as configured and the customer is emailed.
   When the retries run out, the contract shows a warning and its responsible user gets
   an activity.
4. If the outcome of a charge is unknown (no answer from the provider), the contract's
   charges are put on hold. Check at the provider whether money was taken, register the
   payment if it was, then click **Resume automatic charges** and confirm. Resuming
   cancels the unanswered charges and charges again the invoices that are still open.
   Billing users can also put charges on hold by hand.
5. On a posted invoice of a contract with a usable payment method, **Charge saved
   payment method** queues a charge at once. Invoices made with the contract's manual
   *Create invoices* button are not charged automatically; use this button for them.
