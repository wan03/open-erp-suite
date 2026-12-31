Crypto payments in the web shop through a BTCPay Server provider, on top of
`sale_payment_btcpay`:

- orders that have a website are paid at the place «Tienda en línea», also when the
  customer pays them later from the portal: the shop's payment step offers the coins
  allowed there, for the amount of the cart, with the coins' minimum and maximum;
- the order confirmation page of the shop says, in the customer's language, where the
  crypto payment stands (confirming on the network, confirmed, expired, incomplete...)
  instead of the provider's fixed messages;
- while the crypto payment of a shop order is being confirmed, the shop refuses a
  second payment of the order.

The module is installed automatically with `website_sale` and `sale_payment_btcpay`.
