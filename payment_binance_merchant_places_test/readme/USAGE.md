This module has no use of its own: install it only to run its tests.

The tests document two interactions that a business using Binance Pay should know
about:

- **Bookings held while the customer pays.** The shop's booking step
  (`website_sale_resource_booking`) holds a booking for 1 hour by default, and a Binance
  order is payable for 1 hour too. A customer who pays at the end of that hour can lose
  the booking while Binance still accepts the payment. Keep the booking hold longer than
  the payment window, for example 2 hours.
- **Point of sale.** An online payment at the point of sale needs the Binance provider's
  journal to have no currency, or the currency of the point of sale. Otherwise the point
  of sale refuses the provider.
