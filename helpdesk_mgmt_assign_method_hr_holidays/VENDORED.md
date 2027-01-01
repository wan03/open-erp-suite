# Vendored from an OCA release, ported here

- Source: the OCA/helpdesk module `helpdesk_mgmt_assign_method_hr_holidays`, release
  `17.0.1.0.0.4` as published on PyPI
  (`odoo_addon_helpdesk_mgmt_assign_method_hr_holidays-17.0.1.0.0.4-py3-none-any.whl`,
  sha256 `977da9d3c487e0f9cb567b40f2b30f53c3e44aad39e499931e3e1e85b8c3a6aa`), fetched
  2026-12-31: the 17.0 branch the survey names.
- Licence: AGPL-3, authors Tecnativa and the Odoo Community Association, as in
  `__manifest__.py`; it stays AGPL-3 (`standards/licences.md`).
- Status: ported from 17.0 to 19.0 by issue #298 (survey V3, feature H6). What changed:
  - version 19.0.1.0.0, `development_status` Beta, "open-erp-suite contributors" added
    to the authors;
  - Community 19.0 users have no `is_absent` field any more (it is on employees only),
    so the 17.0 filter failed. Absence is now read on the members' employees, in every
    company and archived ones included: a member is away when one of their employees has
    a validated time off of the absence kind covering the present moment;
  - the method follows the base module's new signature (`company`), so the base module's
    company and account checks apply too;
  - when every member is on leave the ticket stays unassigned and the team leader gets
    an activity (from the base module);
  - readme `USAGE.md` added; Spanish (`es`) covers every string; the template was
    regenerated;
  - the 17.0 test, which relied on leave helpers of 17.0's test classes, rewritten on
    19.0's leave API with leaves wide enough to cover the moment the test runs; tests
    added for future leaves, the team option, leaves in another company and everyone on
    leave, and a browser journey on the team form.
