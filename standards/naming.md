# Naming

1. Nothing in this project uses "Odoo" in its name: not the project, a module, a
   package, a domain or a feature. "Odoo" may appear only in descriptive text that says
   something works _with_ Odoo Community ("for Odoo Community 19.0").
2. A module's technical name MUST NOT equal the technical name of an Odoo Enterprise app
   (for example `marketing_automation`, `helpdesk`, `whatsapp`, `voip`, `sign`,
   `documents`, `appointment`, `web_studio`, `planning`, `social`). Name modules after
   what they do, in OCA style: `<area>_<what>`, for example `marketing_journey` or
   `l10n_do_ecf`. Check OCA for name clashes too.
3. User-visible feature names are our own words. Don't use another product's trademarked
   app or feature names ("Studio", "Spreadsheet" as a product name, and so on).
4. Dominican modules use the `l10n_do_` prefix, as Odoo and OCA do for localisations.
5. Record every new module name in `docs/module-names.md` with a one-line purpose.
