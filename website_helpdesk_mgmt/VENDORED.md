# Vendored from an OCA release, ported here

- Source: the OCA/helpdesk module `website_helpdesk_mgmt`, release `18.0.1.0.0.5` as
  published on PyPI (`odoo_addon_website_helpdesk_mgmt-18.0.1.0.0.5-py3-none-any.whl`,
  sha256 `37372142326059e51af1046636e82bbea7bca23be22b12630b76118cd4955aff`), fetched
  2026-12-31. The survey names OCA/helpdesk PR #1131 (its 19.0 migration) as the
  starting point; that pull request lives on GitHub, which the implementation container
  cannot reach, so the port starts from the newest published release instead. Nothing
  was written from memory of the pull request.
- Licence: AGPL-3, authors Tecnativa, Nitrokey GmbH and the Odoo Community Association,
  as in `__manifest__.py` and the file headers; it stays AGPL-3
  (`standards/licences.md`).
- Status: ported from 18.0 to 19.0 by issue #298 (survey V2, feature H3). What changed:
  - version 19.0.1.0.0, `development_status` Beta, "open-erp-suite contributors" added
    to the authors;
  - the form editor action is registered in 19.0's `website.form_editor_actions`
    registry and loaded in `website.website_builder_assets` (18.0's
    `@website/js/form_editor_registry` no longer exists); the field whitelist is set by
    a data `<function>` instead of a post-init hook, so an update applies it too;
  - fixes, each with a test seen failing on the plain port first:
    - the public user had read access to every helpdesk team, internal ones included.
      That access is removed; a visitor never needs to read teams;
    - the form editor offered every team and every category, and the options of a
      many2one are written into the page, so internal team names were published. Teams
      now carry **Show in website form** (off by default) and the editor offers only
      those teams, and only categories shown in the portal;
    - the server used any `team_id` or `category_id` sent with the form, so a visitor
      could route a ticket to an internal team by hand. A team is kept only if it is
      active, open to the website form and of the website's company or of none; a
      category only if it is active, shown in the portal and of the website's company or
      of none. Otherwise the ticket is created without it;
    - the ticket belongs to the website's company;
    - each visitor (by network address, kept only as a keyed hash for one day) may send
      `website_helpdesk_mgmt.max_tickets_per_hour` tickets per hour (default 5, 0 = no
      limit); over it the form shows an error and creates nothing;
  - readme fragments `USAGE.md` and `CONFIGURE.md` added; Spanish (`es`) covers every
    string; the template was regenerated;
  - tests added in `tests/` (form, captcha hook, limit, translations) and a browser
    journey (editor and visitor tours).
