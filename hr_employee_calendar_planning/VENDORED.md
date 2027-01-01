# Vendored from OCA, with a fix

- Source: OCA/hr, PyPI release `odoo-addon-hr_employee_calendar_planning` 19.0.1.4.3
  (wheel SHA-256 `bdeb74d6c07637aeeb8866694d943aabe34aa8aa30ad0d2f7db832cdd3c06293`,
  fetched 2026-12-31 from the OCA wheelhouse), the release that
  `specs/services-survey.md` §3.2 names. Every file was checked against the wheel's
  `RECORD`, and the copy was committed unchanged before the fix.
- Licence: AGPL-3, authors as in `__manifest__.py`; it stays AGPL-3
  (`standards/licences.md`).
- Why here, and how the fix reaches the distribution: the released module stops
  Community's `hr_holidays` demo data from loading (services survey §8, finding 1; issue
  #299, survey V9). The fix ships as this copy, the way `stock_move_line_qty_picked`
  does: the catalogue (`distribution/modules.toml`) lists it with `source = "suite"`, so
  the image copies this directory and the lock leaves OCA's package out. It is not
  pinned to an OCA pull request in `requirements-unreleased.txt` because there is no
  such pull request: the session that made the fix has no access to GitHub. Offer the
  fix to OCA/hr; once OCA releases a version that has it, drop this copy, give the
  catalogue entry `source = "oca"` and re-run `scripts/lock`.
- Version: 19.0.1.4.7, above OCA's release, so that a database that has OCA's 19.0.1.4.3
  is updated to this copy. The fixes change no data and need no migration.

## The failure

With `hr_holidays` and this module installed together with demo data, Odoo logs
`Module hr_holidays demo data failed to install, installed without demo data`; the cause
is a `ValidationError` "The following employees are not supposed to work during that
period", raised when a demo time off is approved.

Community's `hr` demo data gives two employees, "Sharlene Rhodes" and "Paul Williams", a
contract from the first day of the month two months back to 1 December of the current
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

| Creation date | OCA 19.0.1.4.3          | This copy |
| ------------- | ----------------------- | --------- |
| 2026-01-15    | loads                   |           |
| 2026-03-31    | loads                   |           |
| 2026-06-15    | loads                   |           |
| 2026-07-31    | loads                   |           |
| 2026-08-15    | fails (Paul Williams)   | loads     |
| 2026-09-01    | fails (Paul Williams)   | loads     |
| 2026-10-31    | fails (Paul Williams)   | loads     |
| 2026-11-30    | fails (Paul Williams)   | loads     |
| 2026-12-01    | fails (Sharlene Rhodes) | loads     |
| 2026-12-15    | fails (Sharlene Rhodes) | loads     |
| 2026-12-31    | fails (Sharlene Rhodes) | loads     |
| 2027-02-10    | loads                   |           |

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
- `__manifest__.py`: version 19.0.1.4.4 (19.0.1.4.5 since #339, 19.0.1.4.6 since #341),
  `development_status` Beta, "open-erp-suite contributors" added to the authors,
  `website` points to this repository.
- `readme/USAGE.md`: a paragraph on the first and last planning lines;
  `readme/CONTRIBUTORS.md`; `pyproject.toml`, `CLEANROOM.md` and `VENDORED.md` (new).

## Duplicating an employee (issue #339)

OCA's `test_employee_copy` caught every exception from the copy and skipped itself as an
"external module conflict" when the message named "duplicate key" or "hr_version", and
`test_employee_copy_exception_coverage` only checked that skip. In our runs the copy
always failed, so the test never checked anything.

Reproduced in this container with Odoo Community 19.0, on a fresh database without demo
data, by calling `copy()` on an employee (as the web client would):

| Installed                                        | Administrator | HR manager    | HR officer  |
| ------------------------------------------------ | ------------- | ------------- | ----------- |
| `hr` only (Community, without this module)       | duplicate key | duplicate key | AccessError |
| this module and its dependencies                 | duplicate key | duplicate key | AccessError |
| this module, `hr_holidays`, `hr_timesheet_sheet` | duplicate key | duplicate key | AccessError |
| either of the last two, with the fix             | copies        | copies        | AccessError |

"duplicate key" is the database error on the unique index
`hr_version_check_unique_date_version`. `l10n_do_payroll` could not be tried: it is not
on `19.0`, and its OCA dependency `payroll` is not in the image.

A user cannot reach the failure from the screens: Community's employee form, list and
kanban views have `duplicate="false"` (`hr/views/hr_employee_views.xml`), so they offer
no Duplicate action. It is reached by `copy()` from code, an RPC client, or another
module.

Causes:

- Community. `hr.employee` inherits `hr.version` by delegation (`_inherits`), and the
  version's `employee_id` field (`hr/models/hr_version.py`, `HrVersion.employee_id`) has
  no `copy=False`. `hr.employee.copy_data()` therefore copies `employee_id` and
  `date_version` of the current version, and `BaseModel.create` creates the new version
  for the first employee, on the date its current version already has. The unique index
  `_check_unique_date_version` (`hr/models/hr_version.py`) refuses it before
  `hr.employee._create` (`hr/models/hr_employee.py`) can link the version to the new
  employee. Fixed here: `hr.employee.copy_data()` leaves `employee_id` empty, and
  `_create` sets it. The place to fix it for everyone is `copy=False` on
  `HrVersion.employee_id` in Community.
- This module. `copy()` called `fields.first`, which Odoo 19 no longer has
  (`AttributeError` once the first cause is gone). And the copy started on the first
  employee's generated calendar (Community's `resource.mixin.copy_data()` gives the new
  resource the same calendar), so generating the copy's calendar on creation rewrote the
  first employee's working time lines. Fixed: the copy starts on its first planned
  calendar, and gets its own generated calendar.
