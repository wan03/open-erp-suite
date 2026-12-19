# Vendored from an open OCA pull request, ported here

- Source: OCA/stock-logistics-workflow PR #2459 (19.0 migration of
  `stock_move_line_qty_picked`), commit `c6e293caac611636c6b972c98117a1796fa651ab`. This
  is the commit that `test-requirements-unreleased.txt` pinned for `stock_barcodes`
  (#78). The files were taken from the wheel built from that commit in the CI image and
  checked against the hashes in its `RECORD`.
- Licence: AGPL-3, authors as in `__manifest__.py`. This module stays AGPL-3
  (`standards/licences.md`).
- Why here: the module has no 19.0 release on PyPI (the newest is 18.0), so
  `stock_barcodes` could not be resolved by `scripts/lock` (issue #166). The pin to the
  PR commit is removed from `test-requirements-unreleased.txt`; CI and the distribution
  use this copy. Drop this copy, and depend on the release, once OCA publishes 19.0.
- Status: copied verbatim, already ported to 19.0 upstream; installable and tested.

## Changes made here (issue #166)

- `__manifest__.py`: `open-erp-suite contributors` is added to the authors (the original
  authors are kept) and `website` points to this repository.
- `pyproject.toml` (new): builds the addon with whool, like the other modules here.
- `readme/USAGE.md`, `CLEANROOM.md`, `VENDORED.md` (new).
