# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 1-9 and 15 of specs/payment_crypto_treasury.md
(sub-ledger, M1)."""

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from .common import CryptoLedgerCommon


@tagged("post_install", "-at_install")
class TestLedger(CryptoLedgerCommon):
    def lot(self, movement):
        return movement.created_lot_ids

    # ------------------------------------------------------------------
    def test_01_exact_quantities(self):
        """Test 1 (R8, R9, R10): quantities are whole atomic units, the float
        mirror is never read, and emptying lots leaves no residue."""
        self.make_policy()
        first = self.opening(
            self.p_xmr_w, "0.123456789012", 1000.00, "2027-01-10 12:00:00"
        )
        second = self.opening(
            self.p_xmr_w, "0.000000000001", 0.01, "2027-01-11 12:00:00"
        )
        self.assertEqual(first.quantity_atomic, "123456789012")
        self.assertEqual(self.p_xmr_w.quantity_atomic, "123456789013")
        self.assertEqual(self.p_xmr_w.quantity_display, "0.123456789013 XMR")
        # the mirror is for display only
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE account_crypto_movement SET quantity = 0 WHERE id IN %s",
            [tuple((first | second).ids)],
        )
        self.env.invalidate_all()
        self.assertEqual(self.p_xmr_w.quantity_atomic, "123456789013")
        self.sale(
            self.p_xmr_w,
            "0.123456789013",
            "2027-01-20 15:00:00",
            journal=self.bank_dop,
            net=1500.00,
        )
        lots = self.lot(first) | self.lot(second)
        self.assertEqual(lots.mapped("remaining_atomic"), ["0", "0"])
        self.assertEqual(lots.mapped("remaining_cost"), [0.0, 0.0])
        self.assertEqual(set(lots.mapped("state")), {"closed"})
        self.assertEqual(self.p_xmr_w.quantity_atomic, "0")
        self.assertLedgerAgrees()

    def test_01b_coins_shipped(self):
        """R8: BTC, USDT and XMR ship with 8, 6 and 12 decimals; codes are
        upper-case letters and digits, decimals 0 to 18."""
        self.assertEqual(
            [(c.code, c.decimals) for c in self.btc | self.usdt | self.xmr],
            [("BTC", 8), ("USDT", 6), ("XMR", 12)],
        )
        Coin = self.env["account.crypto.coin"]
        with self.assertRaises(ValidationError):
            Coin.create({"code": "usdc", "name": "x", "decimals": 6})
        with self.assertRaises(ValidationError):
            Coin.create({"code": "ABCDEFGHIJK", "name": "x", "decimals": 6})
        with self.assertRaises(ValidationError):
            Coin.create({"code": "USDC", "name": "x", "decimals": 19})
        self.assertTrue(
            Coin.create({"code": "USDC", "name": "USD Coin", "decimals": 6})
        )

    def test_02_holding_account(self):
        """Test 2 (R6, R7): a holding account with a currency is refused; a
        cash account gives a warning and saves."""
        with self.assertRaisesRegex(
            ValidationError,
            "La cuenta de un criptoactivo no puede tener una moneda: el saldo en "
            "unidades se lleva en el submayor.",
        ):
            self.p_btc_x.with_env(self.env).account_id = self.acc_exchange_usd
        cash = self.env["account.account"].create(
            {
                "code": "1101.99",
                "name": "Caja de ejemplo",
                "account_type": "asset_cash",
                "company_ids": [Command.set(self.company.ids)],
            }
        )
        with (
            Form(self.p_btc_x.with_env(self.env)) as form,
            self.assertLogs("odoo.tests.form.onchange", "WARNING") as logs,
        ):
            form.account_id = cash
            self.assertIn(
                "una tenencia de criptoactivos no es efectivo", logs.output[0]
            )
            self.assertEqual(
                form.account_warning,
                "Según la decisión del Comité de Interpretaciones de las NIIF de junio "
                "de 2019, una tenencia de criptoactivos no es efectivo. Revise el tipo "
                "de esta cuenta con su contador.",
            )
        self.assertEqual(self.p_btc_x.account_id, cash)
        self.assertFalse(self.p_btc_w.account_warning)

    def test_03_policy(self):
        """Test 3 (R11, R12, R13): no posting without a policy; the form
        starts empty with "Confirmar política" disabled; each choice keeps
        who chose it, when, and its source."""
        with self.assertRaisesRegex(
            UserError,
            "Antes de registrar movimientos de criptoactivos, la empresa debe elegir "
            "su política contable y fiscal",
        ):
            self.receipt(self.p_btc_w, "0.00200000", 6100.00, "2027-01-15 14:00:00")
        Policy = self.env["account.crypto.policy"].with_user(self.dario)
        arch = Policy.get_view(view_type="form")["arch"]
        self.assertIn('disabled="1"', arch)
        self.assertIn("Confirmar política", arch)
        with freeze_time("2027-01-01 09:00:00"):
            form = Form(Policy)
            form.effective_date = self.date("2027-01-01")
            for field in (
                "cost_method",
                "lot_pooling",
                "measurement",
                "tax_gain_timing",
                "tax_gain_class",
                "long_term_days",
                "closing_price_source",
                "cutoff_time",
            ):
                self.assertFalse(form[field], field)
            self.assertFalse(form.can_confirm)
            form.cost_method = "fifo"
            form.lot_pooling = "place"
            form.measurement = "cost"
            form.tax_gain_timing = "on_money"
            form.tax_gain_class = "ordinary"
            self.assertFalse(form.can_confirm)
            form.long_term_days = "365"
            form.closing_price_source = "manual"
            form.cutoff_time = "23:59:59"
            self.assertTrue(form.can_confirm)
            form.gain_account_id = self.acc_gain
            form.loss_account_id = self.acc_loss
            form.fee_account_id = self.acc_fees
            form.refund_difference_account_id = self.acc_refund_diff
            form.surcharge_account_id = self.acc_surcharge
            policy = form.save()
        self.assertEqual(policy.cost_method_chosen_by, self.dario)
        self.assertEqual(str(policy.cost_method_chosen_at), "2027-01-01 09:00:00")
        self.assertEqual(policy.tax_gain_timing_chosen_by, self.dario)
        self.assertIn("DGII", policy.tax_gain_timing_source)
        self.assertIn("Código Tributario", policy.tax_gain_timing_source)
        self.assertIn("IRS", policy.cost_method_source)
        self.assertTrue(policy.measurement_source)
        self.assertIn(
            "Comité de Interpretaciones",
            policy.cost_method_help + policy.measurement_help,
        )
        policy.action_confirm()
        self.assertEqual(policy.state, "confirmed")
        self.assertEqual(policy.journal_id.code, "CRIP")
        self.assertEqual(policy.confirmed_by_id, self.dario)
        log = self.env["account.crypto.log"].search(
            [("res_model", "=", policy._name), ("res_id", "=", policy.id)]
        )
        self.assertEqual(log.kind, "setting_change")
        self.assertEqual(log.user_id, self.dario)
        # R11: a confirmed version is not edited; a new version starts later
        with self.assertRaises(UserError):
            policy.with_user(self.dario).cost_method = "average"
        action = policy.with_user(self.dario).action_new_version()
        new = Policy.browse(action["res_id"])
        self.assertEqual(new.state, "draft")
        self.assertGreater(new.effective_date, policy.effective_date)
        self.assertEqual(new.cost_method_chosen_by, self.dario)
        # R12 is now satisfied
        self.receipt(self.p_btc_w, "0.00200000", 6100.00, "2027-01-15 14:00:00")
        self.assertLedgerAgrees()

    def test_03b_policy_hook_and_values(self):
        """R13, R15: confirming needs the accounts and goes through the
        protected-change hook that the two-person rule overrides; P6, P10 and
        P12 are checked."""
        Policy = self.env["account.crypto.policy"]
        with self.assertRaises(ValidationError):
            self.make_policy(
                confirm=False, measurement="inventory_nrv", selling_costs_pct="12"
            )
        with self.assertRaises(ValidationError):
            self.make_policy(confirm=False, cutoff_time="24:00")
        policy = self.make_policy(confirm=False, measurement="inventory_nrv")
        self.assertFalse(policy.can_confirm)  # P6 is needed for this option
        policy.selling_costs_pct = "0.50"
        self.assertTrue(policy.can_confirm)
        # R15: the accounts the chosen options need are required to confirm
        gain = policy.gain_account_id
        policy.gain_account_id = False
        with self.assertRaisesRegex(
            UserError, "Configure estas cuentas antes de confirmar"
        ):
            policy.action_confirm()
        policy.gain_account_id = gain
        sentinel = {"type": "ir.actions.act_window", "res_model": "x"}
        original = type(Policy)._crypto_protected_change
        try:
            type(Policy)._crypto_protected_change = lambda self, action: sentinel
            self.assertEqual(policy.action_confirm(), sentinel)
            self.assertEqual(policy.state, "draft")
        finally:
            type(Policy)._crypto_protected_change = original
        policy.action_confirm()
        self.assertEqual(policy.state, "confirmed")

    def w1_lot(self):
        """L1 of W1: 0.00200000 BTC at P-BTC-W, cost 6,100.00."""
        return self.receipt(
            self.p_btc_w, "0.00200000", 6100.00, "2027-01-15 14:00:00", self.customer
        )

    def w3(self):
        receipt = self.w1_lot()
        price = self.price(self.btc, "53000.00", "2027-01-18 15:00:00")
        movements = self.transfer(
            self.p_btc_w,
            self.p_btc_x,
            "0.00199000",
            "2027-01-18 15:00:00",
            fee="0.00001000",
            price=price,
        )
        return receipt, movements

    def test_04_transfer_with_fee(self):
        """Test 4 (R16, R18, R27, W3): a transfer keeps lots; its network fee
        is a disposal with its own entry."""
        self.make_policy()
        receipt, movements = self.w3()
        fee, out, incoming = movements
        self.assertEqual(
            (fee.kind, out.kind, incoming.kind),
            ("network_fee", "transfer_out", "transfer_in"),
        )
        self.assertEntry(
            fee.move_id,
            [
                ("6201.02", 32.33, 0.0, None),
                ("1105.01", 0.0, 30.50, None),
                ("4201.01", 0.0, 1.83, None),
            ],
        )
        self.assertEqual(out.move_id, incoming.move_id)
        self.assertNotEqual(out.move_id, fee.move_id)
        self.assertEntry(
            out.move_id,
            [("1105.02", 6069.50, 0.0, None), ("1105.01", 0.0, 6069.50, None)],
        )
        l1 = receipt.created_lot_ids
        self.assertEqual(l1.state, "closed")
        l1b = incoming.created_lot_ids
        self.assertEqual(l1b.place_id, self.p_btc_x)
        self.assertEqual(str(l1b.acquired_at), "2027-01-15 14:00:00")
        self.assertEqual(l1b.cost, 6069.50)
        self.assertEqual(l1b.parent_id, l1)
        self.assertEqual(fee.book_gain, 1.83)
        self.assertEqual(fee.tax_gain, 1.83)
        self.assertFalse(fee.tax_gain_empty)
        # R22: the fee's items are linked to the movement
        self.assertEqual(
            fee.move_id.line_ids.filtered("crypto_movement_id").account_id,
            self.acc_btc_wallet,
        )
        self.assertLedgerAgrees()

    def w4_start(self):
        """P-BTC-X holds L1b (from W3) and L3 (0.001 BTC, 3,172.00, 16 Jan)."""
        __, movements = self.w3()
        l3 = self.receipt(self.p_btc_x, "0.00100000", 3172.00, "2027-01-16 12:00:00")
        return movements[2].created_lot_ids, l3.created_lot_ids

    def test_05_manual_sale_gain(self):
        """Test 5 (R25, R27, R34, W4): a manual sale for USD takes lots oldest
        first; its entry equals W4."""
        self.make_policy()
        l1b, l3 = self.w4_start()
        sale = self.sale(
            self.p_btc_x, "0.00200000", "2027-01-20 15:00:00", net=109.60, fee=0.40
        )
        self.assertEqual(sale.kind, "conversion_out")
        self.assertEntry(
            sale.move_id,
            [
                ("1106.01", 6685.60, 0.0, 109.60),
                ("1105.02", 0.0, 6101.22, None),
                ("4201.01", 0.0, 584.38, None),
            ],
        )
        allocations = sale.allocation_ids.sorted("sequence")
        self.assertEqual(allocations.lot_id, l1b | l3)
        self.assertEqual(
            allocations.mapped("quantity_display"), ["0.00199000", "0.00001000"]
        )
        self.assertEqual(allocations.mapped("cost_released"), [6069.50, 31.72])
        self.assertEqual(l3.remaining_display, "0.00099000")
        self.assertEqual(l3.remaining_cost, 3140.28)
        self.assertEqual(sale.fee_value, 24.40)
        self.assertEqual(sale.fair_value, 6710.00)
        self.assertEqual(sale.book_gain, 584.38)
        self.assertLedgerAgrees()

    def test_06_manual_sale_loss(self):
        """Test 6 (R27, W5): the next sale gives a loss; L3 is closed."""
        self.make_policy()
        __, l3 = self.w4_start()
        self.sale(
            self.p_btc_x, "0.00200000", "2027-01-20 15:00:00", net=109.60, fee=0.40
        )
        sale = self.sale(
            self.p_btc_x, "0.00099000", "2027-01-25 15:00:00", net=47.33, fee=0.19
        )
        self.assertEntry(
            sale.move_id,
            [
                ("1106.01", 2887.13, 0.0, 47.33),
                ("6201.01", 253.15, 0.0, None),
                ("1105.02", 0.0, 3140.28, None),
            ],
        )
        self.assertEqual(l3.state, "closed")
        self.assertLedgerAgrees()

    def xmr_lots(self):
        a = self.opening(self.p_xmr_w, "1.000000000000", 9000.00, "2027-01-10 12:00:00")
        b = self.opening(
            self.p_xmr_w, "1.000000000000", 12000.00, "2027-01-12 12:00:00"
        )
        return a.created_lot_ids, b.created_lot_ids

    def test_07_average_cost(self):
        """Test 7 (R25, average): the pool's average cost is released and the
        remaining lots are reset to the new average."""
        self.make_policy(cost_method="average")
        a, b = self.xmr_lots()
        sale = self.sale(
            self.p_xmr_w,
            "0.500000000000",
            "2027-01-20 15:00:00",
            journal=self.bank_dop,
            net=6000.00,
        )
        self.assertEqual(sale.cost_released, 5250.00)
        self.assertEqual(sale.book_gain, 750.00)
        self.assertEqual(sale.allocation_ids.lot_id, a)
        self.assertEqual(sale.allocation_ids.quantity_display, "0.500000000000")
        self.assertEqual(sale.allocation_ids.holding_days, 10)
        self.assertEqual(
            (a.remaining_display, a.remaining_cost), ("0.500000000000", 5250.00)
        )
        self.assertEqual(
            (b.remaining_display, b.remaining_cost), ("1.000000000000", 10500.00)
        )
        self.assertLedgerAgrees()

    def test_08_specific_identification(self):
        """Test 8 (R26, specific): a person picks the lot; a system disposal
        follows the standing order (highest cost first)."""
        self.make_policy(cost_method="specific", specific_order="hifo")
        a, b = self.xmr_lots()
        form = Form(
            self.env["account.crypto.sale.wizard"].with_context(
                default_place_id=self.p_xmr_w.id
            )
        )
        form.time = self.utc("2027-01-20 15:00:00")
        form.quantity_text = "0.500000000000"
        form.journal_id = self.bank_dop
        form.net_amount = 6000.00
        self.assertTrue(form.show_picks)
        self.assertEqual(len(form.pick_ids), 2)
        with form.pick_ids.edit(1) as pick:
            self.assertEqual(pick.lot_id, b)
            pick.quantity_text = "0.500000000000"
        action = form.save().action_post()
        sale = self.Movement.browse(action["res_id"])
        self.assertEqual(sale.allocation_ids.lot_id, b)
        self.assertEqual(sale.cost_released, 6000.00)
        self.assertEqual(sale.book_gain, 0.0)
        # a fee taken by the network, made by the system: no picking
        price = self.price(self.xmr, "12000", "2027-01-21 12:00:00", currency=self.dop)
        fee = self.Movement.create(
            {
                "kind": "network_fee",
                "place_id": self.p_xmr_w.id,
                "time": self.utc("2027-01-21 12:00:00"),
                "quantity_atomic": str(-self.xmr._crypto_parse("0.001000000000")),
                "price_id": price.id,
                "fair_value": 12.00,
            }
        )
        fee._crypto_post()
        self.assertEqual(fee.allocation_ids.lot_id, b)
        self.assertEqual(fee.cost_released, 12.00)
        self.assertEqual(fee.book_gain, 0.0)
        # B is also what the standing order takes; a pick against the order
        # (A, lower cost) shows that the person's choice is followed.
        form = Form(
            self.env["account.crypto.sale.wizard"].with_context(
                default_place_id=self.p_xmr_w.id
            )
        )
        form.time = self.utc("2027-01-22 15:00:00")
        form.quantity_text = "0.100000000000"
        form.journal_id = self.bank_dop
        form.net_amount = 900.00
        with form.pick_ids.edit(0) as pick:
            self.assertEqual(pick.lot_id, a)
            pick.quantity_text = "0.100000000000"
        action = form.save().action_post()
        second = self.Movement.browse(action["res_id"])
        self.assertEqual(second.allocation_ids.lot_id, a)
        self.assertEqual(second.cost_released, 900.00)
        self.assertEqual(second.book_gain, 0.0)
        self.assertLedgerAgrees()

    def test_09_company_pooling(self):
        """Test 9 (R24, P3 company): refused while the places of a coin use
        different holding accounts; lots are then taken company-wide."""
        with self.assertRaisesRegex(UserError, "BTC"):
            self.make_policy(lot_pooling="company")
        self.p_btc_x.account_id = self.acc_btc_wallet
        self.make_policy(lot_pooling="company")
        x = self.opening(self.p_btc_w, "0.01", 30000.00, "2027-01-10 12:00:00")
        y = self.opening(self.p_btc_x, "0.01", 31000.00, "2027-01-12 12:00:00")
        sale = self.sale(
            self.p_btc_x,
            "0.005",
            "2027-01-20 15:00:00",
            journal=self.bank_dop,
            net=16000.00,
        )
        self.assertEqual(sale.cost_released, 15000.00)
        self.assertEqual(sale.allocation_ids.lot_id, x.created_lot_ids)
        self.assertEqual(self.p_btc_x.quantity_display, "0.00500000 BTC")
        self.assertEqual(self.p_btc_w.quantity_display, "0.01000000 BTC")
        self.assertEqual(x.created_lot_ids.remaining_display, "0.00500000")
        self.assertEqual(y.created_lot_ids.remaining_display, "0.01000000")
        self.assertLedgerAgrees()

    def test_17_purchase_and_other_out(self):
        """R34, R35: "Registrar compra" turns money into a lot at its cost;
        "Registrar salida" disposes at the typed price with a loss line;
        each posting is logged with its user."""
        self.make_policy()
        form = Form(
            self.env["account.crypto.purchase.wizard"].with_context(
                default_place_id=self.p_btc_x.id
            )
        )
        form.time = self.utc("2027-01-20 15:00:00")
        form.quantity_text = "0.00100000"
        form.journal_id = self.kraken_usd
        form.amount = 53.00
        self.assertIn("3,233.00", form.preview_html)
        action = form.save().action_post()
        purchase = self.Movement.browse(action["res_id"])
        self.assertEqual(purchase.kind, "purchase")
        self.assertEntry(
            purchase.move_id,
            [("1105.02", 3233.00, 0.0, None), ("1106.01", 0.0, 3233.00, -53.00)],
        )
        lot = purchase.created_lot_ids
        self.assertEqual((lot.remaining_display, lot.cost), ("0.00100000", 3233.00))
        self.assertEqual(lot.tax_basis, 3233.00)
        log = self.env["account.crypto.log"].search(
            [("res_model", "=", purchase._name), ("res_id", "=", purchase.id)]
        )
        self.assertEqual(log.kind, "movement_posted")
        self.assertEqual(log.user_id, self.env.user)
        gifts = self.env["account.account"].create(
            {
                "code": "6301.01",
                "name": "Donaciones",
                "account_type": "expense",
                "company_ids": [Command.set(self.company.ids)],
            }
        )
        form = Form(
            self.env["account.crypto.other.out.wizard"].with_context(
                default_place_id=self.p_btc_x.id
            )
        )
        form.time = self.utc("2027-02-02 15:00:00")
        form.quantity_text = "0.00040000"
        form.account_id = gifts
        form.price_currency_id = self.usd
        form.price_text = "50000.00"
        form.reason = "Donación de ejemplo"
        action = form.save().action_post()
        out = self.Movement.browse(action["res_id"])
        # 0.0004 × 50,000 USD × 62 = 1,240.00; cost 0.4 × 3,233.00 = 1,293.20
        self.assertEqual(out.price_id.source, "manual")
        self.assertEntry(
            out.move_id,
            [
                ("6301.01", 1240.00, 0.0, None),
                ("6201.01", 53.20, 0.0, None),
                ("1105.02", 0.0, 1293.20, None),
            ],
        )
        self.assertEqual(lot.remaining_display, "0.00060000")
        self.assertLedgerAgrees()

    def test_15_cancel(self):
        """Test 15 (R21, R22): cancelling restores lots and reverses the
        entry, only while no later movement used them; no negative
        quantity."""
        self.make_policy()
        l1b, l3 = self.w4_start()
        sale = self.sale(
            self.p_btc_x, "0.00200000", "2027-01-20 15:00:00", net=109.60, fee=0.40
        )
        sale.action_cancel()
        self.assertEqual(sale.state, "cancelled")
        self.assertEqual(
            (l1b.remaining_display, l1b.remaining_cost), ("0.00199000", 6069.50)
        )
        self.assertEqual(
            (l3.remaining_display, l3.remaining_cost), ("0.00100000", 3172.00)
        )
        self.assertEqual(l1b.state, "open")
        reversal = self.env["account.move"].search(
            [("reversed_entry_id", "=", sale.move_id.id)]
        )
        self.assertEqual(reversal.state, "posted")
        self.assertEqual(self.p_btc_x.quantity_display, "0.00299000 BTC")
        self.assertLedgerAgrees()
        # sell again, then a later sale uses L3: the first can't be cancelled
        sale = self.sale(
            self.p_btc_x, "0.00200000", "2027-01-20 15:00:00", net=109.60, fee=0.40
        )
        later = self.sale(
            self.p_btc_x, "0.00099000", "2027-01-25 15:00:00", net=47.33, fee=0.19
        )
        with self.assertRaisesRegex(
            UserError,
            "Este movimiento no se puede anular: sus lotes ya se usaron en "
            f"{later.name}",
        ):
            sale.action_cancel()
        self.assertTrue(later.name.startswith("CRM/2027/"))
        self.opening(self.p_btc_x, "0.00099000", 3000.00, "2027-01-26 12:00:00")
        with self.assertRaisesRegex(
            UserError,
            "No hay suficiente saldo de BTC en Kraken – BTC: disponible 0.00099000, "
            "requerido 0.00100000.",
        ):
            self.sale(
                self.p_btc_x, "0.00100000", "2027-01-27 15:00:00", net=50.00, fee=0.0
            )
        self.assertLedgerAgrees()
