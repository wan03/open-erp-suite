# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""What the engine does after an exchange finally refuses (issue #292, a
follow-up of R55, R56, R59, R60, R62 and R64 of
specs/payment_crypto_treasury.md):

1. a final ``auth`` or ``permission`` error puts the exchange account back
   in dry run and out of real sales, with an activity for the
   administrators and a log row; coming back needs a passed access check
   and a person (under the two-person rule when it is on);
2. any other final refusal (``min_size``, ``invalid``) holds the same
   queue until the queue, the rule or the market changes, or a person
   retries;
3. ``insufficient_funds`` keeps its own state.

The sending order is unchanged: save first, send once, look up when
unclear (R60)."""

import contextlib

from odoo.exceptions import UserError
from odoo.tests import tagged

from ..models.errors import CryptoConnectorError
from .common import CryptoConversionCommon


@tagged("post_install", "-at_install")
class TestRefusals(CryptoConversionCommon):
    def setUp(self):
        super().setUp()
        self.Account = type(self.account)
        self.sell_calls = []
        self.refusal = None
        original = self.Account._crypto_sell
        test = self

        def sell(account, coin, quantity, target, quote, client_ref, validate_only):
            test.sell_calls.append((client_ref, validate_only))
            if test.refusal == "not_accepted":
                return {
                    "order_ref": None,
                    "accepted": False,
                    "detail": "Orden no aceptada (ejemplo)",
                }
            if test.refusal:
                raise CryptoConnectorError(
                    test.refusal, f"Rechazo de ejemplo ({test.refusal})", False
                )
            return original(
                account, coin, quantity, target, quote, client_ref, validate_only
            )

        self.patch(self.Account, "_crypto_sell", sell)

    def later(self, minutes):
        """Move the clock forward, as the next runs of the five-minute cron."""
        self.minutes = getattr(self, "minutes", 0) + minutes
        hours, rest = divmod(60 + self.minutes, 60)
        self.tick(f"2027-01-20 {14 + hours}:{rest:02d}:00")

    def admins_alerted(self, record):
        return set(record.activity_ids.user_id.ids) >= {self.ana.id, self.beto.id}

    def refusal_rows(self, record):
        return self.Log.search(
            [
                ("kind", "=", "refusal"),
                ("res_model", "=", record._name),
                ("res_id", "=", record.id),
            ]
        )

    # ------------------------------------------------------------------
    # 1. the key or a permission refused
    def test_292_1_key_refused_on_send(self):
        """#292 point 1: after a final auth or permission error on the
        order, the account goes back to dry run and out of real sales, the
        administrators get an activity that says why, the log records it,
        and later runs make no new conversion."""
        self.go_live()
        self.receipt_sim("0.00200000")
        for code in ("auth", "permission"):
            with (
                self.subTest(code=code),
                contextlib.closing(self.env.cr.savepoint()),
            ):
                self.env.invalidate_all()
                self.sell_calls.clear()
                self.refusal = code
                self.run_engine()
                conversion = self.conversions()
                self.assertEqual(len(conversion), 1)
                self.assertEqual(conversion.state, "failed")
                self.assertIn(f"Rechazo de ejemplo ({code})", conversion.error)
                account = self.account
                self.assertTrue(account.dry_run)
                self.assertFalse(account.access_passed)
                self.assertTrue(account.key_refused_at)
                self.assertIn(
                    f"Rechazo de ejemplo ({code})", account.key_refused_reason
                )
                self.assertTrue(self.admins_alerted(account))
                notes = " ".join(account.activity_ids.mapped(lambda a: str(a.note)))
                self.assertIn(f"Rechazo de ejemplo ({code})", notes)
                self.assertIn("Verificar permisos", notes)
                row = self.refusal_rows(account)
                self.assertEqual(len(row), 1)
                self.assertIn("vuelve a la simulación", row.summary)
                self.assertIn(f"({code})", row.summary)
                self.assertIn("rechazó la clave", self.rule.status_message)
                # the five-minute cron makes no new conversion
                activities = len(account.activity_ids)
                for _run in range(3):
                    self.later(5)
                    self.run_engine()
                self.assertEqual(len(self.conversions()), 1)
                self.assertEqual(len(self.sell_calls), 1)
                self.assertEqual(len(account.activity_ids), activities, "alerted once")
                self.assertEqual(len(self.refusal_rows(account)), 1)
                self.assertFalse(self.SimOrder.search([]))

    def test_292_1_key_refused_before_the_order(self):
        """#292 point 1: a key refused on any call of a run (here the
        market, ticker and quote) stops the account the same way, once."""
        self.go_live()
        self.receipt_sim("0.00200000")
        self.account.sim_auth_error = True
        self.run_engine()
        self.assertFalse(self.conversions())
        self.assertTrue(self.account.dry_run)
        self.assertTrue(self.account.key_refused_at)
        self.assertTrue(self.admins_alerted(self.account))
        activities = len(self.account.activity_ids)
        self.later(5)
        self.run_engine()
        self.assertEqual(len(self.account.activity_ids), activities)
        self.assertEqual(len(self.refusal_rows(self.account)), 1)
        self.assertFalse(self.sell_calls)

    def test_292_1_key_refused_in_dry_run(self):
        """#292 point 1: in dry run, a validation refused for the key stops
        the simulations too, instead of a new failed one every run."""
        self.company.crypto_live_conversions = True
        self.account.enabled = True
        self.receipt_sim("0.00200000")
        self.refusal = "auth"
        self.run_engine(live=False)
        self.assertEqual(self.conversions().state, "failed")
        self.assertTrue(self.account.key_refused_at)
        self.later(5)
        self.run_engine(live=False)
        self.assertEqual(len(self.conversions()), 1)
        self.assertEqual(len(self.sell_calls), 1)

    def test_292_1_order_in_flight_still_followed(self):
        """#292 point 1 with R60: a key refused while an order is at the
        exchange stops new sales, but the order already sent is never sent
        again and is still looked up until its state is final."""
        self.account.sim_timeout_next = True
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "submitted")
        original = self.Account._crypto_status
        refused = {"on": True}

        def status(account, order_ref, client_ref):
            if refused["on"]:
                raise CryptoConnectorError("auth", "Clave rechazada (ejemplo)", False)
            return original(account, order_ref, client_ref)

        self.patch(self.Account, "_crypto_status", status)
        self.later(5)
        self.run_engine()
        self.assertTrue(self.account.dry_run)
        self.assertTrue(self.account.key_refused_at)
        self.assertEqual(conversion.state, "submitted")
        self.assertFalse(conversion.closed)
        refused["on"] = False
        self.later(5)
        self.run_engine()
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(len(self.sell_calls), 1, "never sent twice")
        self.assertEqual(len(self.conversions()), 1)
        self.assertLedgerAgrees()

    def test_292_1_coming_back(self):
        """#292 point 1: coming back needs a passed access check and a
        person: the engine never leaves dry run by itself, the account
        cannot leave dry run before a passed check, and with the two-person
        rule on, leaving dry run waits for a second administrator."""
        self.go_live()
        self.receipt_sim("0.00200000")
        self.refusal = "auth"
        self.run_engine()
        account = self.account
        self.assertTrue(account.dry_run)
        self.refusal = None
        with self.assertRaisesRegex(UserError, "rechazó esta clave"):
            account.with_user(self.ana).dry_run = False
        # a check that does not pass keeps the account stopped
        account.sim_auth_error = True
        account.with_user(self.ana).action_check_access()
        self.assertTrue(account.key_refused_at)
        with self.assertRaisesRegex(UserError, "rechazó esta clave"):
            account.with_user(self.ana).dry_run = False
        # a passed check lifts the stop, but the account stays in dry run
        account.sim_auth_error = False
        account.with_user(self.ana).action_check_access()
        self.assertFalse(account.key_refused_at)
        self.assertTrue(account.access_passed)
        self.assertTrue(account.dry_run)
        self.assertTrue(
            self.Log.search(
                [
                    ("kind", "=", "access_check"),
                    ("res_id", "=", account.id),
                    ("summary", "ilike", "sigue en simulación"),
                ]
            )
        )
        self.later(5)
        self.run_engine()
        self.assertTrue(account.dry_run, "no automatic return to real sales")
        self.assertEqual(self.conversions()[-1].state, "simulated")
        self.assertFalse(self.SimOrder.search([]))
        # a person turns dry run off, under the two-person rule
        self.company.crypto_two_person = True
        account.with_user(self.ana).dry_run = False
        self.assertTrue(account.dry_run)
        request = self.env["account.crypto.change.request"].search(
            [
                ("res_model", "=", account._name),
                ("res_id", "=", account.id),
                ("state", "=", "pending"),
            ]
        )
        self.assertEqual(len(request), 1)
        request.with_user(self.beto).action_approve()
        self.assertFalse(account.dry_run)
        self.receipt_sim("0.00100000", "2027-01-20 15:06:00")
        self.later(5)
        self.run_engine()
        self.assertEqual(self.conversions()[-1].state, "filled")

    def test_292_1_refused_again_before_approval(self):
        """#292 point 1: a request to leave dry run that is approved after a
        new refusal is not applied."""
        self.go_live()
        self.account.with_context(crypto_change_apply=True).dry_run = True
        self.company.crypto_two_person = True
        self.account.with_user(self.ana).dry_run = False
        request = self.env["account.crypto.change.request"].search(
            [("state", "=", "pending")]
        )
        self.assertEqual(len(request), 1)
        self.account._crypto_key_refused("auth", "Clave rechazada (ejemplo)")
        with self.assertRaisesRegex(UserError, "rechazó esta clave"):
            request.with_user(self.beto).action_approve()
        self.assertTrue(self.account.dry_run)

    # ------------------------------------------------------------------
    # 2. other final refusals hold the queue
    def _hold(self, code, live=True):
        if live:
            self.go_live()
        else:
            self.company.crypto_live_conversions = True
            self.account.enabled = True
        self.receipt_sim("0.00200000")
        self.refusal = code
        self.run_engine(live=live)
        conversion = self.conversions()
        self.assertEqual(conversion.state, "failed")
        self.assertEqual(self.rule.refused_conversion_id, conversion)
        self.refusal = None
        for _run in range(3):
            self.later(5)
            self.run_engine(live=live)
        self.assertEqual(len(self.conversions()), 1, "the same queue is held")
        self.assertEqual(len(self.sell_calls), 1)
        return conversion

    def test_292_2_refusal_holds_the_queue(self):
        """#292 point 2: after min_size, invalid or an order the exchange
        does not accept, the same queue is not tried again; the account
        stays as it was; the rule and the log say why."""
        for code in ("min_size", "invalid", "not_accepted"):
            with (
                self.subTest(code=code),
                contextlib.closing(self.env.cr.savepoint()),
            ):
                self.env.invalidate_all()
                self.sell_calls.clear()
                self.minutes = 0
                self.tick("2027-01-20 15:00:00")
                conversion = self._hold(code)
                self.assertFalse(self.account.dry_run)
                self.assertFalse(self.account.key_refused_at)
                self.assertIn("no se vuelve a enviar", self.rule.status_message)
                self.assertIn(conversion.name, self.rule.status_message)
                rows = self.refusal_rows(conversion)
                self.assertEqual(len(rows), 1)
                self.assertIn("no se vuelve a enviar", rows.summary)

    def test_292_2_queue_changes(self):
        """#292 point 2: a new receipt changes the queue; it is tried
        again."""
        self._hold("min_size")
        self.receipt_sim("0.00100000", "2027-01-20 15:10:00")
        self.later(5)
        self.run_engine()
        self.assertEqual(len(self.conversions()), 2)
        self.assertEqual(self.conversions()[-1].state, "filled")
        self.assertEqual(self.conversions()[-1].filled_atomic, "300000")
        self.assertFalse(self.rule.refused_conversion_id)

    def test_292_2_rule_changes(self):
        """#292 point 2: a change of the rule lets the queue go again."""
        self._hold("invalid")
        self.rule.share_pct = 90
        self.later(5)
        self.run_engine()
        self.assertEqual(len(self.conversions()), 2)
        self.assertEqual(self.conversions()[-1].state, "filled")

    def test_292_2_market_changes(self):
        """#292 point 2: a change of the market (its minimum, step, status
        or name) lets the queue go again."""
        self._hold("min_size")
        original = self.Account._crypto_markets

        def markets(account, coins):
            result = original(account, coins)
            for found in result.values():
                for market in found:
                    market["min_quantity"] = 2
            return result

        self.patch(self.Account, "_crypto_markets", markets)
        self.later(5)
        self.run_engine()
        self.assertEqual(len(self.conversions()), 2)
        self.assertEqual(self.conversions()[-1].state, "filled")

    def test_292_2_person_retries(self):
        """#292 point 2: a person retries the held queue; the log names
        them."""
        conversion = self._hold("min_size")
        self.rule.with_user(self.carla).with_context(
            crypto_simulator_live=True
        ).action_retry()
        self.env.invalidate_all()
        self.assertEqual(len(self.conversions()), 2)
        self.assertEqual(len(self.sell_calls), 2)
        self.assertEqual(self.conversions()[-1].state, "filled")
        row = self.Log.search(
            [("kind", "=", "retry"), ("res_model", "=", self.rule._name)]
        )
        self.assertEqual(len(row), 1)
        self.assertIn(self.carla.name, row.summary)
        self.assertIn(conversion.name, row.summary)
        self.assertFalse(self.rule.refused_conversion_id)

    def test_292_2_in_dry_run(self):
        """#292 point 2: in dry run, a validation refused as invalid is not
        simulated again on every run either."""
        self._hold("invalid", live=False)
        self.assertTrue(self.account.dry_run)
        self.assertFalse(self.account.key_refused_at)

    def test_292_2_other_final_errors(self):
        """#292: a final error that is not a refusal of the order (here a
        pause the connector imposes after a rate limit) neither stops the
        account nor holds the queue: the next run tries again."""
        self.go_live()
        self.receipt_sim("0.00200000")
        self.refusal = "rate_limit"
        self.run_engine()
        self.assertEqual(self.conversions().state, "failed")
        self.assertFalse(self.rule.refused_conversion_id)
        self.assertFalse(self.account.key_refused_at)
        self.refusal = None
        self.later(5)
        self.run_engine()
        self.assertEqual(self.conversions()[-1].state, "filled")

    # ------------------------------------------------------------------
    # 3. insufficient funds keep their own state
    def test_292_3_insufficient_funds(self):
        """#292 point 3: insufficient_funds waits for funds as before: no
        stop of the account and no hold of the queue."""
        self.go_live()
        self.receipt_sim("0.00200000")
        self.refusal = "insufficient_funds"
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "waiting_funds")
        self.assertFalse(conversion.closed)
        self.assertFalse(self.account.dry_run)
        self.assertFalse(self.account.key_refused_at)
        self.assertFalse(self.rule.refused_conversion_id)
