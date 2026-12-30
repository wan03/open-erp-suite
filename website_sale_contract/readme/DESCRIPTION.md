Sell OCA contract products in the online shop. The customer buys a contract the way they
buy any product, and pays its first period at checkout:

- the product page, the cart and the checkout summary say how often the contract is
  invoiced, how long it runs or how it renews, and whether later invoices are charged to
  the payment method saved at checkout;
- the shop refuses contract products it cannot sell online (post-paid, not starting on
  the day of purchase, or on a website without customer accounts) with a message;
- a visitor whose cart holds a contract product signs in or signs up before checkout, so
  that they can see the contract and manage its payment method later;
- when the contract's template charges automatically, the checkout saves the payment
  method: only providers that can save payment methods, and do not capture manually, are
  offered, and express checkout is not;
- when the payment confirms the order, the contract starts that day, is created even if
  the company does not create contracts at order confirmation, gets the saved payment
  method, and its first period is invoiced by the contract, posted and reconciled with
  the payment;
- the order's own invoice never includes the contract products, so the first period is
  billed once;
- the confirmation page and the order's portal page link to the new contracts.

Later invoices are charged by `contract_payment_token`.
