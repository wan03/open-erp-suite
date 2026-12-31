1. On a customer contract template, or a contract, turn on *Send a payment
   link with each invoice*.
2. The scheduled contract invoicing queues each new invoice. The hourly job
   *Contracts: charge saved payment methods* posts it and emails the customer
   the invoice with a link to pay it. The contract's **Charges** button lists
   the attempts, with the mode *Payment link* and the outcome *Link sent*.
3. **Send payment link** on the contract sends a new link for each open
   invoice; the newer link replaces the earlier one.
4. Reminders and the unpaid check run with the daily job *Contracts: pending
   charges and unpaid contracts*. A contract on hold gets no link and no
   reminder.
5. The customer sees the open invoices on the contract's portal page and pays
   each with **Pay**.
