# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import RentalLateFeeCommon


@tagged("post_install", "-at_install")
class TestWaiver(RentalLateFeeCommon):
    """R24, R77: waiving late-fee charges."""

    def test_t11_waive_late_fee_charge(self):
        """T11 (R24, R5): on test 4's charge, U-SAL's "Waive" raises
        AccessError. U-MGR reduces it to 800.00 ("Gesto comercial"); a full
        waiver then makes it "Waived" at 0.00. A reason of 9 characters is
        refused."""
        order, rental = self._rental_ra()
        charge = self._return(order, "2027-03-04 10:00", user=self.user_sal)
        self.assertEqual(charge.amount, 1600.0)
        with self.assertRaises(AccessError):
            charge.with_user(self.user_sal).action_waive()
        as_mgr = charge.with_user(self.user_mgr)
        with self.assertRaises(UserError):
            as_mgr._rental_waive("reduce", "goodwill", "123456789", 800.0)
        as_mgr._rental_waive("reduce", "goodwill", "Primer retraso del cliente", 800.0)
        self.assertEqual(charge.amount, 800.0)
        self.assertEqual(charge.amount_original, 1600.0)
        self.assertEqual(charge.amount_computed, 1600.0)
        self.assertIn("Primer retraso del cliente", order.message_ids[0].body)
        as_mgr._rental_waive("full", "goodwill", "Primer retraso del cliente")
        self.assertEqual(charge.state, "waived")
        self.assertEqual(charge.amount, 0.0)

    def test_t11_do_not_charge_this_return(self):
        """T11 (R77): U-MGR ticks "Do not charge lateness on this return"
        with a reason: the charge is created "Waived", its computed amount
        1,600.00 kept, the waiver logged in the order's chatter."""
        order, rental = self._rental_ra()
        charge = self._return(
            order,
            "2027-03-04 10:00",
            user=self.user_mgr,
            late_fee_waive=True,
            late_fee_waive_reason="Retraso causado por nuestro transporte",
        )
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.state, "waived")
        self.assertEqual(charge.amount_computed, 1600.0)
        self.assertEqual(charge.amount_original, 1600.0)
        self.assertEqual(charge.amount, 0.0)
        self.assertEqual(charge.waived_by_id, self.user_mgr)
        self.assertEqual(charge.waive_reason, "Retraso causado por nuestro transporte")
        self.assertTrue(
            any(
                "Retraso causado por nuestro transporte" in message.body
                for message in order.message_ids
            )
        )
        self.assertEqual(rental.qty_pending, 0)

    def test_r77_waive_on_loss(self):
        """R77: the checkbox also covers the late fee of items declared
        lost in the same wizard."""
        # the order is U-SAL's: the manager sees it with "all documents"
        self.user_mgr.group_ids += self.env.ref(
            "sales_team.group_sale_salesman_all_leads"
        )
        order, _rental = self._rental_ra()
        charge = self._return(
            order,
            "2027-03-05 10:00",
            good=1,
            lost=1,
            user=self.user_mgr,
            late_fee_waive=True,
            late_fee_waive_reason="Acuerdo con el cliente por la pérdida",
        )
        self.assertEqual(len(charge), 2)
        self.assertEqual(set(charge.mapped("state")), {"waived"})
        self.assertEqual(sum(charge.mapped("amount_computed")), 3200.0)

    def test_r77_manager_only_and_reason(self):
        """R77, R5: a salesperson cannot tick the checkbox; a manager must
        give a reason of at least 10 characters. Nothing is recorded."""
        order, rental = self._rental_ra()
        with self.assertRaises(AccessError):
            self._return(
                order,
                "2027-03-04 10:00",
                user=self.user_sal,
                late_fee_waive=True,
                late_fee_waive_reason="Retraso causado por nuestro transporte",
            )
        with self.assertRaises(UserError):
            self._return(
                order,
                "2027-03-04 10:00",
                user=self.user_mgr,
                late_fee_waive=True,
                late_fee_waive_reason="Corto",
            )
        self.assertEqual(rental.qty_pending, 2)
        self.assertFalse(rental.charge_ids)

    def test_r77_nothing_to_waive(self):
        """R77: ticked on a return on time, nothing is created."""
        order, rental = self._rental_ra()
        charge = self._return(
            order,
            "2027-03-03 17:00",
            user=self.user_mgr,
            late_fee_waive=True,
            late_fee_waive_reason="Retraso causado por nuestro transporte",
        )
        self.assertFalse(charge)
        self.assertFalse(rental.charge_ids)
