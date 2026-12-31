# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R82: importing a source's file with a column template. Files come from
outside, so the tests feed malformed rows, the same file twice, times in
other zones and quantities with more decimals than the coin has."""

import base64

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CSV_HEADER, CSV_TEST_38, CryptoReconcileCommon


@tagged("post_install", "-at_install")
class TestImport(CryptoReconcileCommon):
    def test_38_import_and_match(self):
        """Test 38 (R82, R83): three rows give one line each, matched,
        suggested and with a different quantity; importing the same file
        again adds no line."""
        mov_a = self.movement(
            self.p_btc_w, "0.00200000", "2027-01-15 14:00:00", {"payment": "PAGO-0001"}
        )
        mov_b = self.movement(self.p_btc_w, "0.00100000", "2027-01-17 20:00:00")
        mov_c = self.movement(
            self.p_btc_w, "0.00050000", "2027-01-20 12:00:00", {"payment": "PAGO-0003"}
        )
        statement = self.statement()
        report = self.import_csv(statement, CSV_TEST_38)
        self.assertEqual(report["created"], 3)
        self.assertEqual(report["duplicates"], 0)
        self.assertFalse(report["errors"])
        row_a = self.line(statement, "PAGO-0001")
        row_b = self.line(statement, "")
        row_c = self.line(statement, "PAGO-0003")
        # local time of America/Santo_Domingo (UTC-4) stored in UTC
        self.assertEqual(row_a.time, self.utc("2027-01-15 14:00:00"))
        self.assertEqual(row_b.time, self.utc("2027-01-16 14:00:00"))
        self.assertEqual(row_a.kind, "receipt")
        self.assertEqual(row_a.coin_id, self.btc)
        self.assertEqual(row_a.quantity_atomic, "200000")
        self.assertEqual(row_c.quantity_atomic, "50001")
        self.assertEqual(row_a.raw["Referencia"], "PAGO-0001")
        self.assertEqual(
            (row_a.match_state, row_a.movement_id), ("matched", mov_a)
        )
        self.assertEqual(
            (row_b.match_state, row_b.movement_id), ("suggested", mov_b)
        )
        self.assertEqual(
            (row_c.match_state, row_c.movement_id), ("quantity_differs", mov_c)
        )
        again = self.import_csv(statement, CSV_TEST_38)
        self.assertEqual(again["created"], 0)
        self.assertEqual(again["duplicates"], 3)
        self.assertEqual(len(statement.line_ids), 3)
        # the import message is kept on the statement
        self.assertIn("3", statement.message_ids[0].body)

    def test_r82_malformed_rows(self):
        """R82: each malformed row is refused with its row number and the
        reason, the good rows are imported, and nothing is guessed: a dot
        under a comma decimal mark, a quantity with more decimals than BTC
        has, an unknown kind or asset, a date that does not follow the
        format, a missing amount and a short row."""
        statement = self.statement()
        text = CSV_HEADER + (
            "OK-1;15/01/2027 10:00;BTC;0,00100000;0;Cobro;\n"  # row 2
            "BAD-1;32/01/2027 10:00;BTC;0,00100000;0;Cobro;\n"  # bad date
            "BAD-2;15/01/2027 10:00;BTC;0.00100000;0;Cobro;\n"  # dot
            "BAD-3;15/01/2027 10:00;BTC;0,000000001;0;Cobro;\n"  # 9 decimals
            "BAD-4;15/01/2027 10:00;BTC;0,00100000;0;Regalo;\n"  # unknown kind
            "BAD-5;15/01/2027 10:00;ABC;0,00100000;0;Cobro;\n"  # unknown asset
            "BAD-6;15/01/2027 10:00;BTC;;0;Cobro;\n"  # no amount
            "BAD-7;15/01/2027 10:00\n"  # short row
            "BAD-8;15/01/2027 10:00;BTC;1,5e-3;0;Cobro;\n"  # exponent
            "BAD-9;15/01/2027 10:00;BTC;0,001;0,000000001;Cobro;\n"  # fee decimals
        )
        report = self.import_csv(statement, text)
        self.assertEqual(report["created"], 1)
        self.assertEqual(statement.line_ids.reference, "OK-1")
        rows = dict(report["errors"])
        self.assertEqual(sorted(rows), [3, 4, 5, 6, 7, 8, 9, 10, 11])
        self.assertIn("32/01/2027 10:00", rows[3])
        self.assertIn("0.00100000", rows[4])
        self.assertIn("0,000000001", rows[5])
        self.assertIn("Regalo", rows[6])
        self.assertIn("ABC", rows[7])
        self.assertIn("Cantidad", rows[8])
        self.assertIn("1,5e-3", rows[10])
        self.assertIn("0,000000001", rows[11])
        # the message on the statement lists each refused row
        body = statement.message_ids[0].body
        self.assertIn("Fila 3", body)
        self.assertIn("Fila 11", body)
        # a corrected file brings the missing rows without repeating OK-1
        fixed = CSV_HEADER + (
            "OK-1;15/01/2027 10:00;BTC;0,00100000;0;Cobro;\n"
            "BAD-1;31/01/2027 10:00;BTC;0,00100000;0;Cobro;\n"
        )
        report = self.import_csv(statement, fixed)
        self.assertEqual((report["created"], report["duplicates"]), (1, 1))

    def test_r82_missing_column(self):
        """R82: a file without a column the template names is refused as a
        whole."""
        statement = self.statement()
        text = (
            "Referencia;Fecha;Moneda;Comision;Tipo;Orden\n"
            "X;15/01/2027 10:00;BTC;0;Cobro;\n"
        )
        with self.assertRaisesRegex(UserError, "Cantidad"):
            self.import_csv(statement, text)
        self.assertFalse(statement.line_ids)

    def test_r82_time_zones(self):
        """R82: times are read in the template's time zone and stored in UTC;
        a time that carries its own offset keeps it; a local time that does
        not exist (daylight-saving change) is refused, not shifted."""
        statement = self.statement(date_to="2027-03-31 23:59:59")
        tokyo = self.template.copy(
            {"name": "Tokio", "tz": "Asia/Tokyo", "date_format": "%d/%m/%Y %H:%M"}
        )
        report = self.import_csv(
            statement, CSV_HEADER + "TZ-1;15/01/2027 23:00;BTC;0,001;0;Cobro;\n", tokyo
        )
        self.assertEqual(report["created"], 1)
        self.assertEqual(
            self.line(statement, "TZ-1").time, self.utc("2027-01-15 14:00:00")
        )
        offset = self.template.copy(
            {
                "name": "Con desfase",
                "tz": "Asia/Tokyo",
                "date_format": "%Y-%m-%dT%H:%M:%S%z",
            }
        )
        self.import_csv(
            statement,
            CSV_HEADER + "TZ-2;2027-01-15T10:00:00-0400;BTC;0,001;0;Cobro;\n",
            offset,
        )
        self.assertEqual(
            self.line(statement, "TZ-2").time, self.utc("2027-01-15 14:00:00")
        )
        new_york = self.template.copy({"name": "Nueva York", "tz": "America/New_York"})
        report = self.import_csv(
            statement,
            CSV_HEADER
            + "TZ-3;14/03/2027 02:30;BTC;0,001;0;Cobro;\n"
            + "TZ-4;14/03/2027 03:30;BTC;0,001;0;Cobro;\n",
            new_york,
        )
        self.assertEqual(report["created"], 1)
        self.assertEqual([row for row, __ in report["errors"]], [2])
        self.assertIn("14/03/2027 02:30", report["errors"][0][1])
        # 03:30 EDT (UTC-4) on the day the clocks change
        self.assertEqual(
            self.line(statement, "TZ-4").time, self.utc("2027-03-14 07:30:00")
        )

    def test_r82_same_file_twice_without_references(self):
        """R82: rows without a reference are recognised too: the same file
        twice adds nothing, two equal rows in one file are both kept, and a
        third equal row added later is the only one imported."""
        statement = self.statement()
        rows = ";20/01/2027 09:00;BTC;-0,00001000;0;Comision;\n"
        report = self.import_csv(statement, CSV_HEADER + rows * 2)
        self.assertEqual(report["created"], 2)
        report = self.import_csv(statement, CSV_HEADER + rows * 2)
        self.assertEqual((report["created"], report["duplicates"]), (0, 2))
        report = self.import_csv(statement, CSV_HEADER + rows * 3)
        self.assertEqual((report["created"], report["duplicates"]), (1, 2))
        self.assertEqual(len(statement.line_ids), 3)

    def test_r82_reference_already_imported_for_the_place(self):
        """R82: a reference already imported for the same place is skipped,
        also in another statement and inside one file; another place takes
        it."""
        first = self.statement()
        row = "REF-1;15/01/2027 10:00;BTC;0,001;0;Cobro;\n"
        self.import_csv(first, CSV_HEADER + row + row)
        self.assertEqual(len(first.line_ids), 1)
        second = self.statement(date_from="2027-01-10 00:00:00")
        report = self.import_csv(second, CSV_HEADER + row)
        self.assertEqual((report["created"], report["duplicates"]), (0, 1))
        exchange = self.statement(place=self.p_btc_x)
        report = self.import_csv(exchange, CSV_HEADER + row)
        self.assertEqual(report["created"], 1)

    def test_r82_other_assets_money_and_period(self):
        """R82, R83: a money row is kept as money and not matched; a row of
        another crypto asset and a row outside the period are skipped and
        counted."""
        statement = self.statement(place=self.p_btc_x)
        text = CSV_HEADER + (
            "M-1;20/01/2027 10:00;USD;109,60;0,40;Operacion;ORD-1\n"
            "M-2;21/01/2027 10:00;USD;-9,60;0;Retiro;\n"
            "X-1;20/01/2027 10:00;XMR;0,5;0;Deposito;\n"
            "P-1;15/02/2027 10:00;BTC;0,001;0;Deposito;\n"
        )
        report = self.import_csv(statement, text)
        self.assertEqual(report["created"], 2)
        self.assertEqual(report["other_assets"], 1)
        self.assertEqual(report["outside"], 1)
        money = statement.line_ids
        self.assertTrue(all(money.mapped("is_money")))
        self.assertEqual(money.asset_currency_id, self.usd)
        self.assertFalse(money.filtered("match_state"))
        self.assertFalse(money.movement_id)
        self.assertEqual(statement.money_ids.currency_id, self.usd)
        self.assertAlmostEqual(statement.money_ids.lines_total, 100.00)

    def test_r82_import_wizard(self):
        """R82: "Importar archivo" with a template; the template is
        remembered on the statement for the next import."""
        statement = self.statement()
        wizard = (
            self.env["account.crypto.statement.import.wizard"]
            .with_context(active_id=statement.id, active_model=statement._name)
            .create(
                {
                    "template_id": self.template.id,
                    "data_file": base64.b64encode(CSV_TEST_38.encode()),
                    "filename": "extracto.csv",
                }
            )
        )
        self.assertEqual(wizard.statement_id, statement)
        action = wizard.action_import()
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(len(statement.line_ids), 3)
        self.assertEqual(statement.template_id, self.template)
        again = (
            self.env["account.crypto.statement.import.wizard"]
            .with_context(active_id=statement.id, active_model=statement._name)
            .new({})
        )
        self.assertEqual(again.template_id, self.template)

    def test_r82_reconciled_statement_is_closed(self):
        """R86: nothing is imported into a statement already reconciled."""
        statement = self.statement()
        statement.action_done()
        self.assertEqual(statement.state, "done")
        with self.assertRaises(UserError):
            self.import_csv(statement, CSV_TEST_38)
