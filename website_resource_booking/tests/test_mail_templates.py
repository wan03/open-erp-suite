# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #242: the booking email templates (R56-R64) render on any booking,
also without the values `_booking_send_email` gives them.

When a mail template is created or written (module install and update),
Community renders it on the first record of its model
(``mail.template._check_can_be_rendered``). The preview and the email composer
render it too. None of them knows about ``booking_mail``.
"""

from datetime import date

from odoo.tests import freeze_time, tagged

from .common import T0, BookingCase, local

TEMPLATES = (
    "website_resource_booking.mail_template_booking_confirmation",
    "website_resource_booking.mail_template_booking_change",
    "website_resource_booking.mail_template_booking_cancellation",
    "website_resource_booking.mail_template_booking_reminder",
)
# Wednesday after T0, inside the office hours of fixture F.
WED = date(2027, 3, 10)


@tagged("post_install", "-at_install")
class TestBookingTemplatesRender(BookingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.templates = cls.env["mail.template"].browse(
            [cls.env.ref(xmlid).id for xmlid in TEMPLATES]
        )
        # No time, no requester, no organiser, no location, no answers.
        cls.empty = cls.env["resource.booking"].create(
            {"type_id": cls.room_hire.id, "partner_ids": [], "user_id": False}
        )

    def _render_all(self, booking):
        results = {}
        for template in self.templates:
            for fname in sorted(template._get_dynamic_field_names()):
                results[(template.name, fname)] = template._render_field(
                    fname, booking.ids, compute_lang=True
                )[booking.id]
        return results

    def test_booking_without_time_or_requester(self):
        """Issue #242, R57-R63: the four templates render, without
        `booking_mail`, on a booking with every optional field empty."""
        self.assertFalse(self.empty.start)
        self.assertFalse(self.empty.partner_ids)
        results = self._render_all(self.empty)
        for (template_name, fname), rendered in results.items():
            self.assertNotIn("False", str(rendered), (template_name, fname))
        for template in self.templates:
            self.assertIn(
                "Room hire", results[(template.name, "subject")], template.name
            )

    @freeze_time(T0)
    def test_booking_with_time(self):
        """Issue #242, R57: without `booking_mail`, a template shows the
        values the module computes for the booking."""
        maria = self._maria(lang="en_US")
        booking = self._backend_book(local(WED, 10), maria)
        confirmation = self.env.ref(TEMPLATES[0])
        body = str(confirmation._render_field("body_html", booking.ids)[booking.id])
        self.assertIn("Product demo", body)
        self.assertIn("10:00", body)
        self.assertIn("María Rodríguez", body)
        results = self._render_all(booking)
        for (template_name, fname), rendered in results.items():
            self.assertNotIn("False", str(rendered), (template_name, fname))

    def test_install_check(self):
        """Issue #242: the check Community runs when the data file is loaded
        (install and update) passes on a database with bookings."""
        self.assertTrue(self.env["resource.booking"].search([], limit=1))
        for booking in self.env["resource.booking"].search([]):
            with self.subTest(booking=booking.id):
                for template in self.templates:
                    for fname in template._get_dynamic_field_names():
                        template._render_field(fname, booking.ids)
        self.templates._check_can_be_rendered()
        for template in self.templates:
            template.write({"body_html": template.body_html})

    def test_new_template(self):
        """Issue #242: a template that has no XML id yet renders too. On a
        first install the check runs when the template is created, before its
        XML id is; a duplicated template never has one."""
        for template in self.templates:
            with self.subTest(template=template.name):
                duplicate = template.copy()
                subject = duplicate._render_field("subject", self.empty.ids)
                self.assertIn("Room hire", subject[self.empty.id])

    def test_other_template(self):
        """A template on bookings that does not use `booking_mail` renders as
        Community does."""
        other = self.env["mail.template"].create(
            {
                "name": "Plantilla propia",
                "model_id": self.env.ref("resource_booking.model_resource_booking").id,
                "subject": "Reserva {{ object.type_id.name }}",
            }
        )
        self.assertIsNone(other._booking_mail_kind())
        subject = other._render_field("subject", self.empty.ids)
        self.assertEqual(subject[self.empty.id], "Reserva Room hire")
