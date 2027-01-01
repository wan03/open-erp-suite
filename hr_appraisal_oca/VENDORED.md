# Vendored from OCA, ported here

- Source: the newest published OCA release of `hr_appraisal_oca`, the wheel
  `odoo_addon_hr_appraisal_oca-18.0.1.2.3.2-py3-none-any.whl` from the OCA wheelhouse
  (`wheelhouse.odoo-community.org`), sha256
  `9f6f25f2ebc0db653dd0f7ac858a6cd582620d14e70dab25fb2754a0dfa6902b` (fetched
  2027-01-01). Upstream repository: OCA/hr, branch `18.0`. No 19.0 release exists.
- Licence: AGPL-3, authors as in `__manifest__.py` (Fundación Esment, Odoo Community
  Association); it stays AGPL-3.
- Status: copied verbatim (without the wheel's `dist-info`) and marked
  `"installable": False`, to be ported in place by issue #315 (survey H13,
  `specs/hr-payroll-survey.md`).
- Ported in place by issue #315. What changed:
  - installable at 19.0.1.0.0; "open-erp-suite contributors" added to the authors; the
    website is this repository; `development_status` Beta;
  - 19.0 API: the groups hang from a `res.groups.privilege` under Human Resources (19.0
    groups have no category); `models.Constraint` instead of `_sql_constraints`;
    `self.env._` with named placeholders; `hr.employee.base` no longer exists, so the
    appraisal button's fields are defined on `hr.employee` and `hr.employee.public`; the
    settings action has no `inline` target; search-view groups have no attributes; the
    transient models moved from `wizard/` to `wizards/`;
  - 19.0 needs read access to `hr.employee` to link employees, which employees and
    managers without an HR group lack: the appraisal inherits Community's `hr.mixin`,
    and the list of selectable employees is computed as superuser (upstream, the form
    failed to open for them);
  - the upstream test's expected error text follows 19.0's wording.
- Bugs of the original, fixed here, each with a test that failed first:
  - an internal user without an appraisal group was under no record rule and read every
    appraisal; the rule now applies to every internal user;
  - the manager's feedback and the private note were hidden by the form view only: a
    direct call (read, search, export) showed them to the employee. They are now kept in
    fields only the system reads, and shown through computed fields: the feedback to the
    employee once it is shared or the appraisal is done, the note never;
  - the manager's feedback started shared, so what a manager wrote before confirming was
    open to the employee; it starts unshared;
  - the employee could share the manager's feedback, mark the appraisal done (which
    shares it), reopen it, overwrite the manager's feedback or note, add a colleague as
    a manager (who could then read them) or delete the appraisal; only its reviewers
    (officers, the managers above the employee, the managers named on it) can now;
  - every internal user could edit and delete templates and tags; templates are now
    changed by appraisal HR officers only, tags by appraisal users;
  - the managers' users were computed as one union for all records of a batch;
  - the administrator did not see the appraisal settings until made an appraisal officer
    by hand; root and admin are now officers.
- Other changes: "is manager", which drives the form, meant anyone with a subordinate;
  it now means a reviewer of that appraisal, as the server checks do; the feedback
  editors are no longer collaborative (the stored text is not the field on screen);
  Spanish (`es`) translation completed against the new template, the other translations
  merged with it; `readme/USAGE.md` rewritten in our own words; tests added in
  `tests/test_access.py`, `tests/test_confidential.py`, `tests/test_mail.py`,
  `tests/test_spanish.py` and `tests/test_tour.py` (browser tours).
- Issue #327 (19.0.1.1.0), each with a test that failed first:
  - what the employee writes was hidden from the assigned manager by the form view only:
    a direct call, an export or a search showed the draft to any manager, and a manager
    above saw it on the screen too. It is now kept in a field only the system reads, and
    shown through a computed field: before it is published, to the employee and the
    appraisal HR officers only; a search on it, for anyone else, looks only at what they
    may read;
  - it started published, and confirming withdrew it: what the employee wrote before
    confirmation was open to the managers, and a manager confirming again, after a
    reopening, withdrew what the employee had published. It starts unpublished, and
    confirming leaves it as it is (a migration script turns appraisals not yet confirmed
    into drafts);
  - a manager could publish the draft (by the confirmation dialog, meant for officers),
    withdraw a published one, publish it by closing the appraisal, overwrite it, or
    replace it with a template's text. Only the employee and appraisal HR officers
    publish it, only the employee withdraws it, and closing does not publish it;
  - the employee's screen says who can read a draft.
- Not done: no migration script from an 18.0 database (the manager's feedback and note
  moved to new columns).
