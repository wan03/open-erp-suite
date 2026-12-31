# Vendored from OCA, ported here

- Source: OCA/server-tools, branch `18.0`, commit
  `caf3503dbc083fa17939e7c9d65bf9cf71543b89` (fetched 2026-12-31).
- Licence: LGPL-3 in `__manifest__.py`, authors as in `__manifest__.py`; it stays
  LGPL-3. The Python file headers, copied unchanged, say "AGPL-3.0 or later": see the
  pull request of issue #239.
- Status: copied verbatim and marked `"installable": False`, then ported in place by
  issue #239 (survey H2, `specs/hr-payroll-survey.md`). What changed:
  - installable at 19.0.1.0.0; "open-erp-suite contributors" added to the authors; the
    website is this repository;
  - 19.0 API: `models.Constraint` instead of `_sql_constraints`, `self.env._` for the
    error message, no translated log messages, and the group has no `category_id` (19.0
    groups have none; a group without a privilege is a hidden one);
  - `get_time_parameter()` honours `raise_if_not_found`, which defaults to raising (it
    was always passed as `False`, so a missing parameter gave `None`, which salary rules
    turned into a crash or a zero);
  - a version whose value is zero or false is a value (it was taken for a missing
    parameter);
  - several companies: the company of the record (a payslip's company, for example)
    decides, then the current company; a company's own parameter comes before a shared
    one (no company), and a model's own before one for every model (two matching
    parameters crashed with "Expected singleton");
  - the record rules let every company see the shared parameters (they hid them from
    everyone but the superuser);
  - the error for a missing value names the parameter, the date and the company;
  - Spanish (`es`) translation; the other translations were merged with the new
    template, keeping every existing translation;
  - tests added in `tests/test_dated_lookup.py`, `tests/test_spanish.py` and
    `tests/test_tour.py` (a browser tour of the Time Parameters screen).
