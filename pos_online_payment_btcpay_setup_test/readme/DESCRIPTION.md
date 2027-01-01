**For tests only. Do not install this addon on a database in use.**

It holds the tests of `pos_online_payment_btcpay` that need `payment_btcpay_setup`, which
that module does not depend on: the notice about crypto currencies that the business
chose to show is on the page where the customer pays a point of sale order from their
phone, as on every other payment page.

The addon has no models, views or data; only a browser tour for the tests.
