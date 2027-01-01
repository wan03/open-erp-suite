**For tests only. Do not install this addon on a database in use.**

It holds the tests of `rental_deposit` that go through a payment provider: the payment
link of a deposit, the payment page, a deposit paid online with Community's demo
provider (`payment_demo`), and a deposit returned through the provider's refund.
`rental_deposit` does not depend on the demo provider, so that databases using it do
not get it.

The addon has no models, views or data, only tests. It reuses the shared test data of
`rental_deposit`.
