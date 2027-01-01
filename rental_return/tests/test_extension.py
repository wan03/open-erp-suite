# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import Form, freeze_time, tagged

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestExtension(RentalReturnCommon):
    def _extend(self, rental, end_date, moment, user=None):
        rental = rental.with_user(user) if user else rental
        with freeze_time(local(moment)):
            action = rental.action_rental_extend()
            wizard = Form(
                self.env["rental.extend.wizard"]
                .with_user(rental.env.user)
                .with_context(**action["context"])
            )
            wizard.end_date = end_date
            result = wizard.save().action_create_quotation()
        return self.env["sale.order"].browse(result["res_id"])

    def test_t13_extension_after_due_date(self):
        """T13 (R18, R16): at 03-05 10:00, "Extend rental" on RA makes a
        quotation with an extension line 2027-03-04 -> 2027-03-06, quantity
        2, subtotal 9,000.00, and the banner. Once confirmed, the due moment
        is 2027-03-06 18:00, RA leaves the overdue list, and the late-fee
        extension point is told."""
        order, rental = self._rental_ra()
        quotation = self._extend(
            rental, date(2027, 3, 6), "2027-03-05 10:00", self.user_sal
        )
        self.assertEqual(quotation.state, "draft")
        self.assertEqual(quotation.partner_id, order.partner_id)
        self.assertEqual(quotation.type_id, order.type_id)
        self.assertTrue(quotation.is_rental_order)
        line = quotation.order_line
        self.assertEqual(line.rental_type, "rental_extension")
        self.assertEqual(line.extension_rental_id, rental)
        self.assertEqual(line.product_id, self.s_gen)
        self.assertEqual(str(line.start_date), "2027-03-04")
        self.assertEqual(str(line.end_date), "2027-03-06")
        self.assertEqual(line.rental_qty, 2)
        self.assertEqual(line.price_subtotal, 9000.0)
        with freeze_time(local("2027-03-05 10:00")):
            quotation.invalidate_recordset(["rental_extension_covers_past"])
            self.assertTrue(quotation.rental_extension_covers_past)
            self.assertIn(
                rental, self.env["sale.rental"].search([("is_overdue", "=", True)])
            )
        calls = []
        Rental = type(self.env["sale.rental"])
        with (
            patch.object(
                Rental,
                "_rental_return_on_due_moment_change",
                lambda rentals: calls.append(rentals),
            ),
            freeze_time(local("2027-03-05 10:00")),
        ):
            quotation.action_confirm()
        self.assertEqual(calls, [rental])
        self.assertEqual(rental.due_at, local("2027-03-06 18:00"))
        with freeze_time(local("2027-03-05 10:00")):
            rental.invalidate_recordset(["is_overdue"])
            self.assertFalse(rental.is_overdue)
            self.assertNotIn(
                rental, self.env["sale.rental"].search([("is_overdue", "=", True)])
            )
            quotation.invalidate_recordset(["rental_extension_covers_past"])
            self.assertFalse(quotation.rental_extension_covers_past)

    def test_r18_extension_before_due_date_has_no_banner(self):
        """R18: an extension agreed before the due date has no banner."""
        _order, rental = self._rental_ra()
        quotation = self._extend(rental, date(2027, 3, 5), "2027-03-02 10:00")
        with freeze_time(local("2027-03-02 10:00")):
            quotation.invalidate_recordset(["rental_extension_covers_past"])
            self.assertFalse(quotation.rental_extension_covers_past)

    def test_r18_end_date_checked(self):
        """R18: the new end date cannot be before the extension's start."""
        _order, rental = self._rental_ra()
        with self.assertRaises(UserError):
            self._extend(rental, date(2027, 3, 3), "2027-03-02 10:00")

    def test_r79_update_times_hook(self):
        """R79 extension point: rental_base's "Update Times" tells the
        late-fee module that the due moment changed."""
        _order, rental = self._rental_ra()
        calls = []
        Rental = type(self.env["sale.rental"])
        with patch.object(
            Rental,
            "_rental_return_on_due_moment_change",
            lambda rentals: calls.append(rentals),
        ):
            rental.start_order_line_id.update_start_end_date("2027-03-01", "2027-03-05")
        self.assertEqual(calls, [rental])
        self.assertEqual(rental.due_at, local("2027-03-05 18:00"))
