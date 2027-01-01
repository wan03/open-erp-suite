Test-only module. It holds the browser journeys of `payment_charge_request` where a
customer pays a charge, because paying in a browser needs a provider with a payment
form: Community's demo provider (`payment_demo`) and wire transfer (`payment_custom`).
The charge modules themselves do not depend on those providers.

The journeys: a charge made from a contact and paid with the demo provider, on a
desktop and on a phone-sized screen; a charge paid by wire transfer, which stays
waiting for confirmation; and a charge made from an opportunity and paid.

Do not install this module on a database in use: it only carries tests.
