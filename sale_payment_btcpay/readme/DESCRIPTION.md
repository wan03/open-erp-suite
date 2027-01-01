Crypto payments of online quotations and sale orders through a BTCPay Server provider,
on top of `payment_btcpay_coins`:

- the portal page of a quotation offers the coins allowed at the place «Cotizaciones y
  pedidos en el portal», for the amount the page asks for (full amount or down payment),
  with the coins' minimum and maximum;
- while a crypto payment of an order is being confirmed by the network, the order is not
  to be paid again: the portal hides the pay button, tells the customer that no second
  payment is needed, and refuses any new payment of the order;
- signing a quotation while its crypto payment confirms does not confirm it;
- cancelling an order whose crypto payment is being confirmed leaves a note for the
  staff; if the payment is confirmed later, a review tells them;
- when a crypto payment is confirmed but its order refuses to be confirmed, the payment
  is still booked and a review gives the reason.

The module is installed automatically with `sale` and `payment_btcpay_coins`. Shop
orders are handled by `website_sale_payment_btcpay`.
