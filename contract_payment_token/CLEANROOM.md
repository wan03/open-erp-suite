# Clean-room record: contract_payment_token

- Spec: specs/contract_recurring_revenue.md @ 4e1be49c808dd84792d96e6afa76ee51a195e0fe
  (sections C, D and E, R18-R38, with R49 and R50 of section G; acceptance tests 10-23,
  40 and 41; spec issue #85, PR #120)
- Spec sources: specs/\_sources/contract_recurring_revenue.md @
  4e1be49c808dd84792d96e6afa76ee51a195e0fe (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 00c92b9c-4e5a-4bd0-9b24-72fbc796e218, 2026-11-30
- Implementation session(s): 65099b1c-5209-4fce-9116-dace5a7e770a, 2026-12-29 (issue
  #191); 3d763abd-108e-499b-9e7f-e1b94da66011, 2026-12-29 (issue #198: `payment_demo`
  made test-only, its tests moved to `contract_payment_token_demo_test`; resume cancels
  the draft transactions of unknown attempts, R28 and R32 as amended for issue #191);
  19005924-aa2b-4c41-833e-f6ba5307698c, 2026-12-31 (issue #242: the R38 templates render
  on any journal entry, so that the module installs on a database with invoices; no new
  requirement)
- Reused code: none. The module extends OCA `contract` 19.0.1.7.1.4 and
  `contract_termination` 19.0.1.0.2 (AGPL-3, installed from PyPI) by model, view and
  controller inheritance only; no code was copied from them, from OCA
  `contract_payment_auto` or from OCA PRs #1586 and #118. It uses Odoo Community
  (LGPL-3) through its public APIs: `payment.transaction` (`_charge_with_token`,
  `_post_process`, `_update_state`), `payment.token.get_linked_records_info`,
  `account.move.send._generate_and_send_invoices`, `mail.template._render_field`,
  `mail.thread` and `mail.activity.mixin`.
- Licence: AGPL-3, because the module depends on the AGPL-3 OCA contract modules
  (`standards/licences.md`), as the spec's module table says.
- Encountered forbidden material: none
