# Vendored from an open OCA pull request, ported here

- Source: OCA/vertical-rental PR #88 (19.0 migration), commit
  `a4ab72baa21eca4138287949ac275b8f300e06c1` (fetched 2026-12-31).
- Licence: AGPL-3, authors as in `__manifest__.py`; it stays AGPL-3
  (`standards/licences.md`).
- Status: copied verbatim and marked `"installable": False`, then ported in place by
  issue #87 (survey P9). What changed:
  - installable, `development_status` Beta, "open-erp-suite contributors" added to the
    authors;
  - the "Rent" and "Sell Rented Product" routes belong to no company, so that a
    warehouse of any company can allow rentals (they were owned by the company that
    installed the module, and other companies got a company-consistency error);
  - allowing or refusing rentals on a warehouse only touches that warehouse's rules
    (before, it archived or reactivated other warehouses' rules, created a second set of
    rules each time the module was updated, and failed for several warehouses at once);
  - when the quantity of a confirmed rental line changes, only the quantity not yet
    procured is sent to Rental Out (before, the whole rental quantity was delivered
    again);
  - the category of the "Create Rental Service" wizard is optional, as product
    categories are since 19.0 (the wizard failed for a product without one);
  - the order-line list of every order stays editable (the vendored code removed
    `editable`, so ordinary sales lost inline entry and the product configurator); it
    has the fields a rental line needs, and optional columns to extend a rental and to
    sell a rented item, since the line form only shows on small screens;
  - the main warehouse allows rentals at installation only (`noupdate`), so an update
    keeps a user's choice;
  - `readme/USAGE.md`: removed two paragraphs about rental periods and rental pricing
    menus that this module does not have;
  - the translation template was regenerated, the translations were carried over to the
    new messages, and Spanish (`es`) covers every string;
  - tests added in `tests/test_rental_port.py`.
- External dependency: `sale_start_end_dates` (OCA/sale-workflow, released for 19.0).

## Changes after the port

- 19.0.1.0.1, issue #230: the state of a rental is computed from the quantities of the
  rented product over all its moves, instead of from a single delivery, return or sale
  move. A rental is "Out" while some delivered items have been neither returned, sold
  nor scrapped, or while some items are still to be delivered; it is "Back In" (or
  "Sold" if some were sold) only once every delivered item is accounted for. Before, a
  rental was "Back In" after the first partial return and "Ordered" after a partial
  delivery, so the return reminder, which looks at the state, stopped too early or did
  not start; a sale of the rented items was followed through the last move of the first
  sale line only, which may belong to a cancelled sale. Return moves are found through
  the rental order line as well as through the delivery, because Odoo drops that link
  when a scrap takes a reserved unit. A scrap counts when it is made from the rental-out
  location in a delivery or return picking of the rental, and only if that picking holds
  no other order line's moves for the same product. Tests in
  `tests/test_rental_state.py`.
