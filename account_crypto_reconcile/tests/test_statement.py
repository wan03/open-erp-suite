# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R80, R82, R84, R86: statements, rows from a source, balances and
closing."""

from datetime import datetime, timezone

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account_crypto_ledger.models.account_crypto_place import (
    AccountCryptoPlace,
)

from .common import CSV_HEADER, CSV_TEST_38, CryptoReconcileCommon


@tagged("post_install", "-at_install")
class TestStatement(CryptoReconcileCommon):
    def test_r80_statement(self):
        """R80: a statement has a place, a source, a period in UTC, lines,
        an optional reported balance and a state, and a reference."""
        statement = self.statement(source="btcpay")
        self.assertEqual(statement.state, "draft")
        self.assertEqual(statement.company_id, self.company)
        self.assertEqual(statement.coin_id, self.btc)
        self.assertTrue(statement.name.startswith("EXT/"))
        with self.assertRaises(UserError):
            self.statement(date_from="2027-02-01 00:00:00")

    def test_r84_coin_balance(self):
        """R84: the source's balance, the sub-ledger quantity at the end time
        and their difference; R86: an unexplained difference blocks closing."""
        self.movement(self.p_btc_w, "0.00200000", "2027-01-15 14:00:00")
        self.movement(self.p_btc_w, "0.00100000", "2027-02-15 14:00:00")
        statement = self.statement()
        statement.reported_balance_text = "0.00250000"
        self.assertEqual(statement.books_balance_display, "0.00200000 BTC")
        self.assertEqual(statement.reported_balance_display, "0.00250000 BTC")
        self.assertEqual(statement.balance_difference_display, "-0.00050000 BTC")
        self.assertTrue(statement.balance_differs)
        statement.gap_ids.write({"note": "Revisado"})
        with self.assertRaisesRegex(UserError, "saldo"):
            statement.action_done()
        statement.balance_note = "Cobro aún sin confirmar en libros"
        statement.action_done()
        self.assertEqual(statement.state, "done")
        with self.assertRaises(UserError):
            statement.reported_balance_text = "0.000000001"

    def test_r84_money_balance(self):
        """R84: for an exchange, the money balance the source gives, the
        balance in that currency of the money journal's account at the end
        time, and the difference."""
        self.opening(self.p_btc_x, "0.01000000", 6000.00, "2027-01-02 12:00:00")
        self.sale(
            self.p_btc_x,
            "0.00200000",
            "2027-01-20 15:00:00",
            net=109.60,
            fee=0.40,
        )
        statement = self.statement(place=self.p_btc_x, source="exchange")
        self.import_csv(
            statement,
            CSV_HEADER + "M-1;20/01/2027 11:00;USD;109,60;0,40;Operacion;ORD-1\n",
        )
        money = statement.money_ids
        self.assertEqual(money.journal_id, self.kraken_usd)  # the only USD journal
        self.assertAlmostEqual(money.books_balance, 109.60)
        money.reported_text = "120.00"
        self.assertAlmostEqual(money.difference, -10.40)
        statement.line_ids.filtered(lambda line: not line.is_money)._crypto_explain(
            "x"
        )
        statement.gap_ids.write({"note": "Venta registrada a mano"})
        with self.assertRaisesRegex(UserError, "USD"):
            statement.action_done()
        money.reported_text = "109.60"
        self.assertFalse(money.difference)
        statement.action_done()

    def test_r86_closing(self):
        """R86: closing needs every line matched or explained and every
        movement missing in the source noted; matched movements then show
        the statement and "Conciliado con la fuente"; going back to draft
        undoes it."""
        mov_a = self.movement(
            self.p_btc_w, "0.00200000", "2027-01-15 14:00:00", {"payment": "PAGO-0001"}
        )
        mov_b = self.movement(self.p_btc_w, "0.00100000", "2027-01-17 20:00:00")
        self.movement(
            self.p_btc_w, "0.00050000", "2027-01-20 12:00:00", {"payment": "PAGO-0003"}
        )
        extra = self.movement(self.p_btc_w, "0.00070000", "2027-01-25 12:00:00")
        statement = self.statement()
        self.import_csv(statement, CSV_TEST_38)
        with self.assertRaisesRegex(UserError, "Sugerido|sugerid"):
            statement.action_done()
        self.line(statement, "").action_confirm()
        with self.assertRaisesRegex(UserError, "Cantidad diferente|cantidad"):
            statement.action_done()
        self.line(statement, "PAGO-0003")._crypto_explain("Diferencia de prueba")
        self.assertEqual(statement.gap_ids.movement_id, extra)
        with self.assertRaisesRegex(UserError, "Falta en la fuente"):
            statement.action_done()
        statement.gap_ids.note = "Cobro fuera del procesador"
        statement.action_done()
        self.assertEqual(statement.state, "done")
        self.assertEqual(mov_a.reconcile_state, "reconciled")
        self.assertEqual(mov_b.reconcile_state, "reconciled")
        self.assertEqual(mov_a.crypto_statement_id, statement)
        self.assertEqual(extra.reconcile_state, "none")
        with self.assertRaises(UserError):
            self.line(statement, "PAGO-0001").action_reject()
        statement.action_draft()
        self.assertEqual(statement.state, "draft")
        self.assertEqual(mov_a.reconcile_state, "none")
        self.assertFalse(mov_a.crypto_statement_id)

    def test_37_rows_from_the_source(self):
        """Test 37's matching (R82, R83, R84, R87) with the source hook of
        M1 answering as M6 will: settled payments of two invoices, wallet
        transactions (one with the on-chain payment's txid, one unknown) and
        the wallet's confirmed balance."""
        on_chain = self.movement(
            self.p_btc_w,
            "0.00100000",
            "2027-01-15 14:00:00",
            {"invoice": "INV-A", "payment": "TX1-0", "txid": "TX1"},
        )
        lightning = self.movement(
            self.p_btc_w,
            "0.00020000",
            "2027-01-16 14:00:00",
            {"invoice": "INV-B", "payment": "LN-PAY-1"},
        )
        calls = []

        def source_rows(place, since, until):
            calls.append((place, since, until))
            return {
                "rows": [
                    {
                        "reference": "TX1-0",
                        "kind": "receipt",
                        "time": 1800021600,  # 2027-01-15 14:00:00 UTC
                        "quantity": "0.00100000",
                        "raw": {"invoice": "INV-A"},
                    },
                    {
                        "reference": "LN-PAY-1",
                        "kind": "receipt",
                        "time": datetime(2027, 1, 16, 14, 0, tzinfo=timezone.utc),
                        "quantity": "0.00020000",
                    },
                    {
                        "reference": "TX1",
                        "kind": "transfer",
                        "time": "2027-01-15T14:10:00+00:00",
                        "quantity": "0.00100000",
                    },
                    {
                        "reference": "TX-UNKNOWN",
                        "kind": "transfer",
                        "time": datetime(2027, 1, 22, 9, 0),
                        "quantity": "-0.00050000",
                    },
                    {"reference": "BROKEN", "kind": "receipt", "quantity": "1"},
                ],
                "balance": "0.0005",
                "money_balances": {"USD": "12.50"},
            }

        self.patch(AccountCryptoPlace, "_crypto_source_rows", source_rows)
        statement = self.statement(source="btcpay")
        statement.action_fetch()
        self.assertEqual(
            calls, [(self.p_btc_w, statement.date_from, statement.date_to)]
        )
        self.assertEqual(len(statement.line_ids), 4)
        self.assertEqual(self.line(statement, "TX1-0").movement_id, on_chain)
        self.assertEqual(self.line(statement, "LN-PAY-1").movement_id, lightning)
        self.assertEqual(self.line(statement, "TX1").movement_id, on_chain)
        on_chain_lines = self.line(statement, "TX1-0") | self.line(statement, "TX1")
        self.assertEqual(set(on_chain_lines.mapped("match_state")), {"matched"})
        unknown = self.line(statement, "TX-UNKNOWN")
        self.assertEqual(unknown.match_state, "missing_in_books")
        self.assertIn("BROKEN", statement.message_ids[0].body)
        self.assertEqual(statement.reported_balance_text, "0.00050000")
        # R84: a money balance the source gives goes to the tab "Dinero"
        self.assertEqual(statement.money_ids.currency_id, self.usd)
        self.assertEqual(statement.money_ids.reported_text, "12.5")
        self.assertEqual(statement.money_ids.journal_id, self.kraken_usd)
        self.assertEqual(statement.books_balance_display, "0.00120000 BTC")
        self.assertEqual(statement.balance_difference_display, "0.00070000 BTC")
        action = unknown.action_create_movement()
        self.assertEqual(action["res_model"], "account.crypto.transfer.wizard")
        self.assertEqual(action["context"]["default_quantity_text"], "0.00050000")
        # fetching again adds no line
        statement.action_fetch()
        self.assertEqual(len(statement.line_ids), 4)

    def test_r82_place_without_source(self):
        """R82: M1's hook answers None when the place has no source."""
        statement = self.statement()
        with self.assertRaisesRegex(UserError, "importe un archivo"):
            statement.action_fetch()

    def test_multi_company(self):
        """Every model has its company and multi-company record rules: a
        statement of another company is not seen."""
        other = self.env["res.company"].create(
            {"name": "Otra Empresa Ejemplo SRL", "currency_id": self.dop.id}
        )
        self.env["account.journal"].create(
            {
                "name": "Banco Otra",
                "code": "BOT",
                "type": "bank",
                "company_id": other.id,
            }
        )
        account = self.env["account.account"].create(
            {
                "code": "1105.99",
                "name": "Criptoactivos BTC - otra",
                "account_type": "asset_current",
                "company_ids": [Command.set(other.ids)],
            }
        )
        place = self.env["account.crypto.place"].create(
            {
                "name": "Billetera Otra – BTC",
                "company_id": other.id,
                "coin_id": self.btc.id,
                "network": "bitcoin",
                "account_id": account.id,
            }
        )
        theirs = self.statement(place=place)
        self.assertEqual(theirs.company_id, other)
        mine = self.statement()
        seen = self.Statement.with_user(self.carla).search([])
        self.assertIn(mine, seen)
        self.assertNotIn(theirs, seen)
        template = self.Template.create({"name": "Otra", "company_id": other.id})
        self.assertNotIn(
            template, self.Template.with_user(self.carla).search([])
        )
        self.assertIn(self.template, self.Template.with_user(self.carla).search([]))
