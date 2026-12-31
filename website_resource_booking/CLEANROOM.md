# Clean-room record: website_resource_booking

- Spec: specs/website_resource_booking.md @ 13d532118a3047367c692103348daf84a525916a
  (sections C, D and E, R25-R66, with R78, R80-R86 for this module's models, pages and
  screens; acceptance tests 22-53, 63-66 and the reminder parts of 62; spec issue #43,
  PR #75)
- Spec sources: specs/\_sources/website_resource_booking.md @
  13d532118a3047367c692103348daf84a525916a (not read by the implementation session, as
  `standards/role-impl.md` requires)
- Spec session: 69cb4e67-e208-4736-a22d-437ed4f0ceb6, 2026-11-30
- Implementation session(s): c4b3f753-5b8b-4dba-96e5-9e3c60f195a2, 2026-12-22 (issue
  #96); d146b79a-ff94-4aa9-955e-0de652000e32, 2026-12-22 (issue #132: R53a and the
  second paragraph of acceptance test 46, written into the spec by the same issue, which
  allows it; the rule describes `resource_booking`'s own portal route, read from its
  AGPL-3 source); bf397252-f6d3-4f83-9fca-0dc2c3b4950c, 2026-12-24 (issue #186: R53b, U5
  and the third paragraph of acceptance test 46, written into the spec by the same
  issue, which allows it; the rule describes `resource_booking`'s own portal confirm
  route, read from its AGPL-3 source); 19005924-aa2b-4c41-833e-f6ba5307698c, 2026-12-31
  (issue #242: the four email templates render without `booking_mail`, which
  `mail.template` now computes, so that install and update work on a database with
  bookings; no new requirement)
- Reused code: none. The module extends OCA's `resource_booking` 19.0.1.0.2 (AGPL-3,
  installed from PyPI as `odoo-addon-resource_booking`) and our
  `resource_booking_policy` and `resource_booking_question` by model and view
  inheritance only, and overrides `resource_booking`'s portal cancel and confirm routes
  by controller inheritance (R53a, R53b); no code was copied from them. It uses Odoo
  Community (LGPL-3) through its public APIs: `website.published.multi.mixin`,
  `portal.mixin`, `mail.thread.message_post`, `mail.template` rendering,
  `ir.http._verify_request_recaptcha_token`, the `ReCaptcha` helper of
  `google_recaptcha`, `calendar.attendee._notify_attendees` and the website's public
  interactions. Calendar files are built with `vobject` (Apache-2.0, a Community
  requirement) following RFC 5545 and RFC 5546. The wording of pages and emails is our
  own.
- Licence: AGPL-3, because the module depends on the AGPL-3 `resource_booking`
  (`standards/licences.md`); the spec's module table says LGPL-3.
- Encountered forbidden material: none
