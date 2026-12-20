This module keeps a local copy of the list of all taxpayers that DGII (Dirección
General de Impuestos Internos) publishes as a free download, and uses it in Odoo
Community 19.0:

- **Number checks**: RNC (9 digits) and cédula (11 digits) are normalised and their
  check digit verified; a number that is in DGII's list is accepted even when its check
  digit is not, also by Community's Tax ID check.
- **Partners**: typing a Dominican Tax ID on a new partner fills its name from the list
  and shows the taxpayer's status, regime, activity and start date. Partners can be
  filtered by their DGII status.
- **Invoices and vendor bills**: a banner warns when the partner is suspended, ceased,
  deregistered or not in the list. A per-company policy can refuse posting vendor bills
  of closed or inactive suppliers.
- **Import**: the list is downloaded every week (once an administrator switches it on and
  confirms DGII's terms of use), or uploaded by hand. A damaged or cut-off file never
  changes the registry: it is read into a staging area, checked, and applied only then.

The list is shared by every company of the database. Nothing is downloaded until an
administrator asks for it, and no part of DGII's list ships with the module.

The 606 supplier checks are in `l10n_do_rnc_registry_dgii_formats`, installed
automatically with `l10n_do_dgii_formats`.
