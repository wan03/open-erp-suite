# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from .common import RentalCommon


@tagged("post_install", "-at_install")
class TestReturnReminderTemplate(RentalCommon):
    def test_renders_on_empty_rental(self):
        """The return reminder renders on a rental whose optional fields are
        empty, as Odoo renders it on the first rental when the module is
        installed or updated (#242)."""
        rental = self.env["sale.rental"].create({})
        self.assertFalse(rental.partner_id)
        self.assertFalse(rental.end_date)
        template = self.env.ref("sale_rental.mail_template_rental_return_reminder")
        values = template._generate_template(
            rental.ids, ("subject", "body_html", "email_from", "email_to")
        )[rental.id]
        self.assertIn("Reminder", values["subject"])
        self.assertIn("Customer", str(values["body_html"]))
