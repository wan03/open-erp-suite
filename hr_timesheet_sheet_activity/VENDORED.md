# Vendored from OCA, ported here

- Source: OCA/timesheet, PyPI release `odoo-addon-hr_timesheet_sheet_activity`
  18.0.1.0.0.4 (wheel SHA-256
  `48f5f2e013b3bc3f016e5ec72d6be6987b314af2e76544fc1fb1596914bc743a`, fetched 2026-12-31
  from the OCA wheelhouse). Every file was checked against the wheel's `RECORD`. There
  is no 19.0 release.
- Licence: AGPL-3, authors as in `__manifest__.py`; it stays AGPL-3
  (`standards/licences.md`).
- Status: copied verbatim and marked `"installable": False`, then ported in place by
  issue #299 (services survey V10, feature T4). What changed:
  - installable on 19.0 as version 19.0.1.0.0, `development_status` Beta,
    "open-erp-suite contributors" added to the authors, `website` points to this
    repository, `pyproject.toml` added to build it with whool;
  - **reminders are capped per person and period**: a person has at most one open
    reminder to submit (or submit again) and one open reminder to review for the sheets
    of one period (the same start and end dates). The 18.0 code scheduled one review
    activity per submitted sheet for every possible reviewer, so with the default review
    policy each HR officer got one activity, and one email, for every sheet of the
    company each week. Now a further sheet of the period does not add a reminder; when
    the sheet that carries the reminder is approved, refused, submitted or deleted, the
    reminder moves to another sheet of the period that still needs it (without a new
    notification), and is marked as done when none is left;
  - reviewers are the possible reviewers who are active internal users allowed in the
    sheet's company. The 18.0 code also scheduled a review activity for the inactive
    system user and for HR officers of other companies, who cannot open the sheet;
  - a new deadline alone is no longer notified: the 18.0 code sent the employee the
    reminder again each time an overdue sheet was changed, because its deadline moves to
    the current day;
  - the review deadline of monthly and daily sheets: the 18.0 code compared the sheet
    range with `dateutil.rrule` constants in the wrong order, so it looked one day ahead
    for the reviewer's first workday after a monthly sheet (giving a Saturday or Sunday
    when the month ends on a Friday) and one month ahead after a daily one. It now looks
    one sheet range ahead;
  - activities are not touched when `mail_activity_automation_skip` is in the context,
    as Odoo's own activity helpers do;
  - `tests/test_hr_timesheet_sheet_activity.py`: OCA's tests, adapted to 19.0
    (`groups_id` is `group_ids`; the employee's user gets the timesheet user group,
    without which 19.0's `hr_timesheet_sheet` does not let it create a sheet);
  - tests added: `tests/test_reminder_cap.py`, `tests/test_translations.py`, and a
    browser tour (`tests/test_tour.py`);
  - `readme/USAGE.md` added; the translation template was regenerated, and Spanish
    (`es`) covers every string.
- Dependency: `hr_timesheet_sheet` (OCA/timesheet, released for 19.0, AGPL-3).
