# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Safety: acceptance tests 33 to 36 of specs/payment_crypto_treasury.md,
each switch of R56 alone, the cases of R60 (never sell twice) and the
limits of R57 with several conversions on one day."""

import json
from decimal import Decimal
from unittest.mock import patch

import psycopg2

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models.errors import CryptoConnectorError
from .common import CryptoConversionCommon

KEY = "KEY-EJEMPLO"
SECRET = "U0VDUkVULUVKRU1QTE8="


@tagged("post_install", "-at_install")
class TestSafety(CryptoConversionCommon):
    # ------------------------------------------------------------------
    # R56: nothing is sent unless every switch is on, each one alone
    def _sent(self):
        return self.SimOrder.search_count([])

    def _assert_switch(self, turn_off, live=True):
        self.go_live()
        turn_off()
        self.receipt_sim("0.00200000")
        self.run_engine(live=live)
        self.assertEqual(self._sent(), 0)
        self.assertFalse(self.Movement.search([("kind", "=", "conversion_out")]))

    def test_r56_all_switches_on_sends(self):
        """R56: the reference case: with every switch on, one order is
        sent."""
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        self.assertEqual(self._sent(), 1)

    def test_r56_company_switch(self):
        """R56: "Permitir conversiones reales" off sends nothing."""
        self._assert_switch(
            lambda: setattr(self.company, "crypto_live_conversions", False)
        )
        self.assertFalse(self.conversions())

    def test_r56_coin_hold(self):
        """R56, R45: a coin set to hold is never sold, even with a queue."""
        self.go_live()
        self.receipt_sim("0.00200000")
        self.setting.on_receipt = "hold"
        self.run_engine()
        self.assertEqual(self._sent(), 0)
        self.assertFalse(self.conversions())

    def test_r56_rule_inactive(self):
        """R56: an inactive rule sends nothing."""
        self._assert_switch(lambda: setattr(self.rule, "active", False))
        self.assertFalse(self.conversions())

    def test_r56_account_inactive(self):
        """R56: an exchange account that is not active sends nothing."""
        self._assert_switch(lambda: setattr(self.account, "enabled", False))

    def test_r56_dry_run(self):
        """R56: an account in dry run only simulates."""
        self._assert_switch(lambda: setattr(self.account, "dry_run", True))
        self.assertEqual(self.conversions().state, "simulated")

    def test_r56_simulator_without_test_context(self):
        """R56, R90: outside tests the simulator always counts as dry run."""
        self._assert_switch(lambda: None, live=False)
        self.assertEqual(self.conversions().state, "simulated")

    def test_r56_access_check_failed(self):
        """R56, R64: an access check older than 24 hours is repeated before
        the first live order; when it fails (the key can now withdraw), the
        account goes back to dry run, the admins are alerted and nothing is
        sent."""
        self.go_live()
        self.account.sim_withdraw = "yes"
        self.tick("2027-01-21 15:00:00")
        self.receipt_sim("0.00200000", "2027-01-21 14:00:00")
        self.run_engine()
        self.assertEqual(self._sent(), 0)
        self.assertTrue(self.account.dry_run)
        self.assertEqual(self.account.access_can_withdraw, "yes")
        self.assertTrue(
            set(self.account.activity_ids.user_id.ids) >= {self.ana.id, self.beto.id}
        )
        self.assertEqual(self.conversions().state, "simulated")

    def test_r56_access_check_repeated_daily(self):
        """R64: the check is repeated once a day; when it passes, orders
        go on."""
        self.go_live()
        checked = self.account.access_checked_at
        self.tick("2027-01-21 15:00:00")
        self.receipt_sim("0.00200000", "2027-01-21 14:00:00")
        self.run_engine()
        self.assertGreater(self.account.access_checked_at, checked)
        self.assertEqual(self._sent(), 1)

    def test_r56_limits_required(self):
        """R57: every limit is required before leaving dry run, and the
        account starts in dry run."""
        self.account.dry_run = True
        self.account.limit_max_day = 0
        self.account.action_check_access()
        with self.assertRaisesRegex(UserError, "configure todos los límites"):
            self.account.dry_run = False
        with self.assertRaises(UserError):
            self.env["account.crypto.exchange.account"].create(
                {"name": "Otra", "connector": "simulator", "dry_run": False}
            )
        self.assertTrue(
            self.env["account.crypto.exchange.account"].create({"name": "Otra"}).dry_run
        )

    def test_r56_limit_exceeded_sends_nothing(self):
        """R57: a conversion that cannot fit the day's room is not sent."""
        self.account.limit_max_day = 50.00  # below the minimum of 100.00
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        self.assertEqual(self._sent(), 0)
        self.assertEqual(self.conversions().state, "limit_reached")

    # ------------------------------------------------------------------
    # R60: never sell twice
    def test_r60_crash_between_send_and_save(self):
        """R60: the exchange takes the order, then the worker dies before
        saving the answer. The client reference was saved (and the state
        submitted) before the call; the next run asks by client reference
        and posts once; nothing is sent again."""
        self.go_live()
        self.receipt_sim("0.00200000")
        Account = type(self.account)
        original = Account._crypto_sell
        seen = []

        def crash(account, coin, quantity, target, quote, client_ref, validate_only):
            conversion = self.Conversion.search([("client_ref", "=", client_ref)])
            self.env.cr.execute(
                "SELECT state, client_ref FROM account_crypto_conversion WHERE id = %s",
                [conversion.id],
            )
            seen.append(self.env.cr.fetchone())
            original(account, coin, quantity, target, quote, client_ref, validate_only)
            raise RuntimeError("worker killed")

        with patch.object(Account, "_crypto_sell", crash):
            self.run_engine()
        conversion = self.conversions()
        self.assertEqual(seen, [("submitted", conversion.client_ref)])
        self.assertEqual(conversion.state, "submitted")
        self.assertFalse(conversion.order_ref)
        with patch.object(Account, "_crypto_sell") as resend:
            self.run_engine()
            self.run_engine()
        resend.assert_not_called()
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(self._sent(), 1)
        self.assertEqual(
            self.Movement.search_count([("kind", "=", "conversion_out")]), 1
        )
        self.assertLedgerAgrees()

    def test_r60_restart_before_send(self):
        """R60: a worker dies after marking the conversion submitted but
        before reaching the exchange: the exchange knows no such order, so
        the conversion fails without a sale and the queue goes back; a new
        conversion with a new client reference sells it once."""
        self.go_live()
        self.receipt_sim("0.00200000")
        Account = type(self.account)
        with patch.object(Account, "_crypto_sell", side_effect=RuntimeError("killed")):
            self.run_engine()
        first = self.conversions()
        self.assertEqual(first.state, "submitted")
        self.run_engine()
        self.assertEqual(first.state, "failed")
        self.assertEqual(first.filled_atomic, "0")
        second = self.conversions()[1]
        self.assertEqual(second.state, "filled")
        self.assertNotEqual(first.client_ref, second.client_ref)
        self.assertEqual(self._sent(), 1)

    def test_r60_two_workers(self):
        """R60: two workers holding the same conversion: only one wins the
        switch to submitted, so only one order is sent; and a rule never has
        two conversions in progress (database constraint)."""
        self.go_live()
        self.receipt_sim("0.00200000")
        Rule = self.rule.with_context(crypto_simulator_live=True)
        Account = type(self.account)
        calls = []
        original = Account._crypto_sell

        def counting(account, *args):
            calls.append(args)
            return original(account, *args)

        self.patch(Account, "_crypto_sell", counting)
        conversion = Rule._crypto_prepare()
        self.assertEqual(conversion.state, "submitted")
        # a second worker that read the same conversion before it was sent
        self.assertFalse(conversion._crypto_reserve(Decimal(3050000), 1, 1))
        conversion._crypto_send()
        conversion._crypto_send()  # a retry of the same worker
        self.assertEqual(len(calls), 1)
        self.assertEqual(self._sent(), 1)
        # the second worker's own preparation finds the conversion in flight
        self.assertIsNone(Rule._crypto_prepare())
        with (
            self.assertRaises(psycopg2.IntegrityError),
            mute_logger("odoo.sql_db"),
            self.env.cr.savepoint(),
        ):
            self.Conversion.sudo().create(
                {
                    "rule_id": self.rule.id,
                    "exchange_account_id": self.account.id,
                    "coin_id": self.btc.id,
                    "quantity_atomic": "1",
                }
            )
            self.env.flush_all()

    def test_r60_rule_locked_by_another_worker(self):
        """R60: a rule that another worker is preparing is skipped."""
        self.go_live()
        self.receipt_sim("0.00200000")
        Rule = type(self.rule)
        with patch.object(Rule, "_crypto_lock", return_value=False):
            self.run_engine()
        self.assertFalse(self.conversions())
        self.assertEqual(self._sent(), 0)

    def test_r60_posting_failure_is_retried_without_resending(self):
        """R60, R61: when posting the movement fails after the fill (a lock
        date, for example), the conversion keeps its fill and the next run
        only posts; nothing is sent again."""
        self.go_live()
        self.receipt_sim("0.00200000")
        Movement = type(self.Movement)
        original = Movement._crypto_post
        failures = []

        def post_once(movements, *args, **kwargs):
            if not failures:
                failures.append(1)
                raise UserError(movements.env._("Fecha bloqueada"))
            return original(movements, *args, **kwargs)

        self.patch(Movement, "_crypto_post", post_once)
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "filled")
        self.assertTrue(conversion.needs_posting)
        self.assertFalse(conversion.movement_id)
        self.assertTrue(conversion.error)
        self.run_engine()
        self.assertTrue(conversion.movement_id)
        self.assertEqual(self._sent(), 1)
        self.assertEqual(self.queue(), 0)

    def test_r60_unknown_order(self):
        """R60: an order on the exchange that no conversion knows is logged
        and shown on the account as "Orden desconocida en el exchange"."""
        self.go_live()
        self.SimOrder.sudo().create(
            {
                "exchange_account_id": self.account.id,
                "client_ref": "manual-1",
                "order_ref": "SIM-X",
                "coin": "BTC",
                "target": "USD",
                "quantity_atomic": "1000",
                "filled_atomic": "1000",
                "price": "50000",
                "gross": "0.5",
                "fee": "0",
                "state": "filled",
                "closed_time": fields.Datetime.now(),
            }
        )
        self.tick("2027-01-20 15:05:00")
        self.run_engine()
        self.assertIn("SIMT-", self.account.unknown_orders_text)
        log = self.Log.search([("kind", "=", "unknown_order")])
        self.assertEqual(len(log), 1)
        self.assertIn("Orden desconocida en el exchange", log.summary)
        self.account.with_user(self.ana).action_unknown_orders_reviewed()
        self.assertFalse(self.account.unknown_orders_text)

    # ------------------------------------------------------------------
    # R57: limits with several conversions on the same day and at once
    def test_r57_daily_limit_across_rules_and_in_flight(self):
        """R57: the daily maximum counts every conversion of the account
        that reached submitted, of any coin, including one still at the
        exchange."""
        p_xmr = self.env["account.crypto.place"].create(
            {
                "name": "Simulador – XMR",
                "coin_id": self.xmr.id,
                "kind": "exchange",
                "network": "internal",
                "account_id": self.acc_xmr.id,
            }
        )
        self.account.write({"place_ids": [(4, p_xmr.id)], "limit_max_day": 8000.00})
        rule_xmr = self.env["account.crypto.conversion.rule"].create(
            {
                "coin_id": self.xmr.id,
                "exchange_account_id": self.account.id,
                "target_kind": "money",
                "target_currency_id": self.usd.id,
            }
        )
        self.env["account.crypto.coin.setting"].create(
            {"coin_id": self.xmr.id, "on_receipt": "convert"}
        )
        self.go_live()
        # a BTC order is at the exchange, not yet filled
        self.receipt_sim("0.00200000")
        Account = type(self.account)
        original = Account._crypto_status

        def btc_open(account, order_ref, client_ref):
            status = original(account, order_ref, client_ref)
            if self.conversions().client_ref == client_ref:
                return {"state": "open", "filled": 0, "fees": [], "fills": []}
            return status

        with patch.object(Account, "_crypto_status", btc_open):
            self.run_engine()
            btc = self.conversions()
            self.assertEqual(btc.state, "submitted")
            self.assertEqual(btc.limit_value, 6100.00)
            # an XMR receipt worth 6,100.00 the same day: only 1,900.00 fits
            self.price(self.xmr, "200.00", "2027-01-20 14:10:00")
            self.receipt(p_xmr, "0.500000000000", 6100.00, "2027-01-20 14:10:00")
            self.run_engine()
        xmr = self.conversions(rule_xmr)
        self.assertEqual(xmr.state, "filled")
        self.assertEqual(xmr.limit_value, 1900.00)
        self.assertEqual(
            self.account._crypto_used_on(fields.Date.to_date("2027-01-20")),
            8000.00,
        )

    # ------------------------------------------------------------------
    # test 33: two-person rule
    def test_33_two_person(self):
        """R62 (test 33): with the two-person rule on, Ana's change waits;
        Ana cannot approve it; Beto does; the log has both names; turning the
        rule off waits too, turning it on is immediate; a request older than
        seven days expires."""
        Request = self.env["account.crypto.change.request"]
        self.company.with_user(self.ana).sudo().write({"crypto_two_person": True})
        self.assertTrue(self.company.crypto_two_person, "turning on is immediate")
        settings = (
            self.env["account.crypto.conversion.settings"]
            .with_user(self.ana)
            .create({"crypto_live_conversions": True, "crypto_two_person": True})
        )
        settings.action_save()
        self.assertFalse(self.company.crypto_live_conversions)
        request = Request.search([("res_model", "=", "res.company")])
        self.assertEqual(len(request), 1)
        self.assertEqual(request.requester_id, self.ana)
        self.assertIn("Permitir conversiones reales", request.changes_display)
        with self.assertRaisesRegex(UserError, "No puede aprobar su propia solicitud."):
            request.with_user(self.ana).action_approve()
        with self.assertRaises(AccessError):
            request.with_user(self.carla).action_approve()
        request.with_user(self.beto).action_approve()
        self.assertTrue(self.company.crypto_live_conversions)
        self.assertEqual(request.state, "approved")
        self.assertEqual(request.approver_id, self.beto)
        log = self.Log.search(
            [("kind", "=", "setting_change"), ("res_model", "=", "res.company")],
            limit=1,
        )
        self.assertIn("Ana Admin", log.summary)
        self.assertIn("Beto Admin", log.summary)
        # turning the two-person rule off waits for approval
        settings = (
            self.env["account.crypto.conversion.settings"]
            .with_user(self.ana)
            .create({"crypto_live_conversions": True, "crypto_two_person": False})
        )
        settings.action_save()
        self.assertTrue(self.company.crypto_two_person)
        off = Request.search([("state", "=", "pending")])
        self.assertEqual(len(off), 1)
        # seven days later the request has expired
        self.tick("2027-01-27 15:00:01")
        with self.assertRaises(UserError):
            off.with_user(self.beto).action_approve()
        Request._cron_expire()
        self.assertEqual(off.state, "expired")
        with self.assertRaises(UserError):
            off.with_user(self.beto).action_approve()
        self.assertTrue(self.company.crypto_two_person)

    def test_r62_protected_settings(self):
        """R62: under the two-person rule, every protected setting waits: a
        coin's "Al recibir", a rule's fields and its activation, an exchange
        account's dry run and limits, and confirming a policy version (R13).
        A treasury manager's change of a rule always waits."""
        Request = self.env["account.crypto.change.request"]
        self.company.crypto_two_person = True
        self.setting.with_user(self.ana).on_receipt = "hold"
        self.assertEqual(self.setting.on_receipt, "convert")
        self.rule.with_user(self.ana).share_pct = 50
        self.assertEqual(self.rule.share_pct, 100)
        self.account.with_user(self.ana).limit_max_day = 1.0
        self.assertEqual(self.account.limit_max_day, 80000.00)
        self.account.action_check_access()
        self.account.with_user(self.ana).dry_run = False
        self.assertTrue(self.account.dry_run)
        self.account.with_user(self.ana).place_ids = [(5, 0, 0)]
        self.assertEqual(self.account.place_ids, self.p_sim)
        self.account.with_user(self.ana).name = "Simulador 2"  # not protected
        self.assertEqual(self.account.name, "Simulador 2")
        new_rule = (
            self.env["account.crypto.conversion.rule"]
            .with_user(self.ana)
            .create(
                {
                    "coin_id": self.xmr.id,
                    "exchange_account_id": self.account.id,
                    "target_currency_id": self.usd.id,
                }
            )
        )
        self.assertFalse(new_rule.active)
        policy = self.make_policy(effective="2027-02-01", confirm=False)
        action = policy.with_user(self.dario).action_confirm()
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(policy.state, "draft")
        requests = Request.search([("state", "=", "pending")])
        self.assertEqual(len(requests), 7)
        for request in requests:
            request.with_user(self.beto).action_approve()
        self.assertEqual(self.setting.on_receipt, "hold")
        self.assertEqual(self.rule.share_pct, 50)
        self.assertEqual(self.account.limit_max_day, 1.0)
        self.assertFalse(self.account.dry_run)
        self.assertFalse(self.account.place_ids)
        self.assertTrue(new_rule.active)
        self.assertEqual(policy.state, "confirmed")
        # a treasury manager's change of a rule waits even without the rule
        self.company.with_context(crypto_change_apply=True).crypto_two_person = False
        self.rule.with_user(self.carla).share_pct = 30
        self.assertEqual(self.rule.share_pct, 50)
        self.rule.with_user(self.ana).share_pct = 30  # an admin: at once
        self.assertEqual(self.rule.share_pct, 30)

    # ------------------------------------------------------------------
    # test 34: keys
    def test_34_keys_never_shown(self):
        """R63, R66 (test 34): the key and secret never appear in the log,
        the chatter, a gestor's read, a change request, an export or a
        connector error; log rows cannot be changed or deleted."""
        account = self.account.with_user(self.ana)
        account.write({"api_key_input": KEY, "api_secret_input": SECRET})
        self.assertEqual(self.account.sudo().api_key, KEY)
        account.invalidate_recordset()  # what the form reads after saving
        self.assertFalse(account.api_key_input)
        self.assertFalse(account.api_secret_input)
        self.assertIn("Clave guardada el", account.key_status)
        self.assertIn("Ana Admin", account.key_status)
        # with the two-person rule, a new key waits in a change request
        self.company.crypto_two_person = True
        account.write({"api_key_input": KEY + "-2", "api_secret_input": SECRET + "x"})
        self.assertEqual(self.account.sudo().api_key, KEY)
        request = self.env["account.crypto.change.request"].search(
            [("state", "=", "pending")]
        )
        self.assertEqual(len(request), 1, "one request for the key and the secret")
        self.assertIn("••••", request.changes_display)
        texts = [
            request.changes_display,
            json.dumps(request.changes),
            json.dumps(request.old_values),
        ]
        self.assertTrue(request.sudo().secret_payload)
        request.with_user(self.beto).action_approve()
        self.assertEqual(self.account.sudo().api_key, KEY + "-2")
        self.assertFalse(request.sudo().secret_payload, "erased once applied")
        # a forced connector error echoing the key is scrubbed
        self.account.sim_auth_error = True
        with self.assertRaises(CryptoConnectorError) as caught:
            self.account._crypto_ticker("BTC", "USD")
        texts.append(str(caught.exception))
        self.account.action_check_access()
        texts.append(self.account.access_detail)
        self.assertIn("••••", self.account.access_detail)
        # the gestor cannot read the key
        with self.assertRaises(AccessError):
            self.account.with_user(self.carla).read(["api_key"])
        with self.assertRaises(AccessError):
            self.account.with_user(self.ana).export_data(["api_key"])
        texts += self.Log.search([]).mapped(
            lambda row: f"{row.summary} {json.dumps(row.details)} "
            f"{json.dumps(row.request_params)}"
        )
        texts += self.account.message_ids.mapped(lambda msg: str(msg.body))
        texts += self.account.message_ids.tracking_value_ids.mapped(
            lambda value: f"{value.old_value_char} {value.new_value_char}"
        )
        for text in texts:
            for secret in (KEY, SECRET, KEY + "-2", SECRET + "x"):
                self.assertNotIn(secret, text or "", text)
        row = self.Log.search([], limit=1)
        for env in (self.env, self.env(su=True)):
            with self.assertRaises(UserError):
                row.with_env(env).write({"summary": "x"})
            with self.assertRaises(UserError):
                row.with_env(env).unlink()

    # ------------------------------------------------------------------
    # test 35: withdrawal permission
    def test_35_withdraw(self):
        """R64 (test 35): a key that can withdraw cannot leave dry run; when
        the exchange cannot tell, leaving dry run needs the attestation,
        stored with name and time; a key that cannot trade stays in dry run."""
        self.account.sim_withdraw = "yes"
        self.account.with_user(self.ana).action_check_access()
        self.assertEqual(
            self.account.access_warning,
            "Esta clave puede retirar fondos. Cree una clave sin permiso de retiro.",
        )
        with self.assertRaisesRegex(
            UserError,
            "Esta clave puede retirar fondos. Cree una clave sin permiso de retiro.",
        ):
            self.account.with_user(self.ana).dry_run = False
        self.account.sim_withdraw = "unknown"
        self.account.with_user(self.ana).action_check_access()
        with self.assertRaisesRegex(UserError, "Confirmo que esta clave"):
            self.account.with_user(self.ana).dry_run = False
        self.account.with_user(self.ana).withdraw_attested = True
        self.assertEqual(self.account.withdraw_attested_by_id, self.ana)
        self.assertEqual(self.account.withdraw_attested_at, fields.Datetime.now())
        self.account.with_user(self.ana).dry_run = False
        self.assertFalse(self.account.dry_run)
        self.account.dry_run = True
        self.account.write({"sim_withdraw": "no", "sim_can_trade": False})
        self.account.action_check_access()
        with self.assertRaises(UserError):
            self.account.dry_run = False

    # ------------------------------------------------------------------
    # test 36: no path out
    def test_36_path_not_allowed(self):
        """R65, R89 (test 36): a path that is not allowed is refused before
        the fake server is called; an allowed path reaches the transport,
        which refuses the network while tests run."""
        Account = type(self.account)
        requests_seen = []

        def fake(account, method, url, **kwargs):
            requests_seen.append((method, url))
            raise AssertionError("must not be reached")

        with patch.object(Account, "_crypto_http_send", fake):
            with self.assertRaisesRegex(
                CryptoConnectorError,
                "Ruta no permitida por diseño: /0/private/Withdraw",
            ) as caught:
                self.account._crypto_http_request("POST", "/0/private/Withdraw")
        self.assertEqual(caught.exception.code, "permission")
        self.assertFalse(caught.exception.retryable)
        self.assertFalse(requests_seen)
        # the network is blocked while tests run (R89)
        with (
            patch.object(Account, "_crypto_allowed_paths", return_value={"/ping"}),
            self.assertRaisesRegex(
                CryptoConnectorError, "Llamada de red bloqueada durante las pruebas"
            ),
        ):
            self.account._crypto_http_request(
                "GET", "/ping", params={"nonce": 1, "a": 2}
            )
        row = self.Log.search([("request_path", "=", "/ping")])
        self.assertEqual(row.request_params, {"a": "2"}, "no nonce in the log")
        # the interface has no method that moves funds out
        self.assertFalse(
            [
                name
                for name in dir(Account)
                if name.startswith("_crypto")
                and any(word in name for word in ("withdraw", "transfer", "payout"))
                and name != "_crypto_withdraw_message"
            ]
        )
        self.assertEqual(self.account._crypto_allowed_paths(), set())

    def test_r55_error_codes(self):
        """R55: retryable is true for nonce, rate_limit, unavailable and
        unknown; an unknown code becomes unknown."""
        retryable = {
            code: CryptoConnectorError(code, "x").retryable
            for code in (
                "auth",
                "permission",
                "nonce",
                "insufficient_funds",
                "min_size",
                "rate_limit",
                "invalid",
                "unavailable",
                "unknown",
            )
        }
        self.assertEqual(
            {code for code, value in retryable.items() if value},
            {"nonce", "rate_limit", "unavailable", "unknown"},
        )
        self.assertEqual(CryptoConnectorError("other", "x").code, "unknown")

    def test_r29_remeasure_ticker(self):
        """R29: with P11 connector_ticker, the closing price of today comes
        from the ticker of an exchange account listing the coin."""
        self.account.enabled = True
        self.price(self.btc, "48000.00", "2027-01-20 14:00:00")
        wizard = self.env["account.crypto.remeasure.wizard"].create(
            {"date": "2027-01-20"}
        )
        price = wizard._crypto_connector_price(self.btc, fields.Datetime.now())
        self.assertEqual(price.source, "exchange_ticker")
        self.assertEqual(price.price_text, "48000")
        self.assertEqual(price.reference, "Simulador")
        self.assertEqual(price.quote_currency_id, self.usd)
