# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, MissingError
from odoo.http import request, route

from odoo.addons.resource_booking.controllers.portal import CustomerPortal


class BookingPortalCancel(CustomerPortal):
    """R53a: `resource_booking`'s portal cancel link no longer cancels on a
    GET (defect U1)."""

    def _portal_cancel_allowed(self, booking_sudo):
        """R53a, R54: the condition under which `resource_booking`'s booking
        page offers its cancel button."""
        return bool(booking_sudo.is_modifiable and booking_sudo.state != "canceled")

    def _portal_cancel_page(self, booking_sudo, access_token, **kwargs):
        """R53a: the booking, then a button that POSTs, or R49's sentence."""
        values = self._booking_get_page_view_values(
            booking_sudo, access_token, **kwargs
        )
        # R49: who to contact when changes are closed: the person booked,
        # else the organiser.
        combination = booking_sudo.combination_id
        contact = (
            combination and combination._website_person_users()[:1]
        ) or booking_sudo.user_id
        values.update(
            {
                "page_name": "booking_cancel",
                "can_cancel": self._portal_cancel_allowed(booking_sudo),
                "access_token": access_token,
                "cancel_action": f"/my/bookings/{booking_sudo.id}/cancel",
                "contact_name": contact.name or "",
                "contact_email": contact.email or "",
            }
        )
        return request.render("website_resource_booking.portal_booking_cancel", values)

    @route(methods=["GET", "POST"])
    def portal_booking_cancel(self, booking_id, access_token=None, **kwargs):
        """R53a, R83: a GET shows a confirmation page and changes nothing;
        only a POST, whose CSRF token the framework checks, cancels."""
        try:
            booking_sudo = self._get_booking_sudo(booking_id, access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")
        is_post = request.httprequest.method == "POST"
        if not is_post or not self._portal_cancel_allowed(booking_sudo):
            return self._portal_cancel_page(booking_sudo, access_token, **kwargs)
        return super().portal_booking_cancel(booking_id, access_token, **kwargs)
