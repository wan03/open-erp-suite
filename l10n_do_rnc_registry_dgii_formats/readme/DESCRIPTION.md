Adds supplier-status warnings from the DGII taxpayer list (`l10n_do_rnc_registry`) to
the 606 reports of `l10n_do_dgii_formats`.

When a 606 is generated, each row whose supplier's RNC or cédula is not in DGII's list,
is no longer in it, or is suspended, ceased or deregistered gets a warning with a link
to the bill. The warnings never block the file and never change it. A report-level
warning says when the list has never been imported or is old.
