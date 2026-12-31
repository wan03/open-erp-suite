# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Confirmation of shop pre-reservations (issue #92, item 1).

These tests pin what `_confirm_prereservation` did when it built the portal
share with `odoo.tests.Form`: the booking gets a partner from the visitor's
name and email, is confirmed, gets a new access token, and its requester gets
the portal invitation with that token and the type's advice.
"""

from datetime import datetime

from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import ShopBookingMixin, at


@tagged("post_install", "-at_install")
class TestPrereservationConfirm(ShopBookingMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.setup_shop_data()
        cls.customer = cls.env["res.partner"].create(
            {"name": "Fictional Buyer", "email": "buyer@example.com"}
        )

    def _prereserved_cart(self, name, email, qty=1):
        """A cart whose bookings the visitor scheduled and named."""
        order = self.make_cart(partner=self.customer, qty=qty)
        bookings = order.resource_booking_ids
        for number, booking in enumerate(bookings):
            booking.write({"start": at(self.monday, 9 + number)})
        bookings.write({"prereserved_name": name, "prereserved_email": email})
        return order, bookings

    def _invitations(self, booking):
        return self.env["mail.message"].search(
            [
                ("model", "=", booking._name),
                ("res_id", "=", booking.id),
                ("subject", "=like", "Invitation to access %"),
            ]
        )

    def test_cart_creates_pending_bookings(self):
        """A cart line of a bookable product gets one pending booking per unit,
        with its expiration, and none for other products."""
        order = self.make_cart(partner=self.customer, qty=2)
        bookings = order.resource_booking_ids
        self.assertEqual(len(bookings), 2)
        self.assertEqual(bookings.mapped("state"), ["pending"] * 2)
        self.assertTrue(all(bookings.mapped("expiration")))
        self.assertEqual(bookings.type_id, self.rbt)

    def test_salesperson_without_booking_rights(self):
        """Issue #92 item 6 (CI installs every module): a salesperson who has
        no access to bookings can still create and edit shop orders, with or
        without bookable products. The cart sync works as superuser, as
        `sale_resource_booking`'s does."""
        salesperson = new_test_user(
            self.env,
            login="fictional_salesperson",
            groups="sales_team.group_sale_salesman",
        )
        self.assertFalse(
            self.env["resource.booking"].with_user(salesperson).has_access("read")
        )
        plain = self.env["product.product"].create(
            {"name": "Fictional plain product", "list_price": 10}
        )
        for product in (plain, self.product):
            with self.subTest(product=product.name):
                order = self.make_cart(
                    partner=self.customer, product=product, user=salesperson
                )
                order.order_line.product_uom_qty = 2
                bookings = order.sudo().resource_booking_ids
                self.assertEqual(len(bookings), 2 if product == self.product else 0)

    def test_confirm_creates_partner_and_confirms(self):
        """Paying the cart turns the pre-reservation into a partner and a
        confirmed booking, and forgets the visitor's data."""
        order, booking = self._prereserved_cart(
            "Fictional Attendee", "attendee@example.com"
        )
        old_token = booking._portal_ensure_token()
        order.action_confirm()
        partner = booking.partner_id
        self.assertEqual(partner.name, "Fictional Attendee")
        self.assertEqual(partner.email, "attendee@example.com")
        self.assertEqual(booking.state, "confirmed")
        self.assertFalse(booking.prereserved_name)
        self.assertFalse(booking.prereserved_email)
        self.assertFalse(booking.expiration)
        self.assertTrue(booking.access_token)
        self.assertNotEqual(booking.access_token, old_token)
        self.assertIn(partner, booking.meeting_id.partner_ids)
        self.assertEqual(
            booking.meeting_id.name, f"Fictional Attendee - {self.rbt.display_name}"
        )

    def test_confirm_sends_portal_invitation(self):
        """The portal share sends the requester (and only them) a link with
        the booking's new token, the type's advice as note, and leaves the
        email in the mail queue."""
        order, booking = self._prereserved_cart(
            "Fictional Attendee", "attendee@example.com"
        )
        order.action_confirm()
        partner = booking.partner_id
        invitation = self._invitations(booking)
        self.assertEqual(len(invitation), 1)
        self.assertEqual(
            invitation.subject, f"Invitation to access {booking.display_name}"
        )
        self.assertEqual(invitation.partner_ids, partner)
        body = str(invitation.body)
        self.assertIn("/mail/view?model=resource.booking", body)
        self.assertIn(f"res_id={booking.id}", body)
        self.assertIn(f"access_token={booking.access_token}", body)
        self.assertIn(f"pid={partner.id}", body)
        self.assertIn("Bring the fictional voucher.", body)
        mails = self.env["mail.mail"].search([("mail_message_id", "=", invitation.id)])
        self.assertTrue(mails)
        self.assertEqual(set(mails.mapped("state")), {"outgoing"})
        self.assertEqual(mails.recipient_ids, partner)

    def test_confirm_one_invitation_per_booking(self):
        """Each booking of the cart gets its own invitation."""
        order, bookings = self._prereserved_cart(
            "Fictional Attendee", "attendee@example.com", qty=2
        )
        order.action_confirm()
        for booking in bookings:
            self.assertEqual(len(self._invitations(booking)), 1)
        self.assertEqual(len(bookings.partner_id), 1)

    def test_confirm_reuses_partner_by_email(self):
        """An existing partner with the same email (any case) is reused."""
        existing = self.env["res.partner"].create(
            {"name": "Fictional Existing", "email": "Existing@Example.com"}
        )
        order, booking = self._prereserved_cart("Another Name", "existing@example.com")
        order.action_confirm()
        self.assertEqual(booking.partner_id, existing)

    def test_confirm_email_is_not_a_pattern(self):
        """Issue #92 item 5: the visitor's email is matched as a whole, never
        as a search pattern. `_` is a valid email character but a wildcard in
        `=ilike`; it must not hand the booking to somebody else."""
        existing = self.env["res.partner"].create(
            {"name": "Fictional Bystander", "email": "a@example.com"}
        )
        order, booking = self._prereserved_cart("Visitor", "_@example.com")
        order.action_confirm()
        self.assertNotEqual(booking.partner_id, existing)
        self.assertEqual(booking.partner_id.email, "_@example.com")
        self.assertFalse(self._invitations(booking).partner_ids & existing)

    def test_buyer_is_default_attendee(self):
        """A buyer with an account pre-reserves in their own name: their
        booking is confirmed to them, with their invitation."""
        order = self.make_cart(partner=self.customer)
        booking = order.resource_booking_ids
        self.assertEqual(booking.prereserved_name, "Fictional Buyer")
        self.assertEqual(booking.prereserved_email, "buyer@example.com")
        booking.start = at(self.monday, 9)
        order.action_confirm()
        self.assertEqual(booking.partner_id, self.customer)
        self.assertEqual(self._invitations(booking).partner_ids, self.customer)

    def test_visitor_cart_without_data_not_confirmed_to_anybody(self):
        """Bookings of a visitor's cart that were never named keep their
        partner and get no invitation."""
        order = self.make_cart()
        booking = order.resource_booking_ids
        self.assertFalse(booking.prereserved_email)
        # The visitor's partner is archived; the shop reads bookings as the
        # route does.
        booking = booking.with_context(active_test=False)
        booking.start = at(self.monday, 9)
        booking._confirm_prereservation()
        self.assertEqual(booking.partner_id, self.website.user_id.partner_id)
        self.assertFalse(self._invitations(booking))

    def test_expired_booking_canceled_and_data_cleared(self):
        """The expiry cron cancels pre-reservations of abandoned carts and
        forgets the visitor's data."""
        order, booking = self._prereserved_cart(
            "Fictional Attendee", "attendee@example.com"
        )
        booking.expiration = datetime(2000, 1, 3, 9)
        self.env["resource.booking"]._cron_cancel_expired()
        self.assertEqual(booking.state, "canceled")
        self.assertFalse(booking.prereserved_name)
        self.assertFalse(booking.prereserved_email)
        self.assertEqual(order.state, "draft")

    def test_new_partner_gets_the_company_of_the_order(self):
        """The attendee's partner belongs to the order's company, whatever the
        main company of the user who confirms the order."""
        order, booking = self._prereserved_cart(
            "Fictional Attendee", "attendee@example.com"
        )
        other = self.env["res.company"].create({"name": "Fictional Other Company"})
        user = new_test_user(
            self.env,
            login="fictional_other_manager",
            groups="sales_team.group_sale_manager",
            company_id=other.id,
            company_ids=[Command.set((other | order.company_id).ids)],
        )
        order.with_user(user).with_context(
            allowed_company_ids=(other | order.company_id).ids
        ).action_confirm()
        self.assertEqual(booking.partner_id.email, "attendee@example.com")
        self.assertEqual(booking.partner_id.company_id, order.company_id)

    # With website_resource_booking, which sends its own booking emails

    def _booking_emails(self, booking):
        """Messages sent about the booking, except the portal invitation."""
        return (
            self.env["mail.message"].search(
                [
                    ("model", "=", booking._name),
                    ("res_id", "=", booking.id),
                    ("message_type", "=", "comment"),
                    ("partner_ids", "!=", False),
                ]
            )
            - self._invitations(booking)
        )

    def _require_booking_emails(self):
        if "booking_emails" not in self.rbt._fields:
            self.skipTest("website_resource_booking is not installed")
        self.rbt.booking_emails = True

    def test_booking_email_only_once_paid(self):
        """A booking held in a cart is not announced as confirmed. Its
        attendee gets the confirmation, with working links, when the order is
        confirmed."""
        self._require_booking_emails()
        order, booking = self._prereserved_cart(
            "Fictional Attendee", "attendee@example.com"
        )
        booking.start = at(self.monday, 11)
        self.assertFalse(self._booking_emails(booking))
        order.action_confirm()
        email = self._booking_emails(booking)
        self.assertEqual(len(email), 1)
        self.assertEqual(email.partner_ids, booking.partner_id)
        self.assertEqual(email.partner_ids.email, "attendee@example.com")
        self.assertIn(f"token={booking.access_token}", str(email.body))

    def test_no_booking_email_for_an_abandoned_cart(self):
        """A hold that expires was never announced: nobody is told about it."""
        self._require_booking_emails()
        order, booking = self._prereserved_cart(
            "Fictional Attendee", "attendee@example.com"
        )
        booking.expiration = datetime(2000, 1, 3, 9)
        self.env["resource.booking"]._cron_cancel_expired()
        self.assertEqual(booking.state, "canceled")
        self.assertFalse(self._booking_emails(booking))
