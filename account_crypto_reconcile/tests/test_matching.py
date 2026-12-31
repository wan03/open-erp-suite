# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R83: matching statement lines with movements, and what it must never
do: change a posted movement or entry by itself."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import CSV_HEADER, CSV_TEST_38, CryptoReconcileCommon


@tagged("post_install", "-at_install")
class TestMatching(CryptoReconcileCommon):
    def test_r83_fills_of_one_order_as_a_group(self):
        """R83: the fills of one exchange order are matched as a group, the
        sum of the lines with that order reference against the movement."""
        self.opening(self.p_btc_x, "0.01000000", 6000.00, "2027-01-02 12:00:00")
        sold = self.disposal(
            self.p_btc_x, "0.00150000", "2027-01-20 15:00:00", {"order": "ORD-1"}
        )
        other = self.disposal(
            self.p_btc_x, "0.00100000", "2027-01-21 15:00:00", {"order": "ORD-2"}
        )
        statement = self.statement(place=self.p_btc_x)
        self.import_csv(
            statement,
            CSV_HEADER
            + "F-1;20/01/2027 11:00;BTC;-0,00100000;0;Operacion;ORD-1\n"
            + "F-2;20/01/2027 11:00;BTC;-0,00050000;0;Operacion;ORD-1\n"
            + "F-3;21/01/2027 11:00;BTC;-0,00060000;0;Operacion;ORD-2\n"
            + "F-4;21/01/2027 11:00;BTC;-0,00030000;0;Operacion;ORD-2\n",
        )
        group = self.line(statement, "F-1") | self.line(statement, "F-2")
        self.assertEqual(set(group.mapped("match_state")), {"matched"})
        self.assertEqual(group.movement_id, sold)
        short = self.line(statement, "F-3") | self.line(statement, "F-4")
        self.assertEqual(set(short.mapped("match_state")), {"quantity_differs"})
        self.assertEqual(short.movement_id, other)

    def test_r83_reference_in_two_movements(self):
        """R83 and the issue: a row whose reference is on two movements is
        not matched by itself; it is suggested, with the movement of equal
        quantity proposed when there is exactly one, and a person decides."""
        one = self.movement(
            self.p_btc_w, "0.00100000", "2027-01-10 12:00:00", {"txid": "DUP-1"}
        )
        two = self.movement(
            self.p_btc_w, "0.00200000", "2027-01-11 12:00:00", {"txid": "DUP-1"}
        )
        three = self.movement(
            self.p_btc_w, "0.00400000", "2027-01-12 12:00:00", {"txid": "DUP-2"}
        )
        four = self.movement(
            self.p_btc_w, "0.00400000", "2027-01-13 12:00:00", {"payment": "DUP-2"}
        )
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER
            + "DUP-1;11/01/2027 08:00;BTC;0,002;0;Cobro;\n"
            + "DUP-2;12/01/2027 08:00;BTC;0,004;0;Cobro;\n",
        )
        dup_1 = self.line(statement, "DUP-1")
        self.assertEqual(dup_1.match_state, "suggested")
        self.assertEqual(dup_1.candidate_movement_ids, one | two)
        self.assertEqual(dup_1.movement_id, two)
        dup_1.action_confirm()
        self.assertEqual((dup_1.match_state, dup_1.match_by), ("matched", "person"))
        dup_2 = self.line(statement, "DUP-2")
        self.assertEqual(dup_2.match_state, "suggested")
        self.assertEqual(dup_2.candidate_movement_ids, three | four)
        self.assertFalse(dup_2.movement_id)
        with self.assertRaisesRegex(UserError, "movimiento"):
            dup_2.action_confirm()
        with self.assertRaises(ValidationError):
            # the choice is one of the candidates
            dup_2.movement_id = one
        dup_2.movement_id = four
        dup_2.action_confirm()
        self.assertEqual(dup_2.match_state, "matched")

    def test_r83_amount_and_time(self):
        """R83: one and only one unmatched movement with the same signed
        quantity within 48 hours is suggested; two make no suggestion; 48
        hours and one second is too far."""
        self.movement(self.p_btc_w, "0.00300000", "2027-01-12 14:00:00")
        self.movement(self.p_btc_w, "0.00300000", "2027-01-13 14:00:00")
        edge = self.movement(self.p_btc_w, "0.00400000", "2027-01-17 14:00:00")
        self.movement(self.p_btc_w, "0.00500000", "2027-01-24 14:00:01")
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER
            + ";12/01/2027 10:00;BTC;0,003;0;Cobro;\n"  # two candidates
            + ";15/01/2027 10:00;BTC;0,004;0;Cobro;\n"  # exactly 48 hours
            + ";22/01/2027 10:00;BTC;0,005;0;Cobro;\n"  # 48 h and 1 s
            + ";15/01/2027 10:00;BTC;-0,004;0;Retiro;\n",  # opposite sign
        )
        self.assertEqual(
            self.line(statement, quantity_atomic=300000).match_state,
            "missing_in_books",
        )
        at_edge = self.line(statement, quantity_atomic=400000)
        self.assertEqual(
            (at_edge.match_state, at_edge.movement_id), ("suggested", edge)
        )
        self.assertEqual(at_edge.match_by, "amount_time")
        self.assertEqual(
            self.line(statement, quantity_atomic=500000).match_state,
            "missing_in_books",
        )
        self.assertEqual(
            self.line(statement, quantity_atomic=-400000).match_state,
            "missing_in_books",
        )

    def test_r83_rejected_suggestion_stays_rejected(self):
        """R85: "Rechazar" sends the line to "Falta en libros" and matching
        again does not suggest the same movement; the movement is listed in
        "Falta en la fuente"."""
        movement = self.movement(self.p_btc_w, "0.00100000", "2027-01-17 20:00:00")
        statement = self.statement()
        self.import_csv(statement, CSV_TEST_38)
        row_b = self.line(statement, "")
        self.assertEqual(row_b.movement_id, movement)
        row_b.action_reject()
        self.assertEqual(row_b.match_state, "missing_in_books")
        self.assertFalse(row_b.movement_id)
        statement.action_match()
        self.assertEqual(row_b.match_state, "missing_in_books")
        self.assertIn(movement, statement.gap_ids.movement_id)

    def test_r83_cancelled_movement_is_not_matched(self):
        """R83: only posted movements are matched."""
        movement = self.movement(
            self.p_btc_w, "0.00200000", "2027-01-15 14:00:00", {"payment": "PAGO-0001"}
        )
        movement.action_cancel()
        statement = self.statement()
        self.import_csv(statement, CSV_TEST_38)
        self.assertEqual(
            self.line(statement, "PAGO-0001").match_state, "missing_in_books"
        )

    def test_r83_missing_in_the_source(self):
        """R83: movements of the place in the period that no line matched are
        listed in "Falta en la fuente"; movements outside the period or of
        another place are not."""
        matched = self.movement(
            self.p_btc_w, "0.00200000", "2027-01-15 14:00:00", {"payment": "PAGO-0001"}
        )
        alone = self.movement(self.p_btc_w, "0.00700000", "2027-01-25 14:00:00")
        self.movement(self.p_btc_w, "0.00800000", "2027-02-02 14:00:00")
        self.movement(self.p_btc_x, "0.00900000", "2027-01-25 14:00:00")
        statement = self.statement()
        self.import_csv(statement, CSV_TEST_38)
        self.assertEqual(statement.gap_ids.movement_id, alone)
        self.assertNotIn(matched, statement.gap_ids.movement_id)

    def test_r87_wallet_line_matches_the_same_movement(self):
        """R83, R87: the wallet line whose hash is the txid of a matched
        receipt is matched to the same movement."""
        movement = self.movement(
            self.p_btc_w,
            "0.00100000",
            "2027-01-15 14:00:00",
            {"invoice": "INV-1", "payment": "PAY-1", "txid": "HASH-1"},
        )
        statement = self.statement()
        self.import_csv(
            statement,
            CSV_HEADER
            + "PAY-1;15/01/2027 10:00;BTC;0,001;0;Cobro;\n"
            + "HASH-1;15/01/2027 10:05;BTC;0,001;0;Deposito;\n",
        )
        lines = statement.line_ids
        self.assertEqual(set(lines.mapped("match_state")), {"matched"})
        self.assertEqual(lines.movement_id, movement)
        self.assertFalse(statement.gap_ids)

    def test_reconciling_changes_no_movement_or_entry(self):
        """The issue: importing, matching, confirming, rejecting, explaining
        and closing a statement change no posted movement and no journal
        entry; only the movement's reconciliation state is set."""
        movements = (
            self.movement(
                self.p_btc_w,
                "0.00200000",
                "2027-01-15 14:00:00",
                {"payment": "PAGO-0001"},
            )
            | self.movement(self.p_btc_w, "0.00100000", "2027-01-17 20:00:00")
            | self.movement(
                self.p_btc_w,
                "0.00050000",
                "2027-01-20 12:00:00",
                {"payment": "PAGO-0003"},
            )
        )
        before = self.snapshot(movements)
        statement = self.statement()
        self.import_csv(statement, CSV_TEST_38)
        self.line(statement, "").action_reject()
        statement.action_match()
        self.line(statement, "")._crypto_explain("Cobro de prueba")
        self.line(statement, "PAGO-0003")._crypto_explain("Redondeo de prueba")
        statement.gap_ids.write({"note": "Revisado"})
        statement.action_done()
        self.assertEqual(self.snapshot(movements), before)
        self.assertEqual(
            movements.filtered(lambda m: m.reconcile_state == "reconciled"),
            movements[0],
        )
