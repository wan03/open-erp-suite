# Clean-room record: payment_btcpayserver

- Spec: none of our own. This is a port of an open-source module, not a module written
  from a spec. The work item is issue #222, which links it to the crypto payments of
  issue #216.
- Spec sources: none (no spec session).
- Spec session: none.
- Implementation session(s): f34b83fd-0ddf-4ab8-8516-8b5552e45887, 2026-12-31 (issue
  #222: port from 20.0 to 19.0, security review and fixes, tests, Spanish);
  f9ed92e5-d250-4683-b3b7-7d194259d597, 2026-12-31 (issue #310: its own refund tests run at install, the
  connection block restricted to Settings administrators)
- Reused code: the whole module is the BTCPay Server team's code, GPL-3, from
  github.com/btcpayserver/odoo branch 20.0, commit
  `6be63ea241e02ad69361fa4327f63aec9732a456` (see `VENDORED.md`). Its authors are kept
  in `__manifest__.py`, `readme/CONTRIBUTORS.md` and the file headers; "open-erp-suite
  contributors" was added for our changes. The Spanish of six generic strings of the
  provider record (payment messages, "Code", "Display Name"...) comes from Odoo
  Community's `payment` translations (LGPL-3).
- Licence: GPL-3, as upstream (`standards/licences.md`).
- Encountered forbidden material: none
