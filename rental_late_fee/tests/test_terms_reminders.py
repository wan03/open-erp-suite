# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.tests import freeze_time, tagged
from odoo.tools.misc import formatLang

from .common import RentalLateFeeCommon, local


@tagged("post_install", "-at_install")
class TestTermsAndReminders(RentalLateFeeCommon):
    def _money(self, amount, currency=None):
        return formatLang(
            self.env, amount, currency_obj=currency or self.company.currency_id
        )

    def test_r78_terms_on_documents(self):
        """R78, R34: the terms block lists the policy of each rented product
        of the order, with its grace and its cap per item."""
        order = self._rental_order(
            extra_lines=[
                Command.create(
                    {
                        "product_id": self.s_scaffold.id,
                        "rental": True,
                        "rental_type": "new_rental",
                        "rental_qty": 10,
                        "start_date": "2027-03-01",
                        "end_date": "2027-03-02",
                        "product_uom_qty": 20,
                    }
                )
            ]
        )
        late_fees = order._rental_terms_placeholders()["late_fees"]
        self.assertEqual(
            late_fees,
            f"Generador eléctrico 5 kW: {self._money(800)} per day and item from "
            f"18:00 of the end date, with 2 hour(s) of grace, up to "
            f"{self._money(2250, order.currency_id)} per item; "
            f"Andamio modular: {self._money(100)} per hour and item from 18:00 "
            f"of the end date, with 1 hour(s) of grace, up to "
            f"{self._money(1000)} per item",
        )
        self.assertIn(late_fees, order._rental_terms_text())
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html("sale.action_report_saleorder", order.ids)[0]
            .decode()
        )
        self.assertIn("Generador eléctrico 5 kW", html)
        self.assertIn("per day and item", html)

    def test_r78_no_grace_no_cap(self):
        """R78: without grace or cap, those parts are left out; without any
        policy, the placeholder stays rental_return's."""
        self.lp_day.write({"grace_hours": 0.0, "cap_type": "none"})
        order = self._rental_order()
        self.assertEqual(
            order._rental_terms_placeholders()["late_fees"],
            f"Generador eléctrico 5 kW: {self._money(800)} per day and item from "
            "18:00 of the end date",
        )
        self.categ_power.with_company(self.company).rental_late_fee_policy_id = False
        self.assertEqual(order._rental_terms_placeholders()["late_fees"], "none")

    def _cron(self, moment):
        with freeze_time(local(moment)):
            self.env["sale.rental"]._cron_send_overdue_reminders()

    def test_r76_estimate_in_reminders(self):
        """R76: with "show the estimated charge in reminders", the overdue
        email of 03-04 07:00 (13 h late, 1 period) states 1,600.00."""
        self.company.rental_reminder_show_estimate = True
        _order, rental = self._rental_ra()
        self._cron("2027-03-04 07:00")
        body = rental.reminder_log_ids.mail_message_id.body
        self.assertIn("Estimated late-return charge to date", body)
        self.assertIn("1,600.00", body)

    def test_r76_no_estimate_by_default(self):
        """R76: the setting is off by default: no estimate in the email."""
        self.assertFalse(self.company.rental_reminder_show_estimate)
        _order, rental = self._rental_ra()
        self._cron("2027-03-04 07:00")
        body = rental.reminder_log_ids.mail_message_id.body
        self.assertTrue(body)
        self.assertNotIn("Estimated late-return charge", body)

    def test_r76_no_policy_no_estimate(self):
        """R76: a rental without a policy gets no estimate line."""
        self.company.rental_reminder_show_estimate = True
        self.categ_power.with_company(self.company).rental_late_fee_policy_id = False
        _order, rental = self._rental_ra()
        self._cron("2027-03-04 07:00")
        self.assertNotIn(
            "Estimated late-return charge",
            rental.reminder_log_ids.mail_message_id.body,
        )
