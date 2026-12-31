# Vendored from an OCA release, ported here

- Source: the OCA/helpdesk module `helpdesk_mgmt_assign_method`, release `17.0.1.0.0.3`
  as published on PyPI
  (`odoo_addon_helpdesk_mgmt_assign_method-17.0.1.0.0.3-py3-none-any.whl`, sha256
  `0029c5c4aee8c73c487a3485e37af6a5b302ca9184165d77247af539e99cc693`), fetched
  2026-12-31. The survey names OCA/helpdesk PR #1040 (its 19.0 migration) as the
  starting point; that pull request lives on GitHub, which the implementation container
  cannot reach, so the port starts from the newest published release instead. Nothing
  was written from memory of the pull request.
- Licence: AGPL-3, authors Escodoo and the Odoo Community Association, as in
  `__manifest__.py` and the file headers; it stays AGPL-3 (`standards/licences.md`).
- Status: ported from 17.0 to 19.0 by issue #298 (survey V3, feature H6). What changed:
  - version 19.0.1.0.0, `development_status` Beta, "open-erp-suite contributors" added
    to the authors; `read_group` replaced by `_read_group`, messages through `env._`,
    the turn is logged at debug level instead of info;
  - fixes, each with a test seen failing on the plain port first:
    - a member is chosen only if active, with an internal account, and working in the
      ticket's company (the team's company, else the ticket's). Before, an archived
      member could be chosen when archived records were visible, a portal user listed as
      a member could be chosen, and so could a member of another company;
    - a user given at creation who may not take the ticket is replaced on a team that
      assigns automatically (before, any member was kept);
    - the balance and the turn are read over every ticket, not only those the person
      creating the ticket may read (before, a helpdesk user with team access made the
      balance count only their teams' tickets);
    - when nobody may take the ticket it stays unassigned and the team leader gets a
      to-do activity on it, which makes the leader a follower who can read it;
  - Spanish (`es`) covers every string; the template was regenerated;
  - tests added in `tests/test_availability.py`, a browser journey on the team and
    ticket forms, and a translation test; the original tests are kept.
