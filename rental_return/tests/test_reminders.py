# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError
from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestReminders(RentalReturnCommon):
    def setUp(self):
        super().setUp()
        self.order, self.rental = self._rental_ra()
        self.order.user_id = self.user_sal

    def _run_cron(self, moment):
        with freeze_time(local(moment)):
            self.env["sale.rental"]._cron_send_overdue_reminders()
        self.rental.invalidate_recordset()

    def _sent_logs(self, rental=None):
        rental = rental or self.rental
        return rental.reminder_log_ids.filtered("mail_message_id")

    def test_r16_default_steps(self):
        """R16, Q6: each company gets three active steps, 1, 3 and 7 days,
        with the overdue template, and the activity on the 7-day step."""
        steps = self.env["rental.reminder.step"].search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(steps.mapped("days"), [1, 3, 7])
        self.assertEqual(steps.mapped("create_activity"), [False, False, True])
        self.assertEqual(
            steps.mail_template_id,
            self.env.ref("rental_return.mail_template_rental_overdue"),
        )
        with (
            self.assertRaises(IntegrityError),
            mute_logger("odoo.sql_db"),
            self.cr.savepoint(),
        ):
            steps[0].copy({"days": 3})

    def test_t14_steps(self):
        """T14 (R16): at 03-04 07:00 one email of the 1-day step, logged in
        the order's chatter to the customer; nothing more that day; at 03-06
        07:00 the 3-day step."""
        self._run_cron("2027-03-04 07:00")
        sent = self._sent_logs()
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent.step_id.days, 1)
        self.assertEqual(sent.due_at, self.rental.due_at)
        message = sent.mail_message_id
        self.assertEqual(message.model, "sale.order")
        self.assertEqual(message.res_id, self.order.id)
        self.assertEqual(message.partner_ids, self.customer)
        self.assertIn(self.order.name, message.subject)
        self.assertIn("Generador eléctrico 5 kW", message.body)
        self.assertEqual(self.rental.last_reminder_at, local("2027-03-04 07:00"))
        self._run_cron("2027-03-04 15:00")
        self.assertEqual(len(self._sent_logs()), 1)
        self._run_cron("2027-03-06 07:00")
        sent = self._sent_logs()
        self.assertEqual(sorted(sent.step_id.mapped("days")), [1, 3])
        self.assertFalse(self.order.activity_ids)

    def test_t14_catch_up_sends_one(self):
        """T14 (R16): when no job ran until 03-12 07:00 (9 days late), only
        the 7-day step is sent, the 1-, 3- and 7-day steps are all done, and
        the salesperson gets the activity "Overdue return"."""
        self._run_cron("2027-03-12 07:00")
        sent = self._sent_logs()
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent.step_id.days, 7)
        self.assertEqual(
            sorted(self.rental.reminder_log_ids.step_id.mapped("days")), [1, 3, 7]
        )
        activity = self.order.activity_ids
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.summary, "Overdue return")
        self.assertEqual(activity.user_id, self.user_sal)
        self.assertEqual(str(activity.date_deadline), "2027-03-12")
        self._run_cron("2027-03-13 07:00")
        self.assertEqual(len(self._sent_logs()), 1)

    def test_t14_no_reminders(self):
        """T14 (R16): with "Do not send reminders", nothing is sent; only a
        manager sets it, and the change is logged in the order's chatter."""
        with self.assertRaises(AccessError):
            self.rental.with_user(self.user_sal).action_rental_stop_reminders()
        self.rental.with_user(self.user_mgr).action_rental_stop_reminders()
        self.assertTrue(self.rental.no_reminders)
        self.assertIn("stopped", self.order.message_ids[0].body)
        self._run_cron("2027-03-04 07:00")
        self.assertFalse(self.rental.reminder_log_ids)

    def test_t14_returned(self):
        """T14 (R16): once returned, nothing is sent."""
        picking = self._open_return_pickings(self.rental)
        self._validate_in_inventory(picking, "2027-03-03 20:00")
        self._run_cron("2027-03-04 07:00")
        self.assertFalse(self.rental.reminder_log_ids)

    def test_r16_overdue_at_installation(self):
        """R16 (issue #229): a rental due the day before installation gets no
        email from the job, and one due the day after gets its first
        reminder. The first one is still in the overdue list and can be
        reminded by hand; it gets the job's reminders again once its due
        moment changes."""
        order_d = self._rental_order(start="2027-03-02", end="2027-03-05")
        self._deliver(order_d, "2027-03-02 09:00")
        rental_d = self._rental(order_d)
        # Installed on 03-04 12:00: RA (due 03-03) is already overdue.
        with freeze_time(local("2027-03-04 12:00")):
            held = self.env["sale.rental"]._rental_return_mark_installation()
        self.assertIn(self.rental, held)
        self.assertNotIn(rental_d, held)
        self._run_cron("2027-03-06 07:00")
        self.assertFalse(self.rental.reminder_log_ids)
        self.assertEqual(self._sent_logs(rental_d).step_id.days, 1)
        with freeze_time(local("2027-03-06 07:00")):
            self.assertIn(
                self.rental,
                self.env["sale.rental"].search([("is_overdue", "=", True)]),
            )
            # A change of the cut-off time alone keeps the hold.
            self.company.rental_return_cutoff = 17.0
            self.env["sale.rental"]._cron_send_overdue_reminders()
            self.assertFalse(self.rental.reminder_log_ids)
            self.rental.with_user(self.user_sal).action_rental_send_reminder()
        self.assertEqual(len(self.rental.reminder_log_ids), 1)
        self.assertTrue(self.rental.reminder_log_ids.manual)
        # The due moment changes: the hold ends.
        self.rental.start_order_line_id.update_start_end_date(
            "2027-03-01", "2027-03-04"
        )
        self._run_cron("2027-03-06 08:00")
        self.assertTrue(self.rental.reminder_log_ids.filtered("step_id"))

    def test_r16_manual_reminder_needs_overdue(self):
        """R16: a reminder by hand is for overdue rentals."""
        with freeze_time(local("2027-03-02 10:00")), self.assertRaises(UserError):
            self.rental.action_rental_send_reminder()

    def test_r16_new_due_moment_restarts_steps(self):
        """R16, R18: steps sent for a due moment do not count for a new one."""
        self._run_cron("2027-03-04 07:00")
        self.assertEqual(len(self._sent_logs()), 1)
        self.rental.start_order_line_id.update_start_end_date(
            "2027-03-01", "2027-03-04"
        )
        self.rental.invalidate_recordset()
        self.assertEqual(self.rental.due_at, local("2027-03-04 18:00"))
        self._run_cron("2027-03-05 07:00")
        sent = self._sent_logs()
        self.assertEqual(len(sent), 2)
        self.assertEqual(sent.mapped("due_at")[0], self.rental.due_at)
