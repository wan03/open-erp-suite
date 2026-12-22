# Vendored from an open OCA pull request, ported here

- Source: OCA/stock-logistics-barcode PR #742, "[19.0][MIG] stock_barcodes: Migration to
  19.0", branch komit-consulting/stock-logistics-barcode@19.0-mig-stock_barcodes, commit
  `8486eab0569824e80932a7e6cba6fdd1c4ebb354` (fetched 2026-11-30).
- Licence: AGPL-3, authors as in `__manifest__.py`. This module stays AGPL-3
  (`standards/licences.md`).
- Status: copied verbatim and marked `"installable": False`, then ported by issue #78
  (installable on 19.0, tests pass in this repository's CI).
- Unreleased dependency: `stock_move_line_qty_picked` (OCA/stock-logistics-workflow PR
  #2459), vendored in this repository (`stock_move_line_qty_picked/`, issue #166).

## Changes made here (issue #78)

- `__manifest__.py`: `installable` is `True`; `open-erp-suite contributors` is added to
  the authors (the original authors are kept).
- `wizard/stock_barcodes_read_picking.py`, `wizard/stock_barcodes_read_todo.py`: removed
  a `string` that equalled the field name (pylint-odoo `attribute-string-redundant`).
- `tests/test_js_unit.py` (new): runs the module's hoot unit tests in a browser, which
  nothing ran before.
- `CLEANROOM.md` (new).

## Changes made here (issue #133)

- `models/stock_picking.py`: when the option group has no destination option (the
  generic "operation" group used when the operation type has none), the reader's
  destination defaults to the picking's. Before, the second reading of a product on a
  receipt or internal transfer created a move line with no destination and failed.
- `tests/test_stock_barcodes_picking.py`: two tests for that case.
- `__manifest__.py`: version 19.0.1.0.1.
