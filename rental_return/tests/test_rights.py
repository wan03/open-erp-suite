# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import RentalReturnCommon


@tagged("post_install", "-at_install")
class TestRights(RentalReturnCommon):
    def test_r5_group(self):
        """R5: the charges and deposits manager group implies salesperson
        rights and is given to the administrator."""
        group = self.env.ref("rental_return.group_rental_charge_manager")
        self.assertIn(self.env.ref("sales_team.group_sale_salesman"), group.implied_ids)
        self.assertIn(self.env.ref("base.user_admin"), group.all_user_ids)

    def test_r5_manager_reviews_team_charges(self):
        """R5, maintainer's answer 3 on #269: a charges and deposits manager
        reviews the charges of the whole team, so the group gives the rights
        on every salesperson's orders (all leads)."""
        group = self.env.ref("rental_return.group_rental_charge_manager")
        self.assertIn(
            self.env.ref("sales_team.group_sale_salesman_all_leads"),
            group.all_implied_ids,
        )
        manager = self._create_user(
            "u_mgr_team",
            "Gestora del Equipo Ficticia",
            "rental_return.group_rental_charge_manager",
        )
        order, rental = self._rental_ra()
        self.assertEqual(order.user_id, self.user_sal)
        wizard = self._return_wizard(order, "2027-03-03 16:00", user=self.user_sal)
        wizard.line_ids.write(
            {
                "qty_good": 1,
                "qty_damaged": 1,
                "damage_amount": 1000.0,
                "damage_reason": "Carcasa abollada",
            }
        )
        self._confirm_wizard(wizard, "2027-03-03 16:00")
        charge = rental.charge_ids.with_user(manager)
        self.assertEqual(charge.order_id.with_user(manager).name, order.name)
        charge.action_confirm()
        self.assertEqual(charge.state, "confirmed")

    def test_t26_stock_user_records_returns_and_losses(self):
        """T26 (R5): a stock user records a return with damage and a loss;
        the charges are created "To review"."""
        stock_user = self._create_user(
            "u_stock", "Almacenista Ficticio", "stock.group_stock_user"
        )
        order, rental = self._rental_ra()
        wizard = self._return_wizard(order, "2027-03-03 16:00", user=stock_user)
        wizard.line_ids.write(
            {
                "qty_damaged": 1,
                "damage_amount": 1000.0,
                "damage_reason": "Carcasa abollada",
                "qty_lost": 1,
            }
        )
        self._confirm_wizard(wizard, "2027-03-03 16:00")
        self.assertEqual(rental.qty_pending, 0)
        charges = rental.charge_ids
        self.assertEqual(sorted(charges.mapped("kind")), ["damage", "loss"])
        self.assertEqual(set(charges.mapped("state")), {"draft"})
        self.assertEqual(charges.mapped("create_uid"), stock_user)
        # A stock user sees the charges but cannot confirm them.
        with self.assertRaises(AccessError):
            charges.with_user(stock_user).action_confirm()

    def test_t26_salesperson_limits(self):
        """T26 (R5): U-SAL cannot confirm, waive or invoice charges, stop
        reminders, edit reminder steps or choose legal settings."""
        _order, rental = self._rental_ra()
        charge = self.env["rental.charge"]._rental_create_charge(
            rental, "damage", 1, 500.0, "Daño de prueba"
        )
        user = self.user_sal
        for call in (
            lambda: charge.with_user(user).action_confirm(),
            lambda: charge.with_user(user).action_waive(),
            lambda: charge.with_user(user).action_invoice(),
            lambda: rental.with_user(user).action_rental_stop_reminders(),
            lambda: self.env["rental.reminder.step"]
            .with_user(user)
            .create({"days": 10, "company_id": self.company.id}),
            lambda: self.env["rental.legal.settings.wizard"]
            .with_user(user)
            .action_open(self.company),
        ):
            with self.assertRaises(AccessError):
                call()

    def test_r5_manager_edits_steps(self):
        """R5: a charges manager edits the reminder steps."""
        step = (
            self.env["rental.reminder.step"]
            .with_user(self.user_mgr)
            .create({"days": 14, "company_id": self.company.id})
        )
        step.active = False
        self.assertFalse(step.active)
