# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R62 for A/B held steps: this is the first module that depends on both
automation_oca_ab_test and automation_oca_send_time."""

from datetime import timedelta

from odoo.tests import tagged

from .common import DAY, HOUR, T0, TemplateCase


@tagged("post_install", "-at_install")
class TestHeldWindow(TemplateCase):
    def _start(self, **ab_values):
        """A1's email step with an A/B test and a window from 09:00 to 17:00
        UTC, run at T0 (Monday 09:00): three participants, all held."""
        a1, s1, *_others = self._create_a1_ab()
        s1.write(
            {
                "send_time_mode": "window",
                "send_hour_from": 9.0,
                "send_hour_to": 17.0,
                "send_tz_source": "fixed",
                "send_tz": "UTC",
                **ab_values,
            }
        )
        a1.editable_domain = str([("id", "in", self.leads.ids)])
        with self.at(T0):
            a1.start_automation()
            a1.run_automation()
        self._run(T0)
        held = self.env["automation.record.step"].search(
            [("configuration_step_id", "=", s1.id)]
        )
        self.assertTrue(held)
        self.assertEqual(set(held.mapped("ab_held")), {True})
        self.assertFalse(self._mails)
        return s1, held

    def _run(self, moment):
        with self.at(moment):
            self.run_steps()
        self.env.invalidate_all()

    def _check_moved_then_sent(self, step, held):
        """Nothing was sent; the steps wait for Tuesday 09:00, then the
        winner is sent."""
        opening = T0 + DAY
        self.assertFalse(self._mails)
        self.assertEqual(set(held.mapped("state")), {"scheduled"})
        self.assertEqual(set(held.mapped("scheduled_date")), {opening})
        self.assertEqual(set(held.mapped("send_time_moved")), {True})
        cron = self.env.ref("automation_oca.cron_step_execute")
        self.assertTrue(
            self.env["ir.cron.trigger"]
            .sudo()
            .search_count([("cron_id", "=", cron.id), ("call_at", "=", opening)])
        )
        self._run(opening)
        self.assertEqual(set(held.mapped("state")), {"done"})
        self.assertEqual(held.ab_variant_id, step.ab_winner_id)
        self.assertEqual(set(held.mapped("ab_held")), {False})
        self.assertEqual(len(self._mails), len(held))

    def test_r62_held_released_by_the_decision(self):
        """R62: the automatic decision falls at 19:00, outside the window."""
        with self.mock_mail_gateway():
            step, held = self._start(ab_period=10)
            self.assertEqual(set(held.mapped("scheduled_date")), {T0 + 10 * HOUR})
            self._run(T0 + 10 * HOUR + timedelta(minutes=5))
            self.assertTrue(step.ab_winner_id)
            self._check_moved_then_sent(step, held)

    def test_r62_held_released_by_a_person(self):
        """R62: a manager picks the winner at 20:00, outside the window."""
        with self.mock_mail_gateway():
            step, held = self._start(ab_decision="manual")
            self.assertEqual(set(held.mapped("scheduled_date")), {False})
            variant_b = step.ab_variant_ids.filtered(lambda v: v.code == "B")
            with self.at(T0 + 11 * HOUR):
                step._ab_pick_winner(variant_b, "manual")
            self._run(T0 + 11 * HOUR)
            self.assertEqual(step.ab_winner_id, variant_b)
            self._check_moved_then_sent(step, held)
