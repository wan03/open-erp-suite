# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timezone

from dateutil.parser import isoparse

from odoo.exceptions import AccessError, MissingError
from odoo.http import request, route

from odoo.addons.resource_booking.controllers.portal import CustomerPortal


class BookingPortal(CustomerPortal):
    """R53a, R53b: `resource_booking`'s portal cancel and confirm links no
    longer write on a GET (defects U1 and U5)."""

    def _portal_change_allowed(self, booking_sudo):
        """R53a, R53b, R54: the condition under which `resource_booking`'s
        booking page offers its cancel button; confirming uses it too."""
        return bool(booking_sudo.is_modifiable and booking_sudo.state != "canceled")

    def _portal_contact_values(self, booking_sudo):
        """R49: who to contact when changes are closed: the person booked,
        else the organiser."""
        combination = booking_sudo.combination_id
        contact = (
            combination and combination._website_person_users()[:1]
        ) or booking_sudo.user_id
        return {
            "contact_name": contact.name or "",
            "contact_email": contact.email or "",
        }

    def _portal_cancel_page(self, booking_sudo, access_token, **kwargs):
        """R53a: the booking, then a button that POSTs, or R49's sentence."""
        values = self._booking_get_page_view_values(
            booking_sudo, access_token, **kwargs
        )
        values.update(self._portal_contact_values(booking_sudo))
        values.update(
            {
                "page_name": "booking_cancel",
                "can_cancel": self._portal_change_allowed(booking_sudo),
                "access_token": access_token,
                "cancel_action": f"/my/bookings/{booking_sudo.id}/cancel",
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
        if not is_post or not self._portal_change_allowed(booking_sudo):
            return self._portal_cancel_page(booking_sudo, access_token, **kwargs)
        return super().portal_booking_cancel(booking_id, access_token, **kwargs)

    @staticmethod
    def _portal_confirm_when(when):
        """R53b: `when` as a naive UTC datetime, or None when it is missing
        or is not an ISO 8601 date and time with a UTC offset."""
        if not when or not isinstance(when, str):
            return None
        try:
            value = isoparse(when)
        except (ValueError, OverflowError):
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            return None
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def _portal_confirm_page(self, booking_sudo, access_token, when, **kwargs):
        """R53b: the booking and the requested time, then a button that
        POSTs, or R49's sentence."""
        values = self._booking_get_page_view_values(
            booking_sudo, access_token, **kwargs
        )
        tz_name = booking_sudo.type_id.resource_calendar_id.tz or "UTC"
        when_text = booking_sudo._booking_format_when(
            when, None, tz_name, request.env.lang
        )
        values.update(self._portal_contact_values(booking_sudo))
        values.update(
            {
                "page_name": "booking_confirm",
                "can_confirm": self._portal_change_allowed(booking_sudo),
                "access_token": access_token,
                "when": when_text["local_start"].isoformat(),
                "when_text": when_text,
                "confirm_action": f"/my/bookings/{booking_sudo.id}/confirm",
            }
        )
        return request.render("website_resource_booking.portal_booking_confirm", values)

    @route(methods=["GET", "POST"])
    def portal_booking_confirm(
        self, booking_id, access_token=None, when=None, **kwargs
    ):
        """R53b, R83: a GET shows a confirmation page and changes nothing;
        only a POST, whose CSRF token the framework checks, confirms."""
        try:
            booking_sudo = self._get_booking_sudo(booking_id, access_token)
        except (AccessError, MissingError):
            return request.redirect("/my")
        when_utc = self._portal_confirm_when(when)
        if when_utc is None:
            return request.redirect(booking_sudo.get_portal_url(suffix="/schedule"))
        is_post = request.httprequest.method == "POST"
        if not is_post or not self._portal_change_allowed(booking_sudo):
            return self._portal_confirm_page(
                booking_sudo, access_token, when_utc, **kwargs
            )
        return super().portal_booking_confirm(booking_id, access_token, when, **kwargs)
