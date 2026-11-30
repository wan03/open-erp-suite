import hashlib
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from . import fixtures
from .common import ReceiverCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestBill(ReceiverCommon):
    """Acceptance tests 13-22: draft bills from received e-CF."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.goods_product = cls.env.ref(
            "l10n_do_ecf_receiver.product_goods_received", raise_if_not_found=False
        )

    def open_codes(self, record):
        return set(record.reason_ids.filtered("is_open").mapped("code"))

    def product_lines(self, bill):
        return bill.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )

    def test_13_bill_from_f31(self):
        """R33-R38, R51: one draft bill with the document's data and XML."""
        data = self.signed()
        record = self.bill_of(data)
        bill = record.bill_id
        self.assertEqual(record.bill_state, "created")
        self.assertEqual(bill.state, "draft")
        self.assertEqual(bill.move_type, "in_invoice")
        self.assertEqual(bill.journal_id, self.bills_journal)
        self.assertEqual(bill.partner_id, self.supplier)
        self.assertEqual(bill.ref, fixtures.F31_ENCF)
        self.assertEqual(str(bill.invoice_date), "2026-11-10")
        self.assertEqual(bill.currency_id.name, "DOP")
        line1, line2 = self.product_lines(bill).sorted("sequence")
        self.assertEqual(line1.name, "Resma de papel")
        self.assertEqual(line1.quantity, 10)
        self.assertAlmostEqual(line1.price_unit, 250.0)
        self.assertEqual(line1.tax_ids, self.tax_18_purch)
        self.assertEqual(line2.name, "Mantenimiento")
        self.assertEqual(line2.quantity, 1)
        self.assertAlmostEqual(line2.price_unit, 1000.0)
        self.assertEqual(line2.tax_ids, self.tax_0_purch)
        # R66: the goods line gets the goods product, which changes nothing
        # else; the services line has no product.
        self.assertEqual(line1.product_id, self.goods_product)
        self.assertEqual(line1.account_id, self.bills_journal.default_account_id)
        self.assertFalse(line2.product_id)
        self.assertEqual(line2.account_id, self.bills_journal.default_account_id)
        # R65: what the 606 reads.
        self.assertEqual(bill.l10n_do_dgii_fiscal_number, fixtures.F31_ENCF)
        self.assertEqual(bill.l10n_do_dgii_expense_type, "02")
        self.assertAlmostEqual(bill.amount_untaxed, 3500.0)
        self.assertAlmostEqual(bill.amount_tax, 450.0)
        self.assertAlmostEqual(bill.amount_total, 3950.0)
        self.assertFalse(bill.l10n_do_ecf_rcv_needs_review)
        self.assertFalse(bill.l10n_latam_document_type_id)
        self.assertFalse(bill.l10n_latam_use_documents)
        attachment = bill.message_main_attachment_id
        self.assertEqual(attachment.name, "131000029E310000000101.xml")
        self.assertEqual(attachment.mimetype, "application/xml")
        self.assertEqual(
            hashlib.sha256(self.attachment_bytes(attachment)).hexdigest(),
            hashlib.sha256(data).hexdigest(),
        )
        moves = self.env["account.move"].search_count([])
        self.run_cron()
        record.action_create_bill()
        self.assertEqual(self.env["account.move"].search_count([]), moves)

    def test_13b_606_fields(self):
        """R65: the fiscal number is the e-NCF and cannot be changed; the
        expense type falls back to the company's default for received e-CF
        while the bill is a draft, and the user may change it."""
        self.company.l10n_do_ecf_rcv_expense_type = "07"
        bill = self.bill_of(self.signed()).bill_id
        self.assertEqual(bill.l10n_do_dgii_expense_type, "07")
        with self.assertRaises(UserError):
            bill.l10n_do_dgii_fiscal_number = "E310000000999"
        self.assertEqual(bill.l10n_do_dgii_fiscal_number, fixtures.F31_ENCF)
        view = bill.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertRegex(
            view,
            r'name="l10n_do_dgii_fiscal_number"[^>]*'
            r'readonly="[^"]*l10n_do_ecf_rcv_received_id',
        )
        # The fallback is part of the computation: it holds when lines change.
        bill.invoice_line_ids[0].price_unit = 260.0
        self.assertEqual(bill.l10n_do_dgii_expense_type, "07")
        # A product with an expense type takes part in the computation.
        self.goods_product.product_tmpl_id.l10n_do_dgii_expense_type = "09"
        bill.invoice_line_ids[0].product_id = self.goods_product
        bill.invoice_line_ids[0].price_unit = 270.0
        self.assertEqual(bill.l10n_do_dgii_expense_type, "09")
        bill.l10n_do_dgii_expense_type = "05"
        self.assertEqual(bill.l10n_do_dgii_expense_type, "05")

    def test_14a_supplier_formatted_vat(self):
        """R35: the vat is compared on its digits."""
        self.supplier.vat = "131-00002-9"
        self.assertEqual(self.bill_of(self.signed()).bill_id.partner_id, self.supplier)

    def test_14b_supplier_not_found(self):
        """R35: no name matching; the supplier is created on request."""
        self.supplier.vat = False
        self.env["res.partner"].create(
            {"name": "Suministros Ficticios SRL", "is_company": True}
        )
        record = self.bill_of(self.signed())
        bill = record.bill_id
        self.assertFalse(bill.partner_id)
        self.assertIn("supplier_not_found", self.open_codes(record))
        self.assertTrue(bill.l10n_do_ecf_rcv_needs_review)
        bill.action_l10n_do_ecf_rcv_create_supplier()
        self.assertEqual(bill.partner_id.vat, fixtures.SUPPLIER_RNC)
        self.assertEqual(bill.partner_id.country_id.code, "DO")
        self.assertEqual(bill.partner_id.street, "Calle Ficticia 2, Santo Domingo")
        self.assertEqual(bill.partner_id.email, "ventas@suministros-ficticios.example")
        self.assertNotIn("supplier_not_found", self.open_codes(record))
        self.assertFalse(bill.l10n_do_ecf_rcv_needs_review)

    def test_14c_supplier_ambiguous(self):
        """R35: two commercial entities with the RNC; a contact does not count."""
        self.env["res.partner"].create(
            {"name": "Contacto", "parent_id": self.supplier.id, "vat": "131000029"}
        )
        record = self.bill_of(self.signed())
        self.assertEqual(record.bill_id.partner_id, self.supplier)
        other = self.env["res.partner"].create(
            {"name": "Homónimo Ficticio SRL", "is_company": True, "vat": "131000029"}
        )
        values = fixtures.f31()
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000102"
        record = self.bill_of(self.signed(values))
        self.assertFalse(record.bill_id.partner_id)
        reason = record.reason_ids.filtered(lambda r: r.code == "supplier_ambiguous")
        self.assertTrue(reason)
        self.assertIn(self.supplier.name, reason.message)
        self.assertIn(other.name, reason.message)

    def test_15a_services(self):
        """R36: the most specific row wins."""
        values = fixtures.f31()
        values["DetallesItems"]["Item"][0]["IndicadorBienoServicio"] = "2"
        bill = self.bill_of(self.signed(values)).bill_id
        self.assertEqual(
            self.product_lines(bill).sorted("sequence")[0].tax_ids,
            self.tax_18_purch_serv,
        )

    def test_15b_unmapped_indicator(self):
        """R36, R48: ITBIS 0 % has no default row; once mapped and set on the
        line, saving the bill closes the reason."""
        values = fixtures.f31()
        values["DetallesItems"]["Item"][0]["IndicadorFacturacion"] = "3"
        values["Encabezado"]["Totales"] = {
            "MontoGravadoTotal": "2500.00",
            "MontoGravadoI3": "2500.00",
            "MontoExento": "1000.00",
            "ITBIS3": "0",
            "TotalITBIS": "0.00",
            "TotalITBIS3": "0.00",
            "MontoTotal": "3500.00",
        }
        record = self.bill_of(self.signed(values))
        bill = record.bill_id
        line = self.product_lines(bill).sorted("sequence")[0]
        self.assertFalse(line.tax_ids)
        reason = record.reason_ids.filtered(lambda r: r.code == "tax_unmapped")
        self.assertIn("line 1, ITBIS 0 %", reason.message)
        zero = self.env["account.tax"].create(
            {
                "name": "0% ITBIS Compras (prueba)",
                "amount": 0,
                "type_tax_use": "purchase",
                "company_id": self.company.id,
                # R45: its lines count as MontoGravadoI3.
                "l10n_do_ecf_billing_indicator": "3",
            }
        )
        self.env["l10n_do_ecf.received.tax_map"].create(
            {"company_id": self.company.id, "indicator": "3", "tax_id": zero.id}
        )
        bill.write(
            {
                "invoice_line_ids": [
                    Command.update(line.id, {"tax_ids": [Command.set(zero.ids)]})
                ]
            }
        )
        self.assertFalse(reason.is_open)
        self.assertTrue(reason.closed_at)
        self.assertFalse(bill.l10n_do_ecf_rcv_needs_review)

    def test_15c_price_includes_itbis(self):
        """R39: prices with ITBIS are divided by (1 + rate)."""
        values = fixtures.f31()
        values["Encabezado"]["IdDoc"]["IndicadorMontoGravado"] = "1"
        values["DetallesItems"]["Item"][0].update(
            {"PrecioUnitarioItem": "295.00", "MontoItem": "2950.00"}
        )
        record = self.bill_of(self.signed(values))
        bill = record.bill_id
        line = self.product_lines(bill).sorted("sequence")[0]
        self.assertAlmostEqual(line.price_unit, 250.0)
        self.assertEqual(line.tax_ids, self.tax_18_purch)
        self.assertAlmostEqual(bill.amount_total, 3950.0)
        self.assertNotIn("totals_mismatch", self.open_codes(record))

    def _usd(self, code="USD"):
        values = fixtures.f31()
        values["Encabezado"]["Totales"] = {
            "MontoGravadoTotal": "6050.00",
            "MontoGravadoI1": "6050.00",
            "ITBIS1": "18",
            "TotalITBIS": "1089.00",
            "TotalITBIS1": "1089.00",
            "MontoTotal": "7139.00",
        }
        values["Encabezado"]["OtraMoneda"] = {
            "TipoMoneda": code,
            "TipoCambio": "60.5000",
            "MontoGravadoTotalOtraMoneda": "100.00",
            "MontoGravado1OtraMoneda": "100.00",
            "TotalITBISOtraMoneda": "18.00",
            "TotalITBIS1OtraMoneda": "18.00",
            "MontoTotalOtraMoneda": "118.00",
        }
        values["DetallesItems"]["Item"] = [
            fixtures.item(
                1,
                "1",
                "Resma de papel",
                "1",
                "1",
                "6050.00",
                "6050.00",
                OtraMonedaDetalle={
                    "PrecioOtraMoneda": "100.00",
                    "MontoItemOtraMoneda": "100.00",
                },
            )
        ]
        return values

    def test_16_foreign_currency(self):
        """R37: OtraMoneda gives the bill's currency and rate."""
        bill = self.bill_of(self.signed(self._usd())).bill_id
        self.assertEqual(bill.currency_id.name, "USD")
        self.assertAlmostEqual(self.product_lines(bill).price_unit, 100.0)
        self.assertAlmostEqual(bill.amount_total, 118.0)
        self.assertAlmostEqual(bill.invoice_currency_rate, 1 / 60.5)
        self.assertAlmostEqual(abs(bill.amount_total_signed), 7139.0)
        self.assertFalse(bill.l10n_do_ecf_rcv_needs_review)

    def test_16b_dgii_currency_codes(self):
        """R37: CHY is CNY; an inactive currency keeps the bill in DOP."""
        self.env.ref("base.CNY").active = True
        values = self._usd("CHY")
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000102"
        bill = self.bill_of(self.signed(values)).bill_id
        self.assertEqual(bill.currency_id.name, "CNY")
        self.env.ref("base.HTG").active = False
        values = self._usd("HTG")
        values["Encabezado"]["IdDoc"]["eNCF"] = "E310000000103"
        record = self.bill_of(self.signed(values))
        self.assertEqual(record.bill_id.currency_id.name, "DOP")
        self.assertAlmostEqual(record.bill_id.amount_total, 7139.0)
        self.assertIn("currency_unknown", self.open_codes(record))

    def test_17_discounts(self):
        """R38, R43: a line discount and a global discount."""
        values = fixtures.f31()
        values["DetallesItems"]["Item"] = [
            fixtures.item(
                1,
                "1",
                "Resma de papel",
                "1",
                "10",
                "100.00",
                "900.00",
                DescuentoMonto="100.00",
            )
        ]
        values["DescuentosORecargos"] = {
            "DescuentoORecargo": [
                {
                    "NumeroLinea": "1",
                    "TipoAjuste": "D",
                    "DescripcionDescuentooRecargo": "Descuento por volumen",
                    "TipoValor": "$",
                    "MontoDescuentooRecargo": "50.00",
                    "IndicadorFacturacionDescuentooRecargo": "1",
                }
            ]
        }
        values["Encabezado"]["Totales"] = {
            "MontoGravadoTotal": "850.00",
            "MontoGravadoI1": "850.00",
            "ITBIS1": "18",
            "TotalITBIS": "153.00",
            "TotalITBIS1": "153.00",
            "MontoTotal": "1003.00",
        }
        record = self.bill_of(self.signed(values))
        bill = record.bill_id
        lines = self.product_lines(bill).sorted("sequence")
        self.assertAlmostEqual(lines[0].discount, 10.0)
        self.assertAlmostEqual(lines[0].price_subtotal, 900.0)
        self.assertEqual(lines[1].name, "Descuento por volumen")
        self.assertAlmostEqual(lines[1].price_unit, -50.0)
        self.assertEqual(lines[1].tax_ids, self.tax_18_purch)
        self.assertAlmostEqual(bill.amount_total, 1003.0)
        self.assertNotIn("totals_mismatch", self.open_codes(record))

    def _discount_document(self, items, adjustments, totals, included=False):
        values = fixtures.f31()
        values["Encabezado"]["IdDoc"]["IndicadorMontoGravado"] = (
            "1" if included else "0"
        )
        values["DetallesItems"]["Item"] = items
        values["DescuentosORecargos"] = {"DescuentoORecargo": adjustments}
        values["Encabezado"]["Totales"] = totals
        return values

    @staticmethod
    def _adjustment(number, kind, amount, indicator, label=None):
        values = {
            "NumeroLinea": str(number),
            "TipoAjuste": kind,
            "TipoValor": "$",
            "MontoDescuentooRecargo": amount,
            "IndicadorFacturacionDescuentooRecargo": indicator,
        }
        if label:
            values["DescripcionDescuentooRecargo"] = label
        return values

    def adjustment_lines(self, bill):
        return self.product_lines(bill).filtered(
            lambda line: (line.l10n_do_ecf_rcv_line_key or "").startswith("adjustment:")
        )

    def test_17b_global_discount_goods_and_services(self):
        """R43, R66 (test 17b): a global discount on indicator 1 is spread over
        the goods and the services lines by amount, one line per tax and kind."""
        values = self._discount_document(
            [
                fixtures.item(
                    1,
                    "1",
                    "Resma de papel",
                    "1",
                    "10",
                    "100.00",
                    "900.00",
                    DescuentoMonto="100.00",
                ),
                fixtures.item(2, "1", "Instalación", "2", "1", "300.00", "300.00"),
            ],
            [self._adjustment(1, "D", "50.00", "1", "Descuento por volumen")],
            {
                "MontoGravadoTotal": "1150.00",
                "MontoGravadoI1": "1150.00",
                "ITBIS1": "18",
                "TotalITBIS": "207.00",
                "TotalITBIS1": "207.00",
                "MontoTotal": "1357.00",
            },
        )
        record = self.bill_of(self.signed(values))
        bill = record.bill_id
        goods, services = self.adjustment_lines(bill).sorted("price_unit")
        self.assertAlmostEqual(goods.price_unit, -37.5)
        self.assertEqual(goods.tax_ids, self.tax_18_purch)
        self.assertEqual(goods.product_id, self.goods_product)
        self.assertEqual(goods.name, "Descuento por volumen")
        self.assertEqual(goods.quantity, 1)
        self.assertAlmostEqual(services.price_unit, -12.5)
        self.assertEqual(services.tax_ids, self.tax_18_purch_serv)
        self.assertFalse(services.product_id)
        self.assertAlmostEqual(bill.amount_untaxed, 1150.0)
        self.assertAlmostEqual(bill.amount_tax, 207.0)
        self.assertAlmostEqual(bill.amount_total, 1357.0)
        self.assertFalse(self.open_codes(record))

    def test_17c_global_discount_remainder(self):
        """R43 step 2 (test 17c): parts rounded half-up; the largest share takes
        the remainder so that they add up to the discount."""
        values = self._discount_document(
            [
                fixtures.item(1, "1", "Resma de papel", "1", "1", "100.00", "100.00"),
                fixtures.item(2, "1", "Instalación", "2", "1", "200.00", "200.00"),
            ],
            [self._adjustment(1, "D", "10.00", "1")],
            {
                "MontoGravadoTotal": "290.00",
                "MontoGravadoI1": "290.00",
                "ITBIS1": "18",
                "TotalITBIS": "52.20",
                "TotalITBIS1": "52.20",
                "MontoTotal": "342.20",
            },
        )
        record = self.bill_of(self.signed(values))
        lines = self.adjustment_lines(record.bill_id)
        goods = lines.filtered(lambda line: line.tax_ids == self.tax_18_purch)
        services = lines - goods
        self.assertAlmostEqual(goods.price_unit, -3.33)
        self.assertAlmostEqual(services.price_unit, -6.67)
        self.assertEqual(goods.name, "Descuento")
        self.assertFalse(self.open_codes(record))

    def test_17d_surcharge_exempt(self):
        """R43 (test 17d): a surcharge on exempt services."""
        values = self._discount_document(
            [fixtures.item(1, "4", "Mantenimiento", "2", "1", "1000.00", "1000.00")],
            [self._adjustment(1, "R", "30.00", "4")],
            {"MontoExento": "1030.00", "MontoTotal": "1030.00"},
        )
        record = self.bill_of(self.signed(values))
        line = self.adjustment_lines(record.bill_id)
        self.assertAlmostEqual(line.price_unit, 30.0)
        self.assertEqual(line.tax_ids, self.tax_0_purch)
        self.assertFalse(line.product_id)
        self.assertEqual(line.name, "Recargo")
        self.assertFalse(self.open_codes(record))

    def test_17e_global_discount_tax_included(self):
        """R39, R43 (test 17e): with IndicadorMontoGravado 1 the discount also
        includes ITBIS."""
        values = self._discount_document(
            [fixtures.item(1, "1", "Resma de papel", "1", "1", "1180.00", "1180.00")],
            [self._adjustment(1, "D", "118.00", "1")],
            {
                "MontoGravadoTotal": "900.00",
                "MontoGravadoI1": "900.00",
                "ITBIS1": "18",
                "TotalITBIS": "162.00",
                "TotalITBIS1": "162.00",
                "MontoTotal": "1062.00",
            },
            included=True,
        )
        record = self.bill_of(self.signed(values))
        bill = record.bill_id
        item = self.product_lines(bill) - self.adjustment_lines(bill)
        self.assertAlmostEqual(item.price_unit, 1000.0)
        self.assertAlmostEqual(self.adjustment_lines(bill).price_unit, -100.0)
        self.assertEqual(self.product_lines(bill).tax_ids, self.tax_18_purch)
        self.assertAlmostEqual(bill.amount_untaxed, 900.0)
        self.assertAlmostEqual(bill.amount_tax, 162.0)
        self.assertAlmostEqual(bill.amount_total, 1062.0)
        self.assertFalse(self.open_codes(record))

    def test_17f_global_discount_without_lines(self):
        """R43 step 4: no line of the indicator: one services line with the
        (indicator, services) tax, else the (indicator, any) tax; no indicator:
        no tax and tax_unmapped."""
        values = self._discount_document(
            [fixtures.item(1, "1", "Resma de papel", "1", "1", "100.00", "100.00")],
            [
                self._adjustment(1, "R", "10.00", "2"),
                {
                    "NumeroLinea": "2",
                    "TipoAjuste": "D",
                    "TipoValor": "$",
                    "MontoDescuentooRecargo": "5.00",
                },
            ],
            {
                "MontoGravadoTotal": "110.00",
                "MontoGravadoI1": "100.00",
                "MontoGravadoI2": "10.00",
                "ITBIS1": "18",
                "ITBIS2": "16",
                "TotalITBIS": "19.60",
                "TotalITBIS1": "18.00",
                "TotalITBIS2": "1.60",
                "MontoTotal": "124.60",
            },
        )
        record = self.bill_of(self.signed(values))
        surcharge, discount = self.adjustment_lines(record.bill_id).sorted(
            "price_unit", reverse=True
        )
        tax_16 = (
            self.env["account.chart.template"]
            .with_company(self.company)
            .ref("tax_16_purch")
        )
        self.assertAlmostEqual(surcharge.price_unit, 10.0)
        self.assertEqual(surcharge.tax_ids, tax_16)
        self.assertFalse(surcharge.product_id)
        self.assertAlmostEqual(discount.price_unit, -5.0)
        self.assertFalse(discount.tax_ids)
        self.assertFalse(discount.product_id)
        reason = record.reason_ids.filtered(lambda r: r.code == "tax_unmapped")
        self.assertEqual(len(reason), 1)
        self.assertIn("2", reason.message)

    def test_17g_global_discount_without_lines_services_row(self):
        """R36, R43 step 4 (issue #99): with no line of indicator k the entry is
        a services line, so the (k, services) row is tried before (k, any)."""
        values = self._discount_document(
            [fixtures.item(1, "4", "Mantenimiento", "2", "1", "1000.00", "1000.00")],
            [self._adjustment(1, "R", "10.00", "1", "Recargo por envío")],
            {
                "MontoGravadoTotal": "10.00",
                "MontoGravadoI1": "10.00",
                "MontoExento": "1000.00",
                "ITBIS1": "18",
                "TotalITBIS": "1.80",
                "TotalITBIS1": "1.80",
                "MontoTotal": "1011.80",
            },
        )
        record = self.bill_of(self.signed(values))
        surcharge = self.adjustment_lines(record.bill_id)
        self.assertEqual(len(surcharge), 1)
        self.assertEqual(surcharge.name, "Recargo por envío")
        self.assertAlmostEqual(surcharge.price_unit, 10.0)
        self.assertEqual(surcharge.tax_ids, self.tax_18_purch_serv)
        self.assertFalse(surcharge.product_id)
        self.assertAlmostEqual(record.bill_id.amount_total, 1011.8)
        self.assertFalse(self.open_codes(record))

    def test_17h_global_discount_not_billable(self):
        """R40, R43 (issue #99): a global discount on billing indicator 0 is
        outside MontoTotal: a note line and reason non_billable_lines, no
        amount and no tax_unmapped. DGII's XSDs do not allow indicator 0 on a
        global discount, so the document is altered after its reception."""
        values = self._discount_document(
            [fixtures.item(1, "1", "Resma de papel", "1", "1", "100.00", "100.00")],
            [self._adjustment(1, "D", "20.00", "1", "Descuento de cortesía")],
            {
                "MontoGravadoTotal": "100.00",
                "MontoGravadoI1": "100.00",
                "ITBIS1": "18",
                "TotalITBIS": "18.00",
                "TotalITBIS1": "18.00",
                "MontoTotal": "118.00",
            },
        )
        data = self.signed(values)
        self.assertEqual(self.receive(data)["status"], 200)
        record = self.received_record()
        root = record._xml_root()
        root.find(
            "DescuentosORecargos/DescuentoORecargo/"
            "IndicadorFacturacionDescuentooRecargo"
        ).text = "0"
        with patch.object(type(record), "_xml_root", lambda received: root):
            self.run_cron()
        bill = record.bill_id
        self.assertTrue(bill)
        self.assertFalse(self.adjustment_lines(bill))
        notes = bill.invoice_line_ids.filtered(
            lambda line: line.display_type == "line_note"
        )
        self.assertEqual(len(notes), 1)
        self.assertIn("Descuento de cortesía", notes.name)
        self.assertIn("20.00", notes.name)
        self.assertEqual(notes.l10n_do_ecf_rcv_line_key, "adjustment:1")
        self.assertAlmostEqual(bill.amount_total, 118.0)
        self.assertEqual(self.open_codes(record), {"non_billable_lines"})

    def test_18a_non_billable(self):
        """R40: indicator 0 lines become notes."""
        values = fixtures.f31()
        values["DetallesItems"]["Item"].append(
            fixtures.item(3, "0", "Muestra gratis", "1", "1", "200.00", "200.00")
        )
        record = self.bill_of(self.signed(values))
        notes = record.bill_id.invoice_line_ids.filtered(
            lambda line: line.display_type == "line_note"
        )
        self.assertEqual(len(notes), 1)
        self.assertIn("200.00", notes.name)
        self.assertIn("non_billable_lines", self.open_codes(record))
        self.assertAlmostEqual(record.bill_id.amount_total, 3950.0)

    def test_18b_legal_tip(self):
        """R41: additional tax 001 is the company's legal-tip purchase tax."""
        values = fixtures.f31()
        values["DetallesItems"]["Item"][0]["TablaImpuestoAdicional"] = {
            "ImpuestoAdicional": [{"TipoImpuesto": "001"}]
        }
        values["Encabezado"]["Totales"].update(
            {
                "MontoImpuestoAdicional": "250.00",
                "ImpuestosAdicionales": {
                    "ImpuestoAdicional": [
                        {
                            "TipoImpuesto": "001",
                            "TasaImpuestoAdicional": "10",
                            "OtrosImpuestosAdicionales": "250.00",
                        }
                    ]
                },
                "MontoTotal": "4200.00",
            }
        )
        record = self.bill_of(self.signed(values))
        line = self.product_lines(record.bill_id).sorted("sequence")[0]
        self.assertEqual(line.tax_ids, self.tax_18_purch | self.tax_tip_purch)
        self.assertEqual(self.tax_tip_purch.name, "10% Propina")
        self.assertAlmostEqual(record.bill_id.amount_total, 4200.0)
        self.assertFalse(self.open_codes(record))

    def test_18c_selective_tax(self):
        """R41: codes 006-039 are not supported."""
        values = fixtures.f31()
        values["DetallesItems"]["Item"][0]["TablaImpuestoAdicional"] = {
            "ImpuestoAdicional": [{"TipoImpuesto": "006"}]
        }
        record = self.bill_of(self.signed(values, check_xsd=False))
        self.assertIn("additional_tax_unsupported", self.open_codes(record))

    def test_18d_withholding(self):
        """R41: declared withholdings are shown, never turned into taxes."""
        values = fixtures.f31()
        values["DetallesItems"]["Item"][0]["Retencion"] = {
            "IndicadorAgenteRetencionoPercepcion": "1",
            "MontoITBISRetenido": "135.00",
        }
        values["Encabezado"]["Totales"]["TotalITBISRetenido"] = "135.00"
        record = self.bill_of(self.signed(values))
        bill = record.bill_id
        self.assertAlmostEqual(bill.l10n_do_ecf_rcv_withholding_itbis, 135.0)
        self.assertIn("withholding_declared", self.open_codes(record))
        line = self.product_lines(bill).sorted("sequence")[0]
        self.assertEqual(line.tax_ids, self.tax_18_purch)

    def test_19_products(self):
        """R42: exact codes only; the document's values are kept."""
        product = self.env["product.product"].create(
            {
                "name": "Papel A4",
                "purchase_ok": True,
                "standard_price": 999.0,
                "seller_ids": [
                    Command.create(
                        {"partner_id": self.supplier.id, "product_code": "PAP-01"}
                    )
                ],
            }
        )
        self.env["product.product"].create(
            {"name": "Mantenimiento", "purchase_ok": True}
        )
        values = fixtures.f31()
        values["DetallesItems"]["Item"][0]["TablaCodigosItem"] = {
            "CodigosItem": [{"TipoCodigo": "Interna", "CodigoItem": "PAP-01"}]
        }
        record = self.bill_of(self.signed(values))
        line1, line2 = self.product_lines(record.bill_id).sorted("sequence")
        self.assertEqual(line1.product_id, product)
        self.assertEqual(line1.name, "Resma de papel")
        self.assertAlmostEqual(line1.price_unit, 250.0)
        self.assertEqual(line1.tax_ids, self.tax_18_purch)
        self.assertFalse(line2.product_id)
        self.assertFalse(self.open_codes(record))

    def test_19b_products_of_the_line_kind(self):
        """R42, R66 (test 19): a name is not a code; a code that matches only a
        product of the other kind is no match."""
        self.env["product.product"].create(
            {"name": "Resma de papel", "purchase_ok": True, "type": "consu"}
        )
        self.env["product.product"].create(
            {
                "name": "Asesoría",
                "purchase_ok": True,
                "type": "service",
                "default_code": "ASE-01",
            }
        )
        service = self.env["product.product"].create(
            {
                "name": "Mantenimiento mensual",
                "purchase_ok": True,
                "type": "service",
                "default_code": "MAN-01",
            }
        )
        values = fixtures.f31()
        values["DetallesItems"]["Item"][0]["TablaCodigosItem"] = {
            "CodigosItem": [{"TipoCodigo": "Interna", "CodigoItem": "ASE-01"}]
        }
        values["DetallesItems"]["Item"][1]["TablaCodigosItem"] = {
            "CodigosItem": [{"TipoCodigo": "Interna", "CodigoItem": "MAN-01"}]
        }
        record = self.bill_of(self.signed(values))
        line1, line2 = self.product_lines(record.bill_id).sorted("sequence")
        self.assertEqual(line1.product_id, self.goods_product)
        self.assertEqual(line2.product_id, service)
        self.assertEqual(line2.tax_ids, self.tax_0_purch)
        self.assertFalse(self.open_codes(record))

    def test_20_notes(self):
        """R44: credit and debit notes are linked to the referenced bill."""
        original = self.bill_of(self.signed()).bill_id
        credit = self.bill_of(
            self.signed(fixtures.note("34", "E340000000005", fixtures.F31_ENCF, "3"))
        )
        self.assertEqual(credit.bill_id.move_type, "in_refund")
        self.assertEqual(credit.bill_id.reversed_entry_id, original)
        self.assertEqual(credit.bill_id.l10n_do_ecf_rcv_modification_code, "3")
        orphan = self.bill_of(
            self.signed(fixtures.note("34", "E340000000006", "E310000000999", "3"))
        )
        self.assertIn("reference_not_found", self.open_codes(orphan))
        debit = self.bill_of(
            self.signed(fixtures.note("33", "E330000000001", fixtures.F31_ENCF, "3"))
        )
        self.assertEqual(debit.bill_id.move_type, "in_invoice")
        self.assertEqual(debit.bill_id.debit_origin_id, original)
        correction = self.bill_of(
            self.signed(fixtures.note("34", "E340000000007", fixtures.F31_ENCF, "2"))
        )
        self.assertIn("text_correction", self.open_codes(correction))

    def test_21_totals_mismatch(self):
        """R45: amounts are never changed to force a match."""
        values = fixtures.f31()
        values["Encabezado"]["Totales"]["MontoTotal"] = "3960.00"
        record = self.bill_of(self.signed(values))
        self.assertAlmostEqual(record.bill_id.amount_total, 3950.0)
        reason = record.reason_ids.filtered(lambda r: r.code == "totals_mismatch")
        self.assertIn("3950.00", reason.message)
        self.assertIn("3960.00", reason.message)
        self.assertTrue(self.ana in record.bill_id.activity_ids.user_id)

    def test_21b_totals_per_rate(self):
        """R45 (test 21b): untaxed and total match, but the exempt amount is
        booked as ITBIS 0 %: both figures are listed."""
        tax_zero = self.env["account.tax"].create(
            {
                "name": "ITBIS 0 % (prueba)",
                "amount": 0.0,
                "amount_type": "percent",
                "type_tax_use": "purchase",
                "company_id": self.company.id,
                "l10n_do_ecf_billing_indicator": "3",
            }
        )
        self.env["l10n_do_ecf.received.tax_map"].search(
            [
                ("company_id", "=", self.company.id),
                ("indicator", "=", "4"),
                ("goods_services", "=", "any"),
            ]
        ).tax_id = tax_zero
        record = self.bill_of(self.signed())
        bill = record.bill_id
        self.assertAlmostEqual(bill.amount_untaxed, 3500.0)
        self.assertAlmostEqual(bill.amount_total, 3950.0)
        reason = record.reason_ids.filtered(lambda r: r.code == "totals_mismatch")
        self.assertEqual(len(reason), 1)
        self.assertIn("MontoGravadoI3 (bill 1000.00, document 0.00)", reason.message)
        self.assertIn("MontoExento (bill 0.00, document 1000.00)", reason.message)
        self.assertNotIn("MontoTotal", reason.message)
        self.assertNotIn("MontoGravadoI1", reason.message)

    def test_21c_itbis_per_rate(self):
        """R45 (test 21c): TotalITBIS1 is compared."""
        values = fixtures.f31()
        values["Encabezado"]["Totales"].update(
            {"TotalITBIS1": "460.00", "TotalITBIS": "460.00", "MontoTotal": "3960.00"}
        )
        record = self.bill_of(self.signed(values))
        reason = record.reason_ids.filtered(lambda r: r.code == "totals_mismatch")
        self.assertIn("TotalITBIS1 (bill 450.00, document 460.00)", reason.message)
        self.assertIn("MontoTotal (bill 3950.00, document 3960.00)", reason.message)
        self.assertNotIn("MontoExento", reason.message)

    def test_21d_itbis_per_rate_foreign(self):
        """R45 (test 21d): in another currency the OtraMoneda figures count."""
        values = self._usd()
        values["Encabezado"]["OtraMoneda"].update(
            {
                "TotalITBIS1OtraMoneda": "19.00",
                "TotalITBISOtraMoneda": "19.00",
                "MontoTotalOtraMoneda": "119.00",
            }
        )
        record = self.bill_of(self.signed(values))
        reason = record.reason_ids.filtered(lambda r: r.code == "totals_mismatch")
        self.assertIn("TotalITBIS1 (bill 18.00, document 19.00)", reason.message)
        self.assertIn("MontoTotal (bill 118.00, document 119.00)", reason.message)
        self.assertNotIn("MontoGravadoI1", reason.message)

    def test_22a_contingency_replacement(self):
        """R46: a replacement of a contingency NCF gets no bill; its XML goes to
        the bill of the replaced NCF."""
        paper = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.supplier.id,
                "ref": "B0100000123",
                "invoice_date": "2026-11-01",
                "journal_id": self.bills_journal.id,
                "invoice_line_ids": [
                    Command.create({"name": "Papel", "price_unit": 1})
                ],
            }
        )
        values = fixtures.f31()
        values["InformacionReferencia"] = {
            "NCFModificado": "B0100000123",
            "FechaNCFModificado": "01-11-2026",
            "CodigoModificacion": "4",
        }
        moves = self.env["account.move"].search_count([])
        record = self.bill_of(self.signed(values))
        self.assertEqual(record.receipt_state, "received")
        self.assertEqual(record.bill_state, "not_applicable")
        self.assertIn("B0100000123", record.bill_note)
        self.assertEqual(self.env["account.move"].search_count([]), moves)
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", "account.move"), ("res_id", "=", paper.id)]
        )
        self.assertIn("131000029E310000000101.xml", attachments.mapped("name"))

    def test_22b_test_environment(self):
        """R47: bills from test environments can never be posted."""
        self.company.l10n_do_ecf_environment = "testecf"
        record = self.bill_of(self.signed())
        bill = record.bill_id
        self.assertTrue(bill.l10n_do_ecf_rcv_test_environment)
        record.sudo().dgii_state = "accepted"
        with self.assertRaisesRegex(UserError, "test environment"):
            bill.action_post()

    def test_33_failed_bill_and_retry(self):
        """R33: an error leaves no partial bill; Retry runs it again."""
        moves = self.env["account.move"].search_count([])
        # The bill exists when its attachment fails: the savepoint removes it.
        with patch.object(
            type(self.env["l10n_do_ecf.received"]),
            "_attach_to_bill",
            side_effect=ValueError("broken line"),
        ):
            record = self.bill_of(self.signed())
        self.assertEqual(record.bill_state, "failed")
        self.assertIn("broken line", record.bill_error)
        self.assertEqual(self.env["account.move"].search_count([]), moves)
        record.action_create_bill()
        self.assertEqual(record.bill_state, "created")

    def test_52_delete_and_recreate(self):
        """R52: deleting the draft bill frees the record; Create bill again."""
        record = self.bill_of(self.signed())
        record.bill_id.unlink()
        self.assertEqual(record.bill_state, "none")
        self.assertTrue(record.xml_attachment_id)
        self.run_cron()
        self.assertFalse(record.bill_id, "R52: the scheduled action does not redo it")
        record.action_create_bill()
        self.assertTrue(record.bill_id)
        record.action_create_bill()
        self.assertEqual(
            self.env["account.move"].search_count(
                [("l10n_do_ecf_rcv_received_id", "=", record.id)]
            ),
            1,
        )
