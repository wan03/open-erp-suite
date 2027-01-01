# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError, UserError
from odoo.tests import freeze_time, tagged

from .common import RentalDepositCommon, local


@tagged("post_install", "-at_install")
class TestBlocks(RentalDepositCommon):
    def test_t19_before_pickup(self):
        """T19 (R88, R89): SO-A confirmed: deposit DEP/2027/00001
        "Requested", 10,000.00 outstanding; the delivery is refused with
        R88's message."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self.assertTrue(deposit)
        self.assertRegex(deposit.name, r"^DEP/2027/\d{5}$")
        self.assertEqual(deposit.state, "requested")
        self.assertEqual(deposit.amount_required, 10000.0)
        self.assertEqual(deposit.amount_outstanding, 10000.0)
        self.assertEqual(deposit.partner_id, self.customer)
        with self.assertRaises(UserError) as error:
            self._deliver(order, "2027-03-01 09:00")
        message = str(error.exception)
        self.assertIn(order.name, message)
        self.assertRegex(message, r"10[,.]000[.,]00")
        self.assertIn("authorise the handover without a deposit", message)

    def test_t19_override(self):
        """T19 (R88, R5): U-SAL cannot lift the block; U-MGR's "Authorise
        without deposit" with a reason lets the delivery through, once, and
        the chatter has the reason. The deposit stays requested."""
        order = self._so_a()
        with self.assertRaises(AccessError):
            order.with_user(self.user_sal).action_rental_deposit_override()
        with freeze_time(local("2027-02-28 12:00")):
            action = order.with_user(self.user_mgr).action_rental_deposit_override()
            wizard = (
                self.env[action["res_model"]]
                .with_user(self.user_mgr)
                .with_context(**action["context"])
                .create({"reason": "Cliente con contrato marco"})
            )
            wizard.action_confirm()
        self.assertEqual(order.rental_deposit_override_user_id, self.user_mgr)
        self.assertTrue(
            order.message_ids.filtered(
                lambda m: "Cliente con contrato marco" in (m.body or "")
            )
        )
        picking = self._deliver(order, "2027-03-01 09:00")
        self.assertEqual(picking.state, "done")
        self.assertEqual(order.rental_deposit_id.state, "requested")
        with self.assertRaises(UserError):
            order.with_user(self.user_mgr)._rental_deposit_override("Otra vez")

    def test_t19_received_unblocks(self):
        """R88: once received in full, the delivery goes through; a partial
        payment still blocks."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self._register(deposit, 4000.0)
        self.assertEqual(deposit.state, "partial")
        with self.assertRaises(UserError) as error:
            self._deliver(order, "2027-03-01 09:00")
        self.assertRegex(str(error.exception), r"6[,.]000[.,]00")
        self._register(deposit, 6000.0)
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(self._deliver(order, "2027-03-01 09:00").state, "done")

    def test_t19_before_confirmation(self):
        """T19 (R93, R89): under "before confirmation", confirming is refused
        until the deposit is received; sending the quotation requests it; an
        online or staff payment does not confirm the order."""
        order = self._quotation(rental_deposit_due="before_confirmation")
        with self.assertRaises(UserError) as error:
            self._confirm(order)
        self.assertIn(order.name, str(error.exception))
        with freeze_time(local("2027-02-25 10:00")):
            order.action_quotation_sent()
        deposit = order.rental_deposit_id
        self.assertEqual(deposit.state, "requested")
        self._register(deposit, at="2027-02-26 10:00")
        self.assertEqual(order.state, "sent")
        self._confirm(order, at="2027-02-26 11:00")
        self.assertEqual(order.state, "sale")
        self.assertEqual(order.rental_deposit_id, deposit)

    def test_r89_request_button(self):
        """R89: "Request deposit" on a draft quotation under "before
        confirmation"."""
        order = self._quotation(rental_deposit_due="before_confirmation")
        order.action_rental_deposit_request()
        self.assertEqual(order.rental_deposit_id.state, "requested")
        self.assertEqual(order.state, "draft")

    def test_r88_no_block(self):
        """R88: "no block" only shows a banner."""
        order = self._quotation(rental_deposit_due="no_block")
        self._confirm(order)
        self.assertRegex(
            order.rental_deposit_warning, r"Deposit not collected yet: .*10[,.]000"
        )
        self.assertEqual(self._deliver(order, "2027-03-01 09:00").state, "done")

    def test_r89_increase_blocks_next_delivery(self):
        """R89: a deposit raised after it was received is outstanding again and
        blocks the next delivery only."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self._register(deposit)
        self._deliver(order, "2027-03-01 09:00")
        order.with_user(self.user_mgr).write(
            {"rental_deposit_mode": "fixed", "rental_deposit_fixed": 12000.0}
        )
        self.assertEqual(deposit.amount_outstanding, 2000.0)
        self.assertEqual(deposit.state, "partial")
