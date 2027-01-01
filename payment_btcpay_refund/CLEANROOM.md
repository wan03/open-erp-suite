# Clean-room record: payment_btcpay_refund

- Spec: specs/payment_btcpay_coins.md @ ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (module
  M3, section 9)
- Spec sources: specs/\_sources/payment_btcpay_coins.md @
  ccf0b3443d4509e00d3d3d630de1960fa9bd96e4 (not read by the implementer)
- Spec session: 1e5143b7-1f48-4029-ac22-890c425f0f8f, 2026-12-31
- Implementation session(s): 422c5b65-c4f6-451f-8956-e68ef9c6066a, 2026-12-31;
  f9ed92e5-d250-4683-b3b7-7d194259d597, 2026-12-31 (issue #310: the maintainer's answers
  to the questions of #288, tests that pass with every BTCPay module installed)
- Reused code: none copied. The module extends Odoo Community 19.0 (`payment`,
  `account_payment`, `portal`; LGPL-3), `payment_btcpayserver` (GPL-3) and
  `payment_btcpay_coins` through inheritance. Keccak-256 is written from the published
  Keccak reference (the permutation and the pad10\*1 sponge); the Monero Base58,
  Base58Check and EIP-55 checks from the coins' published formats as the spec describes
  them. The Spanish of the generic chatter, activity and portal fields that
  `mail.thread` and `portal.mixin` add to the task model ("Followers", "Activities"...)
  is taken from Odoo Community's own translations (LGPL-3).
- Licence: GPL-3, because it depends on the GPL-3 `payment_btcpayserver`
  (`standards/licences.md`).
- Encountered forbidden material: none