- Community, not changed here. An HR officer cannot copy an employee even without this
  module: `copy_data()` reads every copied field, and some fields of the version (the
  wage, for example) are for HR managers only. The officer gets Community's
  `AccessError`, a clear message, not a database error. In the same way, with
  `hr_attendance` installed an HR manager who is not also an attendance officer cannot
  copy an employee (`attendance_manager_id`), nor one who is not a payroll user with
  `l10n_do_payroll_tss` (`l10n_do_tss_payroll_id`); the tests give the manager every
  role that is installed.

Changes:

- `models/hr_employee.py`: `copy_data()` and `copy()` as above.
- `tests/test_hr_employee_calendar_planning.py`: `test_employee_copy` no longer catches
  anything, so it fails when copying fails. `test_employee_copy_exception_coverage` is
  removed: it only checked the skip, which no longer exists.
- `tests/test_employee_copy.py` (new): the copy as an HR manager, changing the copy's
  planning, the copy when creation does not generate the calendar (as while another
  module's tests run), and the web client's duplicate call followed by a tour
  (`static/tests/tours/`) that changes the copy's planning on its form. Each checks that
  the copy has its own version and calendar and that the first employee's working time
  lines and public holidays are the same records as before.
- `__manifest__.py`: version 19.0.1.4.5; the tour in `web.assets_tests`.

## Changing a planning line whose calendar has public holidays (issue #341)

Changing or removing a planning line regenerates the employee's generated calendar, and
with it the calendar's public holidays: the module deletes the copies that no longer
apply and creates the new ones. Community's record rules on `resource.calendar.leaves`
(`resource/security/resource_security.xml`) let an internal user write only time off of
a resource; public holidays (no resource) need `base.group_erp_manager`, or
`hr_holidays.group_hr_holidays_user` when `hr_holidays` is installed
(`hr_holidays/security/hr_holidays_security.xml`). Creating a line already regenerated
the calendar with `sudo()`; changing and removing one did it as the user.

Reproduced in this container with Odoo Community 19.0, the module and its dependencies
only, on an employee planned on two calendars that have public holidays:

| User                               | Change a line | Remove a line | Replace a line | Without public holidays |
| ---------------------------------- | ------------- | ------------- | -------------- | ----------------------- |
| HR manager (`hr.group_hr_manager`) | AccessError   | AccessError   | AccessError    | works                   |
| HR officer (`hr.group_hr_user`)    | AccessError   | AccessError   | AccessError    | works                   |
| Employee (`base.group_user`), own  | AccessError   | AccessError   | AccessError    | AccessError             |
| HR manager of another company      | AccessError   | works (1)     |                |                         |

The `AccessError` of the managers and officers is on `resource.calendar.leaves`; the
employee's is on `hr.employee.calendar` (change, remove) or `hr.employee` (replace, made
through the employee), as their access rights say. Removing a line only fails when it
changes the public holidays. (1) An HR manager could remove the only planning line of an
employee of a company they have no access to: planning lines have no company rule, and
with no line left the calendar is not regenerated.

