# Vendored from OCA, with a fix

- Source: OCA/hr, PyPI release `odoo-addon-hr_employee_calendar_planning` 19.0.1.4.3
  (wheel SHA-256 `bdeb74d6c07637aeeb8866694d943aabe34aa8aa30ad0d2f7db832cdd3c06293`,
  fetched 2026-12-31 from the OCA wheelhouse), the release that
  `specs/services-survey.md` §3.2 names. Every file was checked against the wheel's
  `RECORD`, and the copy was committed unchanged before the fix.
- Licence: AGPL-3, authors as in `__manifest__.py`; it stays AGPL-3
  (`standards/licences.md`).
- Why here, and how the fix reaches the distribution: the released module stops
  Community's `hr_holidays` demo data from loading (services survey §8, finding 1;
  issue #299, survey V9). The fix ships as this copy, the way `stock_move_line_qty_picked`
  does: the catalogue (`distribution/modules.toml`) lists it with `source = "suite"`, so
  the image copies this directory and the lock leaves OCA's package out. It is not
  pinned to an OCA pull request in `requirements-unreleased.txt` because there is no such
  pull request: the session that made the fix has no access to GitHub. Offer the fix to
  OCA/hr; once OCA releases a version that has it, drop this copy, give the catalogue
  entry `source = "oca"` and re-run `scripts/lock`.
- Version: 19.0.1.4.4, one step above OCA's release, so that a database that has OCA's
  19.0.1.4.3 is updated to this copy. The fix changes no data and needs no migration.

## The failure

With `hr_holidays` and this module installed together with demo data, Odoo logs
`Module hr_holidays demo data failed to install, installed without demo data`; the
cause is a `ValidationError` "The following employees are not supposed to work during
that period", raised when a demo time off is approved.

Community's `hr` demo data gives two employees, "Sharlene Rhodes" and "Paul Williams",
a contract from the first day of the month two months back to 1 December of the current
year. Community's `hr_holidays` demo data gives Sharlene Rhodes a time off from the 9th
to the 16th of the current month and Paul Williams one on the first Wednesday four
months ahead. Both dates are computed from the day the database is created, so the time
off falls after 1 December when the database is created from August (Paul Williams) or
in December (Sharlene Rhodes).

This module's install hook turns each contract into a planning line that ends with the
contract, and its `resource.calendar._attendance_intervals_batch` gives the employee's
generated calendar the working time of each planning line within the line's dates only.
After the last line there was no working time at all, so a time off there lasted zero
days, and `hr_holidays` refuses to approve a time off of zero days. Without this module,
Community uses the employee's calendar for such a time off (the contract's dates only
choose which calendar applies).

Reproduced in this container with Odoo Community 19.0, by installing `hr_holidays` and
the module with demo data on a fresh database, Python's clock frozen (freezegun) at the
creation date; `hr_holidays` alone loads its demo data on every date tried:

| Creation date | OCA 19.0.1.4.3                 | This copy |
| ------------- | ------------------------------ | --------- |
| 2026-01-15    | loads                          |           |
| 2026-03-31    | loads                          |           |
| 2026-06-15    | loads                          |           |
| 2026-07-31    | loads                          |           |
| 2026-08-15    | fails (Paul Williams)          | loads     |
| 2026-09-01    | fails (Paul Williams)          | loads     |
| 2026-10-31    | fails (Paul Williams)          | loads     |
| 2026-11-30    | fails (Paul Williams)          | loads     |
| 2026-12-01    | fails (Sharlene Rhodes)        | loads     |
| 2026-12-15    | fails (Sharlene Rhodes)        | loads     |
| 2026-12-31    | fails (Sharlene Rhodes)        | loads     |
| 2027-02-10    | loads                          |           |

## Changes made here (issue #299)

- `models/resource_calendar.py`: the last planning line of an employee also applies
  after its end date, as the first line already applied before its start date. An
  employee keeps the working time of the last line once it ends, as Community keeps the
  employee's calendar once the last contract ends. Gaps between two lines are unchanged
  (no working time). `resource.calendar._get_hours_for_date` is unchanged: OCA's own
  test expects it not to use the first line before its start, so it does not use the
  last one after its end either.
- `tests/test_planning_after_last_line.py` (new): working time after the last line, with
  the demo data's dates on ten creation dates; seen failing before the fix.
- `i18n/es.po`: the 12 untranslated strings are translated; `tests/test_translations.py`
  (new) checks that every term of the module's `.pot` has a Spanish translation.
- `__manifest__.py`: version 19.0.1.4.4, `development_status` Beta, "open-erp-suite
  contributors" added to the authors, `website` points to this repository.
- `readme/USAGE.md`: a paragraph on the first and last planning lines;
  `readme/CONTRIBUTORS.md`; `pyproject.toml`, `CLEANROOM.md` and `VENDORED.md` (new).
