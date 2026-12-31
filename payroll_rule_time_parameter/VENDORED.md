# Vendored from OCA, ported here

- Source: OCA/payroll, branch `18.0`, commit `92829fe5fd794d9704d852a090f829e1948b38bc`
  (fetched 2026-12-31).
- Licence: LGPL-3 in `__manifest__.py`, authors as in `__manifest__.py`; it stays
  LGPL-3. The Python file headers, copied unchanged, say "AGPL-3.0 or later": see the
  pull request of issue #239.
- Status: copied verbatim and marked `"installable": False`, then ported in place by
  issue #239 (survey H2, `specs/hr-payroll-survey.md`). What changed:
  - installable at 19.0.1.0.0, `development_status` Beta; "open-erp-suite contributors"
    added to the authors; the website is this repository;
  - the released 19.0 `payroll` (19.0.1.0.2.8) has no formula help hook
    (`_get_formula_help_sections`, `formula_help`), so `models/hr_salary_rule.py` was
    removed and the help for `payslip.rule_parameter()` is now a section of the Help
    page of the salary rule form (`views/hr_salary_rule_views.xml`); its test checks the
    form instead of the removed field;
  - the upstream test no longer sets `gender` on the employee (the field is `sex` in
    19.0, and the test does not need it);
  - the behaviour fixes are in `base_time_parameter` (see its `VENDORED.md`): a rule
    gets the value of the payslip's company valid on the payslip's start date, and a
    missing value stops the computation with a clear error;
  - Spanish (`es`) covers every string; the other translations were merged with the new
    template, keeping every existing translation;
  - tests added in `tests/test_payslip_dated_parameter.py`, `tests/test_spanish.py` and
    `tests/test_tour.py` (a browser tour of Payroll > Configuration > Rule Parameters).
- External dependency: `payroll` (OCA/payroll, released for 19.0, LGPL-3).
