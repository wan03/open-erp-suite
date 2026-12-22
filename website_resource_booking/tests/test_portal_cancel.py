# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R53a of specs/website_resource_booking.md (issue #132): the cancel link of
`resource_booking`'s own portal (defect U1) no longer cancels on a GET."""

from datetime import date
from urllib.parse import urlsplit

from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import BookingHttpCase, local


@tagged("post_install", "-at_install")
class TestPortalCancel(BookingHttpCase):
    def setUp(self):
        super().setUp()
        self.booking = self._website_book(local(self.day_d, 10))
        self.token = self.booking.access_token
        self.path = f"/my/bookings/{self.booking.id}/cancel"

    def _url(self, token=None, **params):
        params = {"access_token": token or self.token, **params}
        query = "&".join(f"{key}={value}" for key, value in params.items())
        return f"{self.path}?{query}"

    def _forms(self, response):
        return self._tree(response).xpath(
            "//form[contains(@class, 'o_wrb_portal_cancel_form')]"
        )

    def _assert_active(self, booking=None):
        booking = booking or self.booking
        booking.invalidate_recordset()
        self.assertTrue(booking.active)
        self.assertTrue(booking.meeting_id)
        self.assertTrue(booking.access_token)

    def test_get_changes_nothing(self):
        """R53a, U1: a GET of the portal cancel link, whatever its
        parameters, shows a page with a button that POSTs, and changes
        nothing; neither does a HEAD."""
        for url in (
            self._url(),
            self._url(confirm="1", submit="1", csrf_token="x"),
        ):
            response = self._get(url)
            self.assertEqual(response.status_code, 200, url)
            forms = self._forms(response)
            self.assertEqual(len(forms), 1, url)
            form = forms[0]
            self.assertEqual(form.get("method"), "post")
            self.assertEqual(form.get("action"), self.path)
            self.assertEqual(
                form.xpath(".//input[@name='access_token']/@value"), [self.token]
            )
            self.assertTrue(form.xpath(".//input[@name='csrf_token']/@value"))
            self.assertTrue(form.xpath(".//button[@type='submit']"))
            self.assertIn("Product demo", response.text)
            self._assert_active()
        response = self.url_open(self._url(), method="HEAD", allow_redirects=False)
        self.assertNotEqual(response.status_code, 500)
        self._assert_active()

    def test_link_of_portal_page(self):
        """R53a, U1: the cancel link of `resource_booking`'s booking page
        (the one a mail scanner would open) leads to the confirmation page
        and cancels nothing."""
        response = self._get(
            f"/my/bookings/{self.booking.id}?access_token={self.token}"
        )
        self.assertEqual(response.status_code, 200)
        links = self._tree(response).xpath(
            f"//a[contains(@href, '/my/bookings/{self.booking.id}/cancel')]/@href"
        )
        self.assertTrue(links)
        response = self._get(links[0])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self._forms(response)), 1)
        self._assert_active()

    @mute_logger("odoo.http")
    def test_post_without_csrf(self):
        """R53a, R83: a POST without a valid CSRF token is refused (400) and
        cancels nothing."""
        for data in (
            {"access_token": self.token},
            {"access_token": self.token, "csrf_token": "not-a-token"},
        ):
            response = self.url_open(self.path, data=data, allow_redirects=False)
            self.assertEqual(response.status_code, 400)
            self._assert_active()

    def test_post_cancels(self):
        """R53a: a POST with the access token and a valid CSRF token cancels
        as `resource_booking` does, then goes to `/my`; R60's email is
        sent."""
        meeting = self.booking.meeting_id
        maria = self.booking.partner_id
        mails_before = self._mails_to(maria)
        csrf = self._csrf(self._url())
        response = self.url_open(
            self.path,
            data={"access_token": self.token, "csrf_token": csrf},
            allow_redirects=False,
        )
        self.assertIn(response.status_code, (302, 303))
        self.assertEqual(urlsplit(response.headers["Location"]).path, "/my")
        self.booking.invalidate_recordset()
        self.assertFalse(self.booking.active)
        self.assertEqual(self.booking.state, "canceled")
        self.assertFalse(self.booking.meeting_id)
        self.assertFalse(meeting.exists())
        self.assertFalse(self.booking.access_token)
        new_mails = self._mails_to(maria) - mails_before
        self.assertEqual(len(new_mails), 1)
        # The old link no longer opens anything (R55).
        response = self._get(self._url())
        self.assertEqual(urlsplit(response.headers.get("Location", "")).path, "/my")
        self.assertFalse(self._forms(response))

    def test_wrong_token(self):
        """R53a: without access, a GET or a POST goes to `/my` and changes
        nothing."""
        other = self._website_book(local(self.day_d, 11))
        for token in ("wrong", other.access_token):
            response = self._get(self._url(token=token))
            self.assertIn(response.status_code, (302, 303))
            self.assertEqual(urlsplit(response.headers["Location"]).path, "/my")
        csrf = self._csrf(self._url())
        response = self.url_open(
            self.path,
            data={"access_token": other.access_token, "csrf_token": csrf},
            allow_redirects=False,
        )
        self.assertIn(response.status_code, (302, 303))
        self.assertEqual(urlsplit(response.headers["Location"]).path, "/my")
        self._assert_active()
        self._assert_active(other)

    def test_deadline(self):
        """R53a, R54: after the change deadline the page shows no button but
        R49's sentence, and a POST changes nothing."""
        maria = self.booking.partner_id
        with freeze_time("2027-03-09 18:00:00"):
            booking = self._backend_book(
                local(date(2027, 3, 10), 10), maria, user=self.marta
            )
            booking._portal_ensure_token()
            token = booking.access_token
            path = f"/my/bookings/{booking.id}/cancel"
            url = f"{path}?access_token={token}"
            response = self._get(url)
            self.assertEqual(response.status_code, 200)
            self.assertFalse(self._forms(response))
            closed = self._tree(response).xpath(
                "string(//*[contains(@class, 'o_wrb_changes_closed')])"
            )
            self.assertIn("Ana Pérez", closed)
            self.assertIn("ana@example.com", closed)
            csrf = self._csrf(url)
            response = self.url_open(
                path,
                data={"access_token": token, "csrf_token": csrf},
                allow_redirects=False,
            )
            self.assertEqual(response.status_code, 200)
            self.assertFalse(self._forms(response))
            self.assertTrue(
                self._tree(response).xpath(
                    "//*[contains(@class, 'o_wrb_changes_closed')]"
                )
            )
            self._assert_active(booking)
