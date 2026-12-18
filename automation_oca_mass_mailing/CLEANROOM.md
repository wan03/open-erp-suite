# Clean-room record: automation_oca_mass_mailing

- Spec: specs/automation_oca_mass_mailing.md @ f9c0b08b0f11e80846a35932780990443748a27a
  (Part 2 only; revision of 2026-11-30, issue #34: section G, R47 to R56). Earlier
  implementations followed the spec @ 625a6425535b0e4f829906a8831cb0d3f9303d00 (issue
  #28) and @ e06a01c42081a4ebb95d61840e2fce420626156b (first version).
- Spec sources: specs/\_sources/automation_oca_mass_mailing.md @
  f9c0b08b0f11e80846a35932780990443748a27a (not read by the implementation sessions, as
  `standards/role-impl.md` requires)
- Spec session: 177efea8-4dd3-4e2c-a294-224c2976ed3c, 2026-11-26;
  36c5cd8f-d866-42c3-acae-4efef59b9e6b (revision, #28), 2026-11-30;
  4d9da605-f5b2-48be-9caa-40fcaae3296f (revision, #34: section G), 2026-11-30
- Implementation session(s): f4e2d110-c544-4731-982a-019b114c6be5, 2026-11-28;
  258019dc-936c-4691-bc38-e3d434c8098b (issue #32: revised tests 6, 15, 18, 19,
  `phonenumbers`, R44 unsubscribe, R42 and R46 CRM figures), 2026-11-30;
  4f8f6049-19d2-4d54-a7da-19c33f9d6b96 (issue #55: section G, queued sending in batches,
  R47 to R56), 2026-11-30
- Reused code: one adaptation of Odoo Community code (LGPL-3, reuse allowed by AGENTS.md
  rule 16): `mail.render.mixin._shorten_links_together` (issue #55, R54) follows the
  steps of `link_tracker`'s `mail.render.mixin._shorten_links` (Copyright Odoo S.A.), so
  that a group of email bodies gets its link trackers in one lookup; the docstring
  credits it. Nothing else was copied. The module extends OCA's `automation_oca`
  (AGPL-3, OCA/automation PR #58 at 050bdd1dbf24dd07ba8b0382182dd88e3ad8e210) by
  inheritance only, and calls Odoo Community's `mass_mailing`, `mass_mailing_sms`,
  `mass_mailing_crm`, `sms`, `utm`, `link_tracker` and `phone_validation` (LGPL-3)
  through their public methods. The unsubscribe headers of R44 follow the names the spec
  gives and RFC 2369 / RFC 8058. Section G overrides automation_oca's step job,
  participant step run, `_fill_childs` and `resource_ref` compute through inheritance,
  written from the spec and from the public methods of Community's `ir.cron`
  (`_trigger`, `_commit_progress`) and ORM (`try_lock_for_update`, `lock_for_update`,
  savepoints). The grouped rendering builds its composer and its children with the same
  values as automation_oca's `_run_mail` and `_fill_childs` (written anew, not copied).
- Python library: `phonenumbers` 8.12.57 (Apache-2.0), used through Community's
  `phone_validation`; not bundled. The integration checks I1 to I4
  (`tests/volume/run_volume_checks.py`, not part of the module's runtime) use the SMTP
  catcher `aiosmtpd` 1.4.6 (Apache-2.0), as the spec names it.
- Licence: AGPL-3, because the module depends on and extends `automation_oca` (spec 2.1,
  issue #20).
- Encountered forbidden material: none
