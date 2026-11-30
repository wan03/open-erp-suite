# Clean-room record: automation_oca_mass_mailing

- Spec: specs/automation_oca_mass_mailing.md @ e06a01c42081a4ebb95d61840e2fce420626156b
  (Part 2 only)
- Spec sources: specs/\_sources/automation_oca_mass_mailing.md @
  e06a01c42081a4ebb95d61840e2fce420626156b (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 177efea8-4dd3-4e2c-a294-224c2976ed3c, 2026-11-26
- Implementation session(s): f4e2d110-c544-4731-982a-019b114c6be5, 2026-11-28
- Reused code: none. The module extends OCA's `automation_oca` (AGPL-3, OCA/automation
  PR #58 at 050bdd1dbf24dd07ba8b0382182dd88e3ad8e210) by inheritance only, and calls
  Odoo Community's `mass_mailing`, `mass_mailing_sms`, `mass_mailing_crm`, `sms`, `utm`
  and `link_tracker` (LGPL-3) through their public methods. No code was copied from
  either.
- Licence: AGPL-3, because the module depends on and extends `automation_oca` (spec 2.1,
  issue #20).
- Encountered forbidden material: none