Changes:

- `models/hr_employee.py`: `hr.employee.calendar.write()` and `unlink()` call
  `hr.employee._regenerate_calendar_after_planning_change()`, which first checks that
  the user may write the employees (`check_access("write")`: access rights and record
  rules, the company rule among them), then regenerates as superuser.
  `_regenerate_calendar()` and `copy_global_leaves()` now write only the calendar
  generated for the employee: the calendar of the version the form works on, when it is
  marked `auto_generate` (`_get_generated_calendar()`). Before, the check was on the
  resource's calendar and the writes went to the version's. Community keeps the two
  equal for the current version (the inverses of `hr.version.resource_calendar_id` and
  `resource.resource.calendar_id`), but the employee form can work on another version
  (`version_id` in the context): with a hand-made calendar on that version, its working
  time was rewritten (seen in a test run with the old choice of calendar and `sudo()`).
  Now that version gets a new generated calendar, as the current version did already,
  and the public holidays go to the calendar that was regenerated.
- Unchanged: creating a line (already with `sudo()`), the regeneration that follows a
  change to a hand-made calendar's working time or public holidays
  (`resource.calendar.write()`, still as the user), and the employee form, which still
  has no Duplicate action, as in Community.
- `tests/test_planning_change_rights.py` (new): as an HR manager, with calendars that
  have public holidays, changing a line (directly and through the employee, calendar and
  dates), removing one (directly and through the employee), replacing one in a single
  save, and planning a period with the wizard; calendars made by hand are never
  rewritten (the employee's, and another version's); an employee still gets the same
  access errors and nothing changes; an HR officer changes, removes and replaces lines,
  with and without public holidays; an HR manager of another company cannot change or
  remove the lines; a tour
  (`static/tests/tours/hr_employee_calendar_planning_remove_tour.esm.js`) removes a line
  on the employee form.
- `tests/test_employee_copy.py`: the tour of #339 uses calendars with public holidays
  and checks the copy's holidays.
- `readme/USAGE.md`: a paragraph on who may change a planning; `__manifest__.py`:
  version 19.0.1.4.6.

## Reading whether a version is flexible

Community computes `hr.version.is_flexible` and `is_fully_flexible` in one method. This
module gives `is_fully_flexible` a compute method of its own, but its
`_compute_is_flexible()` still calls Community's, which also assigns
`is_fully_flexible`. Outside that field's own computation the assignment is an ordinary
`write()`, so reading `is_flexible` changed the version's `write_date` and `write_uid`.
On a screen that only reads, such as a time off, Odoo runs the request in a read-only
transaction: it logged "cannot execute UPDATE in a read-only transaction" and ran the
request again. Found with every module of the suite installed, in the tour of
`l10n_do_payroll_vacation` that pays a vacation.

- `models/hr_version.py`: `is_fully_flexible` is protected while Community's method
  runs, so its value is not written.
- `tests/test_flexible_read.py` (new): reading both fields leaves `write_date` alone;
  seen failing before the fix.
- `__manifest__.py`: version 19.0.1.4.7.
