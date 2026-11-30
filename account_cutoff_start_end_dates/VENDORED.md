# Vendored from an open OCA pull request (not yet ported here)

- Source: OCA/account-closing PR #383, "[MIG][19.0] account_start_end_dates: migration
  to 19.0", branch petrus-v/account-closing@19.0-account_start-end-dates-add-tests,
  commit `b0b3701320b69a88becba3ea1a641395714866df` (fetched 2026-11-30). The module in
  the PR is `account_cutoff_start_end_dates`.
- Licence: AGPL-3, authors as in `__manifest__.py`. This module stays AGPL-3
  (`standards/licences.md`).
- Status: copied verbatim and marked `"installable": False`. Issue #81 ports it.
- Unreleased dependency: `account_cutoff_base` (OCA/account-closing PR #381), pinned in
  `test-requirements-unreleased.txt`.
