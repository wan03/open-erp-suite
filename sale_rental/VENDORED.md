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
    gets `open_form_view`, and the fields a rental line needs to be saved from the list:
    `rental`, `rental_type` and `can_sell_rental` hidden, the rental quantity shown on
    rental lines only;
  - the main warehouse allows rentals at installation only (`noupdate`), so an update
    keeps a user's choice;
  - `readme/USAGE.md`: removed two paragraphs about rental periods and rental pricing
    menus that this module does not have;
  - the translation template was regenerated, the translations were carried over to the
    new messages, and Spanish (`es`) covers every string;
  - tests added in `tests/test_rental_port.py`; in the vendored `test_main`, the line
    that sells a rented product is entered in the line form (order lines as cards),
    because "Rental to Sell" is not in the editable list.
- External dependency: `sale_start_end_dates` (OCA/sale-workflow, released for 19.0).
