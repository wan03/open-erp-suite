# Copyright 2021 Tecnativa - Jairo Llopis
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, api, fields, models
from odoo.tools import email_normalize


class ResourceBooking(models.Model):
    _inherit = "resource.booking"

    expiration = fields.Datetime(
        help=(
            "When will this booking expire if its related quotation is "
            "not confirmed in time?"
        )
    )

    # Temporary fields to avoid overloading database with res.partner records
    # for abandoned eCommerce carts
    prereserved_name = fields.Char()
    prereserved_email = fields.Char()

    def _compute_access_url(self):
        result = super()._compute_access_url()
        index = self.env.context.get("checkout_booking_index")
        if index and len(self) == 1:
            self.access_url = f"/shop/booking/{index}"
        return result

    def _confirm_prereservation(self):
        """Convert prereservation data to actual partners, and confirm booking."""
        affected = self.with_context(dont_notify=True).filtered(
            lambda booking: booking.prereserved_name and booking.prereserved_email
        )
        for booking in affected:
            # The order's company: the cart sync calls this with it
            company_id = self.env.company.id
            # Match the whole address, never as a pattern: "_" and "%" are
            # valid in an email but wildcards for "=ilike".
            partner = self.env["res.partner"]
            normalized = email_normalize(booking.prereserved_email)
            if normalized:
                partner = partner.search(
                    [
                        ("email_normalized", "=", normalized),
                        ("company_id", "in", [company_id, False]),
                    ],
                    limit=1,
                )
            if not partner:
                partner = self.env["res.partner"].create(
                    {
                        "name": booking.prereserved_name,
                        "email": booking.prereserved_email,
                        "company_id": company_id,
                    }
                )
            booking.partner_id = partner.id
            if booking.meeting_id:
                booking.meeting_id.name = booking._get_name_formatted(
                    booking.partner_id, booking.type_id
                )
        affected.write(
            {
                # Partners are already created, so this data is irrelevant now
                "prereserved_email": False,
                "prereserved_name": False,
                # Anti-smartypants safety belt: rotate security token now
                "access_token": False,
            }
        )
        for booking in affected:
            booking._portal_ensure_token()
        # Last, once the attendee and the new token are set: without an
        # expiration this is no longer a hold, and website_resource_booking
        # (when installed) sends the confirmation with them.
        affected.write({"expiration": False})
        # You're confirming some eCommerce sale, so confirm bookings directly
        affected.action_confirm()
        # Notify them
        for booking in affected:
            booking._send_portal_invitation()

    def _send_portal_invitation(self):
        """Queue the portal share email of this booking to its requester.

        This is what filling the share wizard did: opening it computed the
        share link, which gave the booking a new access token, so that the
        wizard sends the tokenised link rather than a signup invitation.
        """
        self.ensure_one()
        self._portal_ensure_token()
        share = (
            self.env["portal.share"]
            .with_context(
                active_id=self.id,
                active_ids=self.ids,
                active_model=self._name,
            )
            .create(
                {
                    "res_model": self._name,
                    "res_id": self.id,
                    "partner_ids": [Command.link(self.partner_id.id)],
                    "note": self.requester_advice,
                }
            )
        )
        # Put invitations in mail queue
        share.with_context(
            mail_notify_force_send=False, mail_create_nosubscribe=True
        ).action_send_mail()

    @api.model
    def _cron_cancel_expired(self, domain=None):
        """Autocancel expired bookings."""
        domain = domain or []
        expired = self.with_context(no_mail_to_attendees=True).search(
            [
                ("expiration", "<", fields.Datetime.now()),
                ("state", "in", ("pending", "scheduled")),
            ]
            + domain
        )
        expired.action_cancel()

    def action_cancel(self):
        """Clean personal/cron data that you will never need again.

        Keeping this information without a clear purpose would incur into legal
        obligations in some countries, so it's better to just dump it.
        """
        # Cancel first: while the expiration is set, the booking is known as a
        # hold that was never announced, so nobody is told about it.
        result = super().action_cancel()
        self.write(
            {"prereserved_name": False, "prereserved_email": False, "expiration": False}
        )
        return result
