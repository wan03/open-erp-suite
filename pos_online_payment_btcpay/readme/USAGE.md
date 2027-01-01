- In the BTCPay provider's **Coins** tab, choose the coins of the places "Point of sale:
  online payment" and "Self-order: online payment". A warning shows when a coin that can
  take more than ten minutes to confirm is offered there.
- Link the BTCPay provider to the point of sale's online payment method, as Community's
  `pos_online_payment` explains.
- At the till, when the customer pays from their phone and the network is still
  confirming, the waiting popup says so: do not hand over the goods until the order is
  paid. If the payment window ends without money, the popup says that too; ask for
  another payment.
- Payments that arrive for an order that can no longer take them are listed under
  Invoicing › Customers › Crypto payment reviews, with the kind "Payment without an open
  order". Refund them or apply them by hand. The customer's phone tells them to speak to
  the staff in that case.
