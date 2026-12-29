1. Make a service product a contract product (OCA `product_contract`): choose its
   contract template, invoicing rule and interval, pre-paid invoicing, its term or its
   renewal, and the start-date method *Manual*. Publish it on the website.
2. To charge later invoices automatically, turn on *Charge automatically* on the
   contract template (`contract_payment_token`) and publish a payment provider that can
   save payment methods.
3. The customer adds the product to the cart, signs in at checkout and pays. The order
   is confirmed, the contract is created with the saved payment method, and its first
   invoice is posted and paid. The confirmation page links to the contract.
4. If the first invoice cannot be made (for example, a posting check fails), the order
   still gets its contract; the salesperson gets an activity and the order a message
   with the error. Invoice the contract by hand to reconcile the payment.
5. If the payment and the invoices linked to it differ (for example, with the
   automatic invoice setting off, the order's other products are not invoiced), the
   order gets a message with the difference, which stays on the customer's account.
