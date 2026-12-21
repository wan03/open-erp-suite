# Clean-room record: l10n_do_bank_statement_import

- Spec: specs/l10n_do_bank_statement_import.md @
  9a7d3220f2d4339fd825f77137f19a01ecf46870
- Spec sources: specs/\_sources/l10n_do_bank_statement_import.md @
  9a7d3220f2d4339fd825f77137f19a01ecf46870 (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 66312ef7-5f01-48f0-9cbe-66ccbd7b6730, 2026-11-30
- Implementation session(s): 701a0a07-3fd6-42d8-9e42-97861c2c4026, 2026-11-30
- Reused code: none. The module is data only: two records of OCA's
  `account.statement.import.sheet.mapping` model (`account_statement_import_sheet_file`
  19.0.2.0.3.4, AGPL-3), loaded through Odoo Community's XML data loader. The tests
  drive OCA's import wizard through its public methods, as OCA's own tests do.
- Licence: AGPL-3, because both dependencies (`account_statement_import_sheet_file` and
  `account_statement_import_sheet_file_xlsx`) are AGPL-3 (`standards/licences.md`). The
  spec's R1/R2 say LGPL-3; issue #131 and `standards/licences.md` take precedence.
- Bank layouts: none. No bank's file layout was used; the templates' column names are
  the spec's own design (R7, R29).
- Encountered forbidden material: none
