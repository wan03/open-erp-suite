# Vendored from an open OCA pull request, ported here

- Source: OCA/vertical-rental PR #96 (18.0 migration), commit
  `5652db0f8ec8989da6a43b4a982f1d880c543072` (fetched 2026-12-31).
- Licence: AGPL-3, authors as in `__manifest__.py`; it stays AGPL-3
  (`standards/licences.md`).
- Status: copied verbatim and marked `"installable": False`, then ported in place from
  18.0 to 19.0 by issue #87 (survey P9). What changed:
  - version 19.0.1.0.0, installable, `development_status` Beta, "open-erp-suite
    contributors" added to the authors;
  - 19.0 API: `product_uom_id` on order lines, no purchase unit on products, the units a
    rental line accepts come from `allowed_uom_ids` (the domain the product onchange
    returned is ignored since 19.0), translations with named or positional arguments
    passed to `env._`;
  - the "Rental Product" shown on order lines is computed from the line's product, so
    lines created without the form (by code, other modules, the shop) have it too;
    before, a plain sale created that way had an empty product column, a field the order
    form marks as required;
  - the "Rental Product" column and field show on rental orders only; other orders keep
    Odoo's product fields in the order-line list and the line form, with their own
    visibility and required rules (the vendored code hid them on every order);
  - lines are rentals on any order whose type is marked "Rental Type"
    (`is_rental_order`); the onchanges compared the order type with this module's own
    type only, and failed on every line change once that type was deleted;
  - creating several products at once applies each product's rental options to that
    product only (before, the options of the last product with options were written on
    all of them);
  - the default pricelist of the rental bulk prices is one the current company can use
    (before, the first pricelist of any company);
  - `README/*.rst` fragments moved to `readme/*.md`; the translation template was
    regenerated, the de and it translations were carried over to the new messages, and
    Spanish (`es`) was added for every string;
  - a rented item can be sold to the customer who has it: "Rental to Sell" is offered
    for products with rental services (this module never offered it);
  - tests: `tests/test_rental_pricelist_port.py` added, including a normal sale and
    delivery with the three rental modules installed, and `tests/test_tours.py` with two
    browser tours (an ordinary order through the product configurator, a rental order up
    to its confirmation); the vendored tests were adapted to 19.0 (units of a line,
    field names).
- Dependency: `rental_base` (this repository). The rental service wizard of
  `sale_rental` was changed for this port: its product category became optional.

## Changes after the port

- 19.0.1.0.1, issue #279: a sale of rented items is checked by `sale_rental`'s rule (the
  items still with the customer or still to be delivered) instead of the whole rental
  quantity, which refused a sale of what is left after a partial return.
