# Vendored from OCA, ported here

- Source: OCA/e-commerce branch 19.0 (version 19.0.1.0.1), commit
  `026b8adb69bdd479621e5de9a1fc818c96cf6dc9` (fetched 2026-12-31).
- Licence: AGPL-3, authors as in `__manifest__.py`; it stays AGPL-3
  (`standards/licences.md`).
- Status: copied verbatim and marked `"installable": False`, then ported by issue #92
  (survey P14): installable on 19.0, tests pass in this repository's CI.
- Dependency: `sale_resource_booking` 19.0, released (pinned in
  `test-requirements.txt`).

## Changes made here (issue #92)

- `models/resource_booking.py`, `controllers/main.py`: no import of `odoo.tests`. Odoo
  19 logged an error each time the module loaded outside test mode, which failed CI's
  log check.
  - The portal invitation sent when a shop order is confirmed creates the `portal.share`
    wizard with its values (booking, requester, the type's advice as note) after giving
    the booking a new access token, instead of filling the wizard through a test form.
    Same email, link and recipient.
  - The confirm route writes the start on the booking. Its stop, duration and resource
    combination follow from it, as they did through the test form.
- `models/resource_booking.py`: the visitor's email is matched against existing partners
  as a whole normalised address. It was an `=ilike` pattern, so `_` or `%` in an address
  could give the booking, and its invitation, to another partner.
- `controllers/main.py`, the public `/shop/booking/...` routes:
  - a time that is not free was answered with a server error: Odoo 19's
    `ValidationError` has no `name` attribute. The visitor now goes back to the calendar
    with the reason;
  - only a time that the booking's calendar offers is accepted. Before, a time in the
    past, between two slots, or inside the minimum notice could be booked, because
    `resource_booking` does not check them when a start is written;
  - the start is written in a savepoint as a portal user would write it
    (`using_portal`), so a refused time leaves nothing half done;
  - a malformed, missing or out-of-range `when`, and a missing name or an invalid email,
    send the visitor back with a message instead of a server error. The name is stripped
    and the email stored normalised;
  - a month outside 1 to 12, or a year the calendar cannot show, redirects to the
    current month instead of a server error;
  - index 0 no longer means the cart's last booking;
  - confirming only accepts POST, whose CSRF token Odoo checks. A GET link could
    pre-reserve a slot in the visitor's cart.
- `models/sale_order_line.py`: the cart sync of bookings works as superuser, as
  `sale_resource_booking`'s own sync does. It ran with the rights of whoever edited the
  order, so a salesperson without access to bookings could not create or change any
  website order, even without bookable products (seen when CI installs every module).
- `models/resource_booking.py`: the partner created for the attendee belongs to the
  order's company; it got the main company of the user who confirmed the order. A
  confirmed booking gets its new token before its expiration is cleared, and a cancelled
  one keeps its expiration until it is cancelled, so that `website_resource_booking`,
  when installed, sends its confirmation once the order is confirmed and says nothing
  about abandoned carts.
- `tests/test_ui.py`: when `website_resource_booking` is installed too, the test turns
  off that module's booking emails on its booking type, since they replace the calendar
  invitations the test checks.
- `tests/`: new tests for the above (`test_prereservation.py`, `test_shop_routes.py`,
  `test_no_test_imports.py`), and `test_policy.py`, which checks that shop bookings
  respect `resource_booking_policy`'s notice, horizon, buffers and seats when that
  module is installed too (skipped otherwise).
- `i18n/`: the template is exported again from this version and `es.po` covers every
  term.
- `__manifest__.py`: installable, version 19.0.1.0.2, `open-erp-suite contributors`
  added to the authors (the original authors are kept), website of this repository.
- `CLEANROOM.md` (new).
