# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R85: what a person does with a line: create the missing movement,
explain, correct, confirm or reject."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CSV_HEADER, CryptoReconcileCommon


@tagged("post_install", "-at_install")
class TestActions(CryptoReconcileCommon):
    def run_wizard(self, action, **values):
        """Fill and post the wizard an action opens, as the user would."""
        wizard = (
            self.env[action["res_model"]]
            .with_context(**action["context"])
            .create(values)
        )
        return wizard, wizard.action_post()

    def purchase(self, place, quantity, when, refs, cost=3050.00, usd=50.00):
        movement = self.Movement.create(
            {
                "kind": "purchase",
                "place_id": place.id,
                "time": self.utc(when),
                "quantity_atomic": str(place.coin_id._crypto_parse(quantity)),
                "cost": cost,
                "fair_value": cost,
                "external_refs": refs,
            }
        )
        movement._crypto_post(
            [
                {
                    "account": self.acc_exchange_usd,
                    "balance": -cost,
                    "currency": self.usd,
                    "amount_currency": -usd,
                }
            ]
        )
        return movement

    def test_37_create_movement_for_an_unknown_withdrawal(self):
        """Test 37 (R85): "Crear movimiento" on an unknown wallet line of
        −0.00050000 BTC opens "Registrar traslado" prefilled; posting it
        matches the line with the new movement, which carries the line's
        reference."""
        self.opening(self.p_btc_w, "0.01000000", 6000.00, "2027-01-02 12:00:00")
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER + "HASH-9;20/01/2027 10:00;BTC;-0,00050000;0;Traslado;\n",
        )
        line = self.line(statement, "HASH-9")
        self.assertEqual(line.match_state, "missing_in_books")
        action = line.action_create_movement()
        self.assertEqual(action["res_model"], "account.crypto.transfer.wizard")
        self.assertEqual(action["name"], "Registrar traslado")
        context = action["context"]
        self.assertEqual(context["default_place_id"], self.p_btc_w.id)
        self.assertEqual(context["default_quantity_text"], "0.00050000")
        self.assertEqual(context["default_time"], self.utc("2027-01-20 14:00:00"))
        __, result = self.run_wizard(action, destination_id=self.p_btc_x.id)
        out = self.Movement.search(
            [("place_id", "=", self.p_btc_w.id), ("kind", "=", "transfer_out")]
        )
        self.assertEqual(out.quantity_atomic, "-50000")
        self.assertEqual(out.external_refs, {"source": "HASH-9"})
        self.assertIn("HASH-9", out.external_refs_text)
        self.assertEqual(
            (line.match_state, line.match_by, line.movement_id),
            ("matched", "created", out),
        )
        self.assertNotIn(out, statement.gap_ids.movement_id)
        self.assertLedgerAgrees()

    def test_r85_create_movement_for_a_deposit(self):
        """R85: a deposit opens "Registrar traslado" into the place, from a
        place the user picks, or "Registrar compra"."""
        self.opening(self.p_btc_x, "0.01000000", 6000.00, "2027-01-02 12:00:00")
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER + "DEP-1;20/01/2027 10:00;BTC;0,00100000;0;Deposito;\n",
        )
        line = self.line(statement, "DEP-1")
        purchase = line.action_create_purchase()
        self.assertEqual(purchase["res_model"], "account.crypto.purchase.wizard")
        self.assertEqual(purchase["context"]["default_place_id"], self.p_btc_w.id)
        self.assertEqual(purchase["context"]["default_quantity_text"], "0.00100000")
        action = line.action_create_movement()
        self.assertEqual(action["res_model"], "account.crypto.transfer.wizard")
        self.assertEqual(action["context"]["default_destination_id"], self.p_btc_w.id)
        self.assertNotIn("default_place_id", action["context"])
        self.run_wizard(action, place_id=self.p_btc_x.id)
        incoming = self.Movement.search(
            [("place_id", "=", self.p_btc_w.id), ("kind", "=", "transfer_in")]
        )
        self.assertEqual(line.movement_id, incoming)
        self.assertEqual(line.match_state, "matched")

    def test_r85_create_movement_for_a_fee(self):
        """R85: a fee line opens an exchange fee disposal, prefilled."""
        self.opening(self.p_btc_x, "0.01000000", 6000.00, "2027-01-02 12:00:00")
        statement = self.statement(place=self.p_btc_x)
        self.import_csv(
            statement,
            CSV_HEADER + "FEE-1;20/01/2027 10:00;BTC;-0,00001000;0;Comision;\n",
        )
        line = self.line(statement, "FEE-1")
        action = line.action_create_movement()
        self.assertEqual(action["res_model"], "account.crypto.exchange.fee.wizard")
        self.assertEqual(action["context"]["default_quantity_text"], "0.00001000")
        self.run_wizard(action, price_text="50000")
        fee = line.movement_id
        self.assertEqual((fee.kind, fee.quantity_atomic), ("exchange_fee", "-1000"))
        self.assertEqual(line.match_state, "matched")
        # 0.00001 BTC × 50,000 USD × 61 DOP = 30.50 to the fees account
        self.assertEqual(fee.fair_value, 30.50)
        self.assertLedgerAgrees()

    def test_r85_receipt_without_transaction(self):
        """R85: for a receipt the payment transaction is looked up by the
        reference; when there is none the user is told what to do."""
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER + "PAGO-7;20/01/2027 10:00;BTC;0,001;0;Cobro;\n",
        )
        line = self.line(statement, "PAGO-7")
        with self.assertRaisesRegex(UserError, "PAGO-7"):
            line.action_create_movement()

    def test_r85_explain(self):
        """R85: "Explicar" needs a note and the treasury manager group; the
        explanation is logged."""
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER + "X-1;20/01/2027 10:00;BTC;0,001;0;Deposito;\n",
        )
        line = self.line(statement, "X-1")
        Wizard = self.env["account.crypto.statement.explain.wizard"]
        context = {"active_id": line.id, "active_model": line._name}
        with self.assertRaises(UserError):  # AccessError is a UserError
            Wizard.with_user(self.dario).with_context(**context).create(
                {"note": "No"}
            ).action_apply()
        with self.assertRaises(UserError):
            line._crypto_explain("  ")
        Wizard.with_user(self.carla).with_context(**context).create(
            {"note": "Depósito de prueba del procesador"}
        ).action_apply()
        self.assertEqual(line.match_state, "explained")
        self.assertEqual(line.note, "Depósito de prueba del procesador")
        log = self.env["account.crypto.log"].search(
            [("res_model", "=", line._name), ("res_id", "=", line.id)]
        )
        self.assertEqual(log.user_id, self.carla)
        self.assertIn("X-1", log.summary)

    def test_r85_correct(self):
        """R85: "Corregir" on a different quantity cancels the movement and
        posts it again with the source's quantity, in one step that a person
        starts; the line is then matched."""
        old = self.purchase(
            self.p_btc_x, "0.00100000", "2027-01-20 14:00:00", {"ledger": "LED-1"}
        )
        statement = self.statement(place=self.p_btc_x)
        self.import_csv(
            statement,
            CSV_HEADER + "LED-1;20/01/2027 10:00;BTC;0,00110000;0;Deposito;\n",
        )
        line = self.line(statement, "LED-1")
        self.assertEqual(line.match_state, "quantity_differs")
        action = line.action_correct()
        self.assertEqual(old.state, "posted")  # nothing done yet
        self.assertEqual(action["res_model"], "account.crypto.purchase.wizard")
        context = action["context"]
        self.assertEqual(context["default_quantity_text"], "0.00110000")
        self.assertEqual(context["default_journal_id"], self.kraken_usd.id)
        self.assertEqual(context["default_amount"], 50.00)
        self.run_wizard(action)
        self.assertEqual(old.state, "cancelled")
        new = line.movement_id
        self.assertNotEqual(new, old)
        self.assertEqual((new.kind, new.quantity_atomic), ("purchase", "110000"))
        self.assertEqual(new.external_refs, {"ledger": "LED-1"})
        self.assertEqual(line.match_state, "matched")
        self.assertLedgerAgrees()

    def test_r85_correct_refused_when_lots_were_used(self):
        """R85, R21: "Corregir" is refused while a later movement used the
        movement's lots, and nothing is cancelled."""
        old = self.purchase(
            self.p_btc_x, "0.00100000", "2027-01-20 14:00:00", {"ledger": "LED-2"}
        )
        self.transfer(self.p_btc_x, self.p_btc_w, "0.00050000", "2027-01-21 14:00:00")
        statement = self.statement(place=self.p_btc_x)
        self.import_csv(
            statement,
            CSV_HEADER + "LED-2;20/01/2027 10:00;BTC;0,00110000;0;Deposito;\n",
        )
        line = self.line(statement, "LED-2")
        with self.assertRaisesRegex(UserError, "no se puede anular"):
            line.action_correct()
        self.assertEqual(old.state, "posted")
        self.assertEqual(line.match_state, "quantity_differs")

    def test_r85_correct_refused_for_a_receipt(self):
        """R85: a receipt is posted from its payment; it is not re-posted
        from a statement."""
        self.movement(
            self.p_btc_w, "0.00100000", "2027-01-20 14:00:00", {"payment": "PAY-2"}
        )
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER + "PAY-2;20/01/2027 10:00;BTC;0,0011;0;Cobro;\n",
        )
        with self.assertRaises(UserError):
            self.line(statement, "PAY-2").action_correct()

    def test_r85_only_managers_act(self):
        """R85: the accountant reads statements but does not change them."""
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER + "X-2;20/01/2027 10:00;BTC;0,001;0;Deposito;\n",
        )
        as_dario = statement.with_user(self.dario)
        self.assertEqual(as_dario.line_ids.reference, "X-2")
        with self.assertRaises(UserError):  # AccessError is a UserError
            as_dario.action_done()
        with self.assertRaises(UserError):  # AccessError is a UserError
            as_dario.line_ids.action_create_movement()
