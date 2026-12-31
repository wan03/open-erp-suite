# Vendored from OCA, ported here

- Source: OCA/vertical-rental branch 18.0, commit
  `48bf3b483727f0f7965b0b138c09d14a3ae74925` (fetched 2026-12-31).
- Licence: AGPL-3, authors as in `__manifest__.py`; it stays AGPL-3
  (`standards/licences.md`).
- Status: copied verbatim and marked `"installable": False`, then ported in place from
  18.0 to 19.0 by issue #87 (survey P9). What changed:
  - version 19.0.1.0.0, installable, `development_status` Beta, "open-erp-suite
    contributors" added to the authors;
  - 19.0 API: units of measure have no category any more (Week(s) is 7 days and Month(s)
    30 days, defined from the day; time units are found among the units derived from the
    hour), `product_uom_id` on order lines, `user_ids` on groups, no `inline` action
    target, translations with named placeholders;
  - order form: the rental fields of the line form are kept; the layout changes that
    applied to every order line, the type radio at the top of every order, and the
    packaging field (gone in 19.0) were dropped; "Update Times" shows only on confirmed
    orders with rental lines;
  - behaviour of orders that are not rentals is left as Sales, `sale_order_type` and
    `sale_start_end_dates` define it: the Quotations and Orders actions of Sales are no
    longer rewritten, the Sales page of products is no longer hidden, the order type
    stays fixed only on rental orders, dates are locked after confirmation only on
    rental lines, and default dates follow the lines only on rental orders;
  - the rental order type belongs to no company and has no warehouse, so that other
    companies can rent (it belonged to the installing company, with its warehouse);
  - "Update Times" works before the rented items have left (there is no return move
    yet), accepts a new end date after they have left (it compared the start date with
    the delivery's done date and always refused), and posts its note as HTML instead of
    escaped text;
  - a rental counted in months is at least one month when both dates are set and the end
    is not before the start (a rental of 14 days counted 0 months, so its quantity and
    price were 0);
  - `README/*.rst` fragments moved to `readme/*.md`; the translation template was
    regenerated, the de, fr and it translations were carried over to the new messages,
    and Spanish (`es`) was added for every string;
  - tests: `tests/test_rental_base_port.py` added; the vendored tests were adapted to
    19.0 field names and product categories; `test_00_update_time_rental_order` was
    removed: it needs `rental_routing`, which is not in this repository, and skipped
    itself, so it never ran.
- Dependencies: `sale_rental` (this repository) and `sale_order_type`
  (OCA/sale-workflow, released for 19.0).

## Changes after the port

- 19.0.1.0.1: an ordinary order never gets a rental number. Both sequences have the code
  `sale.order`, and Odoo took whichever the database returned first.
- 19.0.1.1.0, issue #279:
  - "Update Times" moves every open delivery move and every open return move of the
    rental to the new start and end dates, never a done one. Before, it moved one
    delivery move and one return move only, and refused a new end date when that return
    move was the done part of a partial return. A new date is still refused when every
    delivery (start date) or every return (end date) is done.
  - A sale of rented items is checked by `sale_rental`'s rule (the items still with the
    customer or still to be delivered) instead of the whole rental quantity.
  - Tests in `tests/test_update_times_split.py` and a browser tour in
    `tests/test_tours.py`.
