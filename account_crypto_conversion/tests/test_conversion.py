# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 23 to 32 of specs/payment_crypto_treasury.md (M3, with
the simulator)."""

from odoo.tests import tagged

from .common import CryptoConversionCommon


@tagged("post_install", "-at_install")
class TestConversion(CryptoConversionCommon):
    def test_23_hold_and_switch_off(self):
        """R45, R56 (test 23): a coin set to hold queues nothing and is never
        sold; set to convert with the company switch off, the queue grows but
        no conversion is created and the rule says why."""
        self.setting.on_receipt = "hold"
        receipt = self.opening(self.p_sim, "0.00200000", 6100.00, "2027-01-20 14:00:00")
        self.assertFalse(receipt.crypto_queue_atomic)
        self.receipt_sim("0.00200000")
        self.assertEqual(self.queue(), 0)
        self.run_engine()
        self.assertFalse(self.conversions())
        self.setting.on_receipt = "convert"
        self.receipt_sim("0.00200000")
        self.assertEqual(self.queue(), self.btc_atomic("0.00200000"))
        self.run_engine()
        self.assertFalse(self.conversions())
        self.assertFalse(self.SimOrder.search([]))
        self.assertEqual(self.rule.status_message, "Conversiones reales desactivadas")
        self.assertLedgerAgrees()

    def test_24_dry_run(self):
        """R56, R90 (test 24): switch on, account in dry run: a simulated
        conversion with the quote, no movement, no entry, a log row "Orden
        simulada"."""
        self.company.crypto_live_conversions = True
        self.account.enabled = True
        self.receipt_sim("0.00200000")
        self.run_engine(live=False)
        conversion = self.conversions()
        self.assertEqual(len(conversion), 1)
        self.assertEqual(conversion.state, "simulated")
        self.assertEqual(conversion.quote_price, "50000")
        self.assertEqual(conversion.quote_gross, "100")
        self.assertEqual(conversion.quote_fee, "0.4")
        self.assertFalse(conversion.movement_id)
        self.assertFalse(
            self.Movement.search([("kind", "=", "conversion_out")]),
        )
        self.assertFalse(self.SimOrder.search([]))
        log = self.Log.search(
            [("res_model", "=", conversion._name), ("res_id", "=", conversion.id)]
        )
        self.assertIn(
            "Orden simulada",
            log.filtered(lambda row: row.kind == "simulated_order").summary,
        )
        # the same queue is not simulated again on every run
        self.run_engine(live=False)
        self.assertEqual(len(self.conversions()), 1)
        # even "live" on paper, the simulator is dry run outside tests
        self.account.action_check_access()
        self.account.dry_run = False
        self.receipt_sim("0.00100000")
        self.run_engine(live=False)
        self.assertEqual(self.conversions()[-1].state, "simulated")
        self.assertFalse(self.SimOrder.search([]))

    def test_25_live_on_receipt(self):
        """R54, R59, R61 (test 25): live, a receipt triggers the engine's
        cron; the run fills the conversion and posts W4-like entry."""
        self.go_live()
        self.env["ir.cron.trigger"].search([("cron_id", "=", self.cron.id)]).unlink()
        self.receipt_sim("0.00200000")
        self.assertTrue(
            self.env["ir.cron.trigger"].search([("cron_id", "=", self.cron.id)]),
            "the receipt wakes the engine",
        )
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "filled")
        self.assertTrue(conversion.client_ref.startswith(f"oes{self.company.id}-"))
        movement = conversion.movement_id
        self.assertEqual(movement.kind, "conversion_out")
        self.assertEqual(movement.quantity_atomic, "-200000")
        self.assertEqual(movement.document_ref, conversion)
        self.assertEntry(
            movement.move_id,
            [
                ("1106.01", 6075.60, 0.0, 99.60),
                ("1105.02", 0.0, 6100.00, None),
                ("6201.01", 24.40, 0.0, None),
            ],
        )
        self.assertEqual(movement.price_id.source, "exchange_fill")
        self.assertEqual(self.queue(), 0)
        self.assertEqual(len(conversion.fill_ids), 1)
        self.run_engine()
        self.assertEqual(len(self.SimOrder.search([])), 1)
        self.assertLedgerAgrees()

    def test_26_share(self):
        """R54 share (test 26): 40 % of a receipt is queued and sold; the
        rest stays held."""
        self.rule.share_pct = 40
        self.go_live()
        receipt = self.receipt_sim("0.00200000")
        self.assertEqual(receipt.crypto_queue_atomic, "80000")
        self.assertTrue(receipt.conversion_pending)
        self.assertEqual(self.queue(), self.btc_atomic("0.00080000"))
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(conversion.filled_atomic, "80000")
        self.assertFalse(receipt.conversion_pending)
        self.assertEqual(self.p_sim.quantity_atomic, "120000")
        self.assertEqual(self.queue(), 0)
        self.assertLedgerAgrees()

    def test_27a_threshold(self):
        """R54 threshold (test 27): DOP 10,000.00; a first receipt worth
        6,100.00 waits, a second one makes 12,200.00 and 0.004 BTC is sold."""
        self.rule.write({"trigger": "threshold", "threshold_amount": 10000.00})
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        self.assertFalse(self.conversions())
        self.receipt_sim("0.00200000", "2027-01-20 14:30:00")
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(conversion.filled_atomic, "400000")
        self.assertLedgerAgrees()

    def test_27b_schedule(self):
        """R54 schedule (test 27): every day at 18:00 in Santo Domingo; a
        receipt at 10:00 is converted by the run at 18:00 (22:00 UTC), not
        before."""
        self.tick("2027-01-20 13:00:00")
        self.rule.write(
            {
                "trigger": "schedule",
                "interval_number": 1,
                "interval_unit": "days",
                "time_of_day": 18.0,
            }
        )
        self.assertEqual(str(self.rule.next_run), "2027-01-20 22:00:00")
        self.go_live()
        self.receipt_sim("0.00200000", "2027-01-20 14:00:00")  # 10:00 local
        self.tick("2027-01-20 21:55:00")
        self.run_engine()
        self.assertFalse(self.conversions())
        self.tick("2027-01-20 22:00:00")
        self.run_engine()
        self.assertEqual(self.conversions().state, "filled")
        self.assertEqual(str(self.rule.next_run), "2027-01-21 22:00:00")

    def test_28a_max_per_conversion(self):
        """R57 (test 28): with a maximum of DOP 5,000.00 per conversion, a
        queue of 0.002 BTC sells 0.00163934 BTC and the rest stays queued."""
        self.account.limit_max_conversion = 5000.00
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.filled_atomic, "163934")
        self.assertEqual(self.queue(), self.btc_atomic("0.00036066"))
        self.assertLedgerAgrees()

    def test_28b_daily_maximum(self):
        """R57 (test 28): daily maximum DOP 8,000.00; after 6,100.00 the next
        conversion fits 1,900.00; then limit_reached until the next day."""
        self.account.limit_max_day = 8000.00
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        first = self.conversions()
        self.assertEqual(first.state, "filled")
        self.assertEqual(first.limit_value, 6100.00)
        self.receipt_sim("0.00400000", "2027-01-20 14:30:00")
        self.run_engine()
        second = self.conversions()[1]
        self.assertEqual(second.state, "filled")
        self.assertEqual(second.filled_atomic, "62295")  # worth 1,900.00
        self.run_engine()
        third = self.conversions()[2]
        self.assertEqual(third.state, "limit_reached")
        self.assertFalse(third.closed)
        self.assertEqual(len(self.SimOrder.search([])), 2)
        self.tick("2027-01-21 15:00:00")
        self.run_engine()
        self.assertEqual(third.state, "filled")
        # the new day's room is 8,000.00 again: 0.00262295 BTC
        self.assertEqual(third.filled_atomic, "262295")
        self.assertEqual(self.queue(), 400000 - 62295 - 262295)
        self.assertLedgerAgrees()

    def test_29_price_moved(self):
        """R59 (test 29): quotes 2 % below the ticker: price_moved, attempt
        1; after two more runs, failed with an activity for Ana and Beto; no
        order was sent."""
        self.account.sim_price_move_pct = -2
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "price_moved")
        self.assertEqual(conversion.attempts, 1)
        self.run_engine()
        self.run_engine()
        self.assertEqual(conversion.state, "failed")
        self.assertEqual(conversion.attempts, 3)
        self.assertEqual(conversion.error, "El precio se movió más de lo permitido")
        self.assertTrue(
            set(conversion.activity_ids.user_id.ids) >= {self.ana.id, self.beto.id}
        )
        self.assertFalse(self.SimOrder.search([]))

    def test_30_partial_fill(self):
        """R59 (test 30): 60 % fills, then the order expires: one movement
        for 0.0012 BTC, 0.0008 back in the queue, sold by the next run."""
        self.account.sim_partial_pct = 60
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "partially_filled")
        self.assertTrue(conversion.closed)
        self.assertEqual(conversion.movement_id.quantity_atomic, "-120000")
        self.assertEqual(self.queue(), self.btc_atomic("0.00080000"))
        self.account.sim_partial_pct = 0
        self.run_engine()
        second = self.conversions()[1]
        self.assertEqual(second.state, "filled")
        self.assertEqual(second.filled_atomic, "80000")
        self.assertEqual(self.queue(), 0)
        self.assertLedgerAgrees()

    def test_31_timeout(self):
        """R60 (test 31): the sell times out but the simulator recorded the
        order: the conversion stays submitted, no second sell, and the next
        run's status by client reference posts the movement once."""
        self.account.sim_timeout_next = True
        self.go_live()
        self.receipt_sim("0.00200000")
        Account = type(self.account)
        original = Account._crypto_sell
        calls = []

        def counting(account, *args, **kwargs):
            calls.append(args)
            return original(account, *args, **kwargs)

        status_calls = []
        original_status = Account._crypto_status

        def status(account, order_ref, client_ref):
            status_calls.append((order_ref, client_ref))
            return original_status(account, order_ref, client_ref)

        self.patch(Account, "_crypto_sell", counting)
        self.patch(Account, "_crypto_status", status)
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "submitted")
        self.assertFalse(conversion.order_ref)
        self.assertEqual(len(calls), 1)
        self.assertFalse(status_calls)
        self.run_engine()
        self.assertEqual(status_calls[0], (None, conversion.client_ref))
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            self.Movement.search_count([("kind", "=", "conversion_out")]), 1
        )
        self.run_engine()
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            self.Movement.search_count([("kind", "=", "conversion_out")]), 1
        )
        self.assertLedgerAgrees()

    def test_32_insufficient_funds(self):
        """R55, R59 (test 32): the exchange answers insufficient_funds: the
        conversion waits for funds; once an opening movement adds BTC, it
        completes."""
        self.account.sim_insufficient_funds = True
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "waiting_funds")
        self.assertFalse(self.SimOrder.search([]))
        self.account.sim_insufficient_funds = False
        self.run_engine()
        self.assertEqual(conversion.state, "waiting_funds", "no new funds yet")
        self.opening(self.p_sim, "0.00100000", 3050.00, "2027-01-20 14:40:00")
        self.run_engine()
        self.assertEqual(conversion.state, "filled")
        self.assertEqual(conversion.filled_atomic, "200000")
        self.assertEqual(len(self.SimOrder.search([])), 1)
        self.assertLedgerAgrees()

    def test_waiting_funds_place_empty(self):
        """R53, R59 step 2: coins received in an own wallet queue, but the
        exchange place holds nothing: the rule's conversion waits for funds
        until a transfer brings them."""
        self.go_live()
        self.receipt_sim("0.00200000", place=self.p_btc_w)
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "waiting_funds")
        self.transfer(self.p_btc_w, self.p_sim, "0.00200000", "2027-01-20 14:30:00")
        self.run_engine()
        self.assertEqual(conversion.state, "filled")
        self.assertLedgerAgrees()

    def test_min_keep_and_minimum(self):
        """R54 minimum balance to keep, R57 minimum per conversion: the kept
        quantity is never sold and a queue worth less than the minimum
        waits."""
        self.rule.min_keep_text = "0.00150000"
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.filled_atomic, "50000")
        self.assertEqual(self.p_sim.quantity_atomic, "150000")
        self.rule.min_keep_text = False
        self.account.limit_min_conversion = 5000.00
        self.run_engine()
        self.assertEqual(len(self.conversions()), 1, "0.0015 BTC is worth 4,575.00")

    def test_target_coin(self):
        """R61, R33: a rule selling BTC into USDT posts a conversion out and a
        conversion in at the account's USDT place, cost = fair value of the
        USDT received."""
        p_usdt = self.env["account.crypto.place"].create(
            {
                "name": "Simulador – USDT",
                "coin_id": self.usdt.id,
                "kind": "exchange",
                "network": "internal",
                "account_id": self.acc_usdt.id,
            }
        )
        self.account.place_ids = [(4, p_usdt.id)]
        self.rule.write(
            {
                "target_kind": "coin",
                "target_coin_id": self.usdt.id,
                "target_currency_id": False,
            }
        )
        self.account.sim_price = "50000"
        self.price(self.usdt, "1.000000", "2027-01-20 14:00:00")
        self.go_live()
        self.receipt_sim("0.00200000")
        self.run_engine()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "filled")
        incoming = self.Movement.search([("kind", "=", "conversion_in")])
        self.assertEqual(incoming.place_id, p_usdt)
        self.assertEqual(incoming.quantity_atomic, "99600000")  # 99.60 USDT
        self.assertEqual(incoming.cost, 6075.60)
        self.assertEqual(conversion.movement_id.book_gain, -24.40)
        self.assertLedgerAgrees()
