Create a rentable product and its rental service.

- Go to Rentals \> Configuration \> Settings.
- Please activate the checkbox for using 'Product Variants'.
- Go to Rentals \> Products \> Products.
- Create a new storable product.
- Activate the checkbox 'Can be Rented'.
- Go to page 'Sales'.
- Create the rental service and configure its name and price.

Create a rental order:

- Go to Rentals \> Customer \> Rental Quotations.
- Create a new order and choose the type 'Rental Order'.
- Add the rental service as an order line.
- Set the quantity to rent out one or several storable rentable products.
- Choose start and end date.
- Confirm the order.
- Check out the two deliveries, one for outgoing and one for incoming delivery.

Rental times are counted in the unit of the line: days (from the start date to the end
date, both included), hours (8 per day), weeks (started weeks) or months (days divided
by 30.4, rounded). A rental shorter than half a month is still charged one month: as
long as both dates are set and the end date is not before the start date, at least one
month is counted.

Any order type with the option _Rental Type_ makes rental orders, not only the type
_Rental Order_ this module creates.

Please also see the usage section of sale_rental module.
