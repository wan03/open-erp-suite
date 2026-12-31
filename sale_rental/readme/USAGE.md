A new rental can be entered in the order-line list, as any other line: select the rental
service, then set the rental quantity (the column shows a value on rental lines only)
and the start and end dates. The ordered quantity is computed from them.

To extend a rental, show the columns _Rental Type_ and _Rental to Extend_ of the
order-line list (with the options button at the end of its header); to sell a rented
product, show the column _Rental to Sell_. With `rental_base`, rental orders show the
first two from the start. If you select a rental service, you can:

- create a new rental with a start date and an end date: when the sale order is
  confirmed, it will generate a delivery order and an incoming shipment.
- extend an existing rental: the incoming shipment will be postponed to the end date of
  the extension.

In a sale order line, if you select a product that has a corresponding rental service,
you can decide to sell the rented product that the customer already has. If the sale
order is confirmed, the incoming shipment will be cancelled and a new delivery order
will be created with a stock move from _Rental Out_ to _Customers_.
