# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R53b of specs/website_resource_booking.md (issue #186): the confirm route
of `resource_booking`'s own portal (defect U5) no longer writes on a GET."""

from datetime import date, datetime
from urllib.parse import urlencode, urlsplit

from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import SANTO_DOMINGO, BookingHttpCase, local


def when_iso(day, hour):
    """`when` as `resource_booking`'s schedule page sends it: ISO 8601 in
    the type's zone, with its offset."""
    return SANTO_DOMINGO.localize(
        datetime.combine(day, datetime.min.time()).replace(hour=hour)
    ).isoformat()


@tagged("post_install", "-at_install")
class TestPortalConfirm(BookingHttpCase):
    def setUp(self):
        super().setUp()
        self.maria = self._maria()
        self.booking = self._backend_book(False, self.maria, user=self.marta)
        self.booking._portal_ensure_token()
        self.token = self.booking.access_token
        self.path = f"/my/bookings/{self.booking.id}/confirm"
        self.when = when_iso(self.day_d, 11)

    def _url(self, path=None, token=None, **params):
        params = {"access_token": token or self.token, "when": self.when, **params}
        params = {key: value for key, value in params.items() if value is not None}
        return f"{path or self.path}?{urlencode(params)}"

    def _forms(self, response):
        return self._tree(response).xpath(
            "//form[contains(@class, 'o_wrb_portal_confirm_form')]"
        )

    def _assert_pending(self, booking=None):
        booking = booking or self.booking
        booking.invalidate_recordset()
        self.assertTrue(booking.active)
        self.assertEqual(booking.state, "pending")
        self.assertFalse(booking.start)
        self.assertFalse(booking.meeting_id)
        self.assertTrue(booking.access_token)

    def _assert_redirect(self, response, path):
        self.assertIn(response.status_code, (302, 303))
        self.assertEqual(urlsplit(response.headers["Location"]).path, path)

    def test_get_changes_nothing(self):
        """R53b, U5: a GET of the portal confirm link, whatever its other
        parameters, shows the requested time and a button that POSTs, and
        changes nothing; neither does a HEAD."""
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
            self.assertEqual(form.xpath(".//input[@name='when']/@value"), [self.when])
            self.assertTrue(form.xpath(".//input[@name='csrf_token']/@value"))
            self.assertTrue(form.xpath(".//button[@type='submit']"))
            when = self._tree(response).xpath(
                "string(//*[contains(@class, 'o_wrb_portal_confirm_when')])"
            )
            self.assertIn(self.day_d.strftime("%m/%d/%Y"), when)
            self.assertIn("11:00", when)
            self.assertIn("America/Santo_Domingo", when)
            self.assertIn("Product demo", response.text)
            self._assert_pending()
        response = self.url_open(self._url(), method="HEAD", allow_redirects=False)
        self.assertNotEqual(response.status_code, 500)
        self._assert_pending()

    def test_get_does_not_move(self):
        """R53b, U5: a GET with another time does not move a booking made
        on the website."""
        booking = self._website_book(local(self.day_d, 10))
        path = f"/my/bookings/{booking.id}/confirm"
        response = self._get(self._url(path=path, token=booking.access_token))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self._forms(response)), 1)
        booking.invalidate_recordset()
        self.assertEqual(booking.start, local(self.day_d, 10))
        self.assertTrue(booking.active)

    def test_bad_when(self):
        """R53b: without a usable `when`, a GET or a POST goes to the
        schedule page and changes nothing."""
        schedule = f"/my/bookings/{self.booking.id}/schedule"
        for when in (None, "tomorrow", self.when[:-6]):
            url = self._url(when=when)
            response = self._get(url)
            self._assert_redirect(response, schedule)
            self.assertIn(f"access_token={self.token}", response.headers["Location"])
        csrf = self._csrf(self._url())
        for when in (None, "tomorrow"):
            data = {"access_token": self.token, "csrf_token": csrf}
            if when:
                data["when"] = when
            response = self.url_open(self.path, data=data, allow_redirects=False)
            self._assert_redirect(response, schedule)
        self._assert_pending()

    @mute_logger("odoo.http")
    def test_post_without_csrf(self):
        """R53b, R83: a POST without a valid CSRF token is refused (400) and
        changes nothing."""
        for data in (
            {"access_token": self.token, "when": self.when},
            {"access_token": self.token, "when": self.when, "csrf_token": "x"},
        ):
            response = self.url_open(self.path, data=data, allow_redirects=False)
            self.assertEqual(response.status_code, 400)
            self._assert_pending()

    def test_schedule_page_form_confirms(self):
        """R53b: the form of `resource_booking`'s schedule page still
        confirms: it POSTs the token, `when` and the CSRF token, then goes
        to the booking's portal page."""
        response = self._get(
            f"/my/bookings/{self.booking.id}/schedule/"
            f"{self.day_d.year}/{self.day_d.month}?access_token={self.token}"
        )
        self.assertEqual(response.status_code, 200)
        forms = self._tree(response).xpath(
            f"//form[@method='post'][.//input[@name='when'][@value='{self.when}']]"
        )
        self.assertEqual(len(forms), 1)
        form = forms[0]
        self.assertEqual(urlsplit(form.get("action")).path, self.path)
        data = {
            name: form.xpath(f".//input[@name='{name}']/@value")[0]
            for name in ("access_token", "when", "csrf_token")
        }
        response = self.url_open(form.get("action"), data=data, allow_redirects=False)
        self._assert_redirect(response, f"/my/bookings/{self.booking.id}")
        self.booking.invalidate_recordset()
        self.assertEqual(self.booking.start, local(self.day_d, 11))
        self.assertEqual(self.booking.state, "confirmed")

    def test_post_time_not_bookable(self):
        """R53b: a POST for a time that cannot be booked goes back to the
        schedule page with the error, as `resource_booking` does. What the
        booking keeps is defect U6, which R53b does not change."""
        csrf = self._csrf(self._url())
        response = self.url_open(
            self.path,
            data={
                "access_token": self.token,
                "when": when_iso(self.day_d, 20),
                "csrf_token": csrf,
            },
            allow_redirects=False,
        )
        self.assertIn(response.status_code, (302, 303))
        location = response.headers["Location"]
        self.assertEqual(
            urlsplit(location).path,
            f"/my/bookings/{self.booking.id}/schedule/{self.day_d:%Y/%m}",
        )
        self.assertIn("error=", location)
        self.booking.invalidate_recordset()
        self.assertNotEqual(self.booking.state, "confirmed")

    def test_wrong_token(self):
        """R53b: without access, a GET or a POST goes to `/my` and changes
        nothing."""
        other = self._backend_book(False, self.maria, user=self.marta)
        other._portal_ensure_token()
        for token in ("wrong", other.access_token):
            self._assert_redirect(self._get(self._url(token=token)), "/my")
        csrf = self._csrf(self._url())
        response = self.url_open(
            self.path,
            data={
                "access_token": other.access_token,
                "when": self.when,
                "csrf_token": csrf,
            },
            allow_redirects=False,
        )
        self._assert_redirect(response, "/my")
        self._assert_pending()
        self._assert_pending(other)

    def test_deadline(self):
        """R53b, R54: after the change deadline the page shows no button but
        R49's sentence, and a POST changes nothing."""
        with freeze_time("2027-03-09 18:00:00"):
            booking = self._backend_book(
                local(date(2027, 3, 10), 10), self.maria, user=self.marta
            )
            booking._portal_ensure_token()
            token = booking.access_token
            path = f"/my/bookings/{booking.id}/confirm"
            when = when_iso(date(2027, 3, 12), 10)
            url = self._url(path=path, token=token, when=when)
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
                data={"access_token": token, "when": when, "csrf_token": csrf},
                allow_redirects=False,
            )
            self.assertEqual(response.status_code, 200)
            self.assertFalse(self._forms(response))
            self.assertTrue(
                self._tree(response).xpath(
                    "//*[contains(@class, 'o_wrb_changes_closed')]"
                )
            )
            booking.invalidate_recordset()
            self.assertEqual(booking.start, local(date(2027, 3, 10), 10))
            self.assertTrue(booking.active)
