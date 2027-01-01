This module lets customers pay a point of sale order or a self-order with the crypto
coins of a BTCPay Server provider (`payment_btcpay_coins`), through Community's online
payment of the point of sale (`pos_online_payment`), and tells the cashier and the
customer what is happening while the network confirms the payment:

- the pay page of an order offers the coins of the place "point of sale" or, for an
  order made on a kiosk or on the customer's phone, "self-order"; by default these are
  the coins that confirm quickly (Bitcoin Lightning and the USDT networks), not Bitcoin
  on-chain, USDT on Ethereum or Monero;
- while the network confirms a payment, the customer's phone shows a page that waits and
  reloads itself until the payment is confirmed, cancelled or refused, instead of an
  error;
- the till's waiting popup says that the customer paid and the network is confirming, or
  that the crypto payment expired without money, and goes on waiting; the self-order
  kiosk sees the payment as in progress, not as failed;
- a payment that is confirmed after its order was deleted, cancelled or paid in another
  way, or after its session was closed, is not added to the order: it opens a review
  "Payment without an open order" for the staff, and the customer's phone says that the
  payment arrived and to speak to the staff, not that the purchase is finished;
- the coins tab of the provider warns when a coin that is slow to confirm is offered at
  the counter.

Specification: `specs/payment_btcpay_coins.md` (module M6, section 13).
