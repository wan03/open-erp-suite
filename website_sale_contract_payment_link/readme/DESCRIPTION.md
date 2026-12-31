Contract products sold in the online shop when their contract is paid by a link sent
with each invoice (`contract_payment_link`), for customers who pay with a method that
cannot be saved: a bank transfer, crypto, a wallet.

- A cart whose contract products all belong to templates set to *Send a payment link
  with each invoice* does not have to save a payment method. Every published provider is
  offered, including those that cannot save payment methods.
- The product page, the cart line and the checkout summary of such a product say that
  each period is paid with a link sent by email.
- The contract created when the payment is confirmed is paid by link, like its template,
  and has no saved payment method; its first period is invoiced and paid at checkout, as
  `website_sale_contract` does. Later invoices are sent with a payment link.

A cart with a product whose template charges a saved payment method works as before: the
payment method is saved at checkout, even when the cart also holds link-paid products.

The module installs itself when `website_sale_contract` and `contract_payment_link` are
both installed.
