# Clean-room record: l10n_do_ecf_receiver_import

- Spec: specs/l10n_do_ecf_receiver_import.md @ 92c9ee8fdf6e93aeab86274d3a7ecbaa7b8c0f7e
  (spec issue #235)
- Spec sources: specs/\_sources/l10n_do_ecf_receiver_import.md @
  92c9ee8fdf6e93aeab86274d3a7ecbaa7b8c0f7e (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 6468f662-4eef-4b4a-a8a0-56186c7ff881, 2026-12-31
- Implementation session: aefe615e-ae48-4256-b1a0-04b38b233aca, 2026-12-31 (issue #245)
- Reused code: none copied from outside this repository. The checks, the DGII status
  query, the bill builder and the reasons are called from this repository's
  `l10n_do_ecf_receiver` (LGPL-3), a dependency. Two of its methods are adapted in this
  module for imported records (the DGII status check, so that a transport error can be
  told apart, and the bill building, so that a hand-chosen journal, an existing empty
  bill and the exchange-rate setting are honoured); both copies are LGPL-3 code of this
  repository and say so where they live. The upload, e-mail and chatter entry points
  extend Odoo Community's `account` import methods (LGPL-3) by inheritance; nothing was
  copied from them.
- Spanish translations (`i18n/es.po`): the texts table and option labels of the spec,
  and the module's own strings translated by the implementer; no Odoo translation or
  documentation was copied.
- Test-only dependency: `xmlsec` (MIT), already used by `l10n_do_ecf_receiver`'s tests,
  signs the suppliers' test documents.
- Encountered forbidden material: none
