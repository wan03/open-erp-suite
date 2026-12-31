# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 14 and 16 of specs/payment_crypto_treasury.md: tax
figures, reports and the accountant's file (M1)."""

import base64
import csv
import io
from ast import literal_eval

from odoo.tests import Form, tagged

from .common import CryptoLedgerCommon

HEADER = (
    "fecha_hora_utc,fecha_local,empresa,movimiento,tipo,criptoactivo,red,ubicacion,"
    "cantidad,precio,moneda_precio,fuente_precio,valor_razonable,moneda_empresa,lote,"
    "fecha_adquisicion,costo_liberado,ajuste_liberado,base_fiscal_liberada,"
    "ganancia_contable,ganancia_fiscal,dias_tenencia,plazo,comision_cantidad,"
    "comision_activo,comision_valor,contraparte,documento,asiento,"
    "referencias_externas,version_politica"
)


@tagged("post_install", "-at_install")
class TestReports(CryptoLedgerCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.p_usdt_x = cls.env["account.crypto.place"].create(
            {
                "name": "Kraken – USDT",
                "coin_id": cls.usdt.id,
                "kind": "exchange",
                "network": "tron",
                "account_id": cls.acc_usdt.id,
            }
        )

    def swap(self):
        """Test 14's manual conversion of 0.001 BTC into 55 USDT."""
        self.opening(self.p_btc_x, "0.00100000", 3050.00, "2027-01-15 14:00:00")
        wizard = (
            self.env["account.crypto.sale.wizard"]
            .with_context(default_place_id=self.p_btc_x.id)
            .create(
                {
                    "time": self.utc("2027-01-20 15:00:00"),
                    "quantity_text": "0.00100000",
                    "target": "coin",
                    "destination_id": self.p_usdt_x.id,
                    "received_text": "55.000000",
                    "price_text": "1.000000",
                    "price_currency_id": self.usd.id,
                }
            )
        )
        out, incoming = self.Movement.search(wizard.action_post()["domain"], order="id")
        return out, incoming

    def run_test_14(self, timing):
        self.make_policy(tax_gain_timing=timing)
        out, incoming = self.swap()
        self.assertEqual((out.kind, incoming.kind), ("conversion_out", "conversion_in"))
        self.assertEqual(out.move_id, incoming.move_id)
        self.assertEqual(out.fair_value, 3355.00)
        self.assertEqual(out.book_gain, 305.00)
        lot = incoming.created_lot_ids
        self.assertEqual(lot.cost, 3355.00)
        self.assertEntry(
            out.move_id,
            [
                ("1105.03", 3355.00, 0.0, None),
                ("1105.02", 0.0, 3050.00, None),
                ("4201.01", 0.0, 305.00, None),
            ],
        )
        sale = self.sale(self.p_usdt_x, "55.000000", "2027-01-25 15:00:00", net=55.00)
        self.assertEqual(sale.book_gain, 0.0)
        self.assertLedgerAgrees()
        return out, lot, sale

    def test_14_on_money(self):
        """Test 14 (R33, on_money): a swap gives no tax gain and carries the
        tax basis over; the sale for money realises it; a supplier payment
        is listed for review."""
        out, lot, sale = self.run_test_14("on_money")
        self.assertEqual(out.tax_gain, 0.0)
        self.assertFalse(out.tax_gain_empty)
        self.assertEqual(lot.tax_basis, 3050.00)
        self.assertEqual(sale.tax_gain, 305.00)
        # a supplier payment under on_money: no tax gain, listed for review
        self.receipt(self.p_usdt_b, "100.000000", 6100.00, "2027-01-26 12:00:00")
        bill = self.invoice("in_invoice", self.supplier, 20.00, "2027-02-01")
        action = bill.action_crypto_pay()
        form = Form(self.env[action["res_model"]].with_context(**action["context"]))
        form.place_id = self.p_usdt_b
        form.time = self.utc("2027-02-10 15:00:00")
        form.price_text = "1.000000"
        wizard = form.save()
        wizard.action_post()
        payment = wizard.movement_ids
        self.assertTrue(payment.tax_gain_empty)
        self.assertEqual(payment.tax_gain, 0.0)
        summary = self.env["account.crypto.tax.summary"].create(
            {"date_from": "2027-01-01", "date_to": "2027-02-28"}
        )
        data = summary._crypto_data()
        self.assertEqual(data["review"], payment)
        self.assertIn(
            "Disposiciones no convertidas en dinero – revisar con su contador",
            summary.summary_html,
        )
        self.assertIn(payment.name, summary.summary_html)
        self.assertNotIn(sale.name, str(data["review"].mapped("name")))
        html = self.env["ir.actions.report"]._render_qweb_html(
            "account_crypto_ledger.report_crypto_tax_summary", summary.ids
        )[0]
        self.assertIn(payment.name.encode(), html)

    def test_14_each_disposal(self):
        """Test 14 (R33, each_disposal): tax gains 305.00 then 0.00."""
        out, lot, sale = self.run_test_14("each_disposal")
        self.assertEqual(out.tax_gain, 305.00)
        self.assertEqual(lot.tax_basis, 3355.00)
        self.assertEqual(sale.tax_gain, 0.0)

    def january(self):
        """W1 receipt, W3, L3 at P-BTC-X, W4 and W5 (tests 4 to 6)."""
        self.make_policy()
        receipt = self.receipt(
            self.p_btc_w, "0.00200000", 6100.00, "2027-01-15 14:00:00", self.customer
        )
        price = self.price(self.btc, "53000.00", "2027-01-18 15:00:00")
        w3 = self.transfer(
            self.p_btc_w,
            self.p_btc_x,
            "0.00199000",
            "2027-01-18 15:00:00",
            fee="0.00001000",
            price=price,
        )
        l3 = self.receipt(self.p_btc_x, "0.00100000", 3172.00, "2027-01-16 12:00:00")
        w4 = self.sale(
            self.p_btc_x, "0.00200000", "2027-01-20 15:00:00", net=109.60, fee=0.40
        )
        w5 = self.sale(
            self.p_btc_x, "0.00099000", "2027-01-25 15:00:00", net=47.33, fee=0.19
        )
        self.price(self.btc, "50000.00", "2027-02-01 03:00:00")  # 31 Jan, 23:00 local
        return receipt, w3, l3, w4, w5

    def test_16_reports(self):
        """Test 16 (R75, R76, R78, R79): holdings, gains and losses, and the
        CSV export after W3, W4 and W5."""
        receipt, w3, l3, w4, w5 = self.january()
        holdings = self.env["account.crypto.holding.wizard"].create(
            {"date": "2027-01-31"}
        )
        action = holdings.action_show()
        lines = self.env[action["res_model"]].search(action["domain"])
        by_place = {line.place_id: line for line in lines}
        self.assertEqual(by_place[self.p_btc_w].quantity_text, "0.00000000")
        self.assertEqual(by_place[self.p_btc_x].quantity_text, "0.00000000")
        self.assertEqual(by_place[self.p_btc_x].price_id.price_text, "50000.00")
        # gains and losses of January (R76)
        gains_action = self.env.ref("account_crypto_ledger.account_crypto_gains_action")
        domain = literal_eval(gains_action.domain)
        [(gains, losses)] = self.env["account.crypto.lot.allocation"]._read_group(
            domain + [("date", ">=", "2027-01-01"), ("date", "<=", "2027-01-31")],
            [],
            ["gain_amount:sum", "loss_amount:sum"],
        )
        self.assertAlmostEqual(gains, 586.21, places=2)
        self.assertAlmostEqual(losses, 253.15, places=2)
        # the accountant's file (R79)
        export = self.env["account.crypto.export"].create(
            {"date_from": "2027-01-01", "date_to": "2027-01-31"}
        )
        export.action_export()
        self.assertEqual(
            export.file_name,
            f"criptoactivos_{self.company.id}_2027-01-01_2027-01-31.csv",
        )
        content = base64.b64decode(export.file_data)
        self.assertTrue(content.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))
        self.assertEqual(",".join(rows[0]), HEADER)
        records = [dict(zip(rows[0], row, strict=True)) for row in rows[1:]]
        setup = {receipt.name, l3.name}
        listed = [r for r in records if r["movimiento"] not in setup]
        fee, out, incoming = w3
        self.assertEqual(
            [r["movimiento"] for r in listed],
            [fee.name, out.name, incoming.name, w4.name, w4.name, w5.name],
        )
        fee_row = listed[0]
        self.assertEqual(fee_row["lote"], receipt.created_lot_ids.name)
        self.assertEqual(fee_row["cantidad"], "-0.00001000")
        self.assertEqual(fee_row["costo_liberado"], "30.50")
        self.assertEqual(fee_row["ganancia_contable"], "1.83")
        self.assertEqual(fee_row["dias_tenencia"], "3")
        self.assertEqual(fee_row["plazo"], "corto")
        self.assertEqual(fee_row["tipo"], "Comisión de red")
        self.assertEqual(fee_row["fuente_precio"], "Manual")
        self.assertEqual(fee_row["fecha_hora_utc"], "2027-01-18T15:00:00Z")
        self.assertEqual(fee_row["fecha_local"], "2027-01-18")
        self.assertEqual(listed[1]["ganancia_contable"], "")
        self.assertEqual(listed[2]["ganancia_contable"], "")
        self.assertEqual(listed[2]["cantidad"], "0.00199000")
        self.assertEqual(
            [(r["lote"], r["cantidad"], r["ganancia_contable"]) for r in listed[3:5]],
            [
                (incoming.created_lot_ids.name, "-0.00199000", "582.67"),
                (l3.created_lot_ids.name, "-0.00001000", "1.71"),
            ],
        )
        self.assertEqual(
            [r["costo_liberado"] for r in listed[3:5]], ["6069.50", "31.72"]
        )
        self.assertEqual(listed[3]["comision_valor"], "24.40")
        self.assertEqual(listed[3]["comision_activo"], "USD")
        self.assertEqual(listed[4]["comision_valor"], "")
        self.assertEqual(listed[5]["ganancia_contable"], "-253.15")
        self.assertTrue(all(r["moneda_empresa"] == "DOP" for r in records))
        self.assertTrue(all(r["empresa"] == "Tienda Ejemplo SRL" for r in records))
        self.assertTrue(all(r["movimiento"].startswith("CRM/2027/") for r in records))
        self.assertTrue(
            all(r["lote"].startswith("LOT/2027/") for r in records if r["lote"])
        )
        self.assertLedgerAgrees()
