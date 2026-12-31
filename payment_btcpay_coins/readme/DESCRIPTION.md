This module turns a BTCPay Server provider (`payment_btcpayserver`) into a set of
crypto coins that customers choose on every online payment form:

- Bitcoin, Bitcoin Lightning, USDT on Tron, Ethereum, Polygon, BNB Smart Chain and
  Liquid, and Monero are payment methods of their own, each with its BTCPay method ids,
  its logo and a line that says how long it takes and how long the rate is held;
- the business chooses, per coin, the places where it is offered (shop, quotations,
  portal invoices, payment links, donations, point of sale, self-order, contract
  invoices) and the minimum and maximum amounts;
- a coin is offered only when the BTCPay store has it enabled and can price the
  document's currency;
- the BTCPay invoice is quoted in the document's currency, offers only the chosen
  coin, with the provider's payment window, monitoring window and confirmations, and
  no payment tolerance;
- an incomplete, late, overpaid, hand-marked or unconfirmed payment never confirms an
  order or pays an invoice by itself: it opens a review for the staff, who credit what
  was received, accept, reject or close it;
- the webhook is limited in size, answers duplicate deliveries without processing
  them again, and the provider keeps a change log of its settings.

Specification: `specs/payment_btcpay_coins.md` (module M1).
