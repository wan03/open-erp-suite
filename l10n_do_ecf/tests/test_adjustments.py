"""Global discounts and surcharges (spec R104-R114, acceptance tests 31-40)."""

import base64
import hashlib
import os

from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import file_path

from ..const import XSD_FILES
from ..tools import xmltools
from .certificates import PASSWORD, make_certificate
from .common import EcfCommon

ENTRY = "DescuentosORecargos/DescuentoORecargo"
TOTALS = "Encabezado/Totales"
OTHER = "Encabezado/OtraMoneda"
ENTRY_FIELDS = (
    "NumeroLinea",
    "TipoAjuste",
    "DescripcionDescuentooRecargo",
    "TipoValor",
    "ValorDescuentooRecargo",
    "MontoDescuentooRecargo",
    "IndicadorFacturacionDescuentooRecargo",
)
MARKER = {"computation_key": "global_discount,1"}


def _spec_xsd_path(key):
    """The copy of DGII's XSD under specs/l10n_do_ecf/xsd (the oracle the issue
    names); None when the repository's specs folder is not next to the module."""
    module = os.path.dirname(file_path("l10n_do_ecf/__manifest__.py"))
    folder = os.path.join(os.path.dirname(module), "specs", "l10n_do_ecf", "xsd")
    for sub in ("patched", "dgii"):
        path = os.path.join(folder, sub, XSD_FILES[key])
        if os.path.exists(path):
            return path
    return None


class AdjustmentCommon(EcfCommon):
    """Common setup of acceptance tests 31-40."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code in ("31", "32", "33", "34", "41", "43", "44", "45", "46", "47"):
            cls.create_range(
                code, 1, 1000, None if code in ("32", "34") else "2026-12-31"
            )
        cls.tax_16 = cls.tax_18.copy(
            {
                "name": "ITBIS 16 % prueba",
                "amount": 16.0,
                "amount_type": "percent",
                "l10n_do_ecf_billing_indicator": "2",
            }
        )
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        Partner = cls.env["res.partner"].with_context(no_vat_validation=True)
        cls.partner_c = cls.partner_b  # "Consumidor Ficticio", no tax ID
        # The spec's RNC 199009005 fails the RNC check digit that R9 applies to
        # type 45, so G uses another fictional RNC (see the PR's questions).
        cls.partner_g = Partner.create(
            {
                "name": "Ministerio Ficticio",
                "vat": "199009053",
                "country_id": cls.env.ref("base.do").id,
                "is_company": True,
                "property_account_position_id": ref("position_gov").id,
            }
        )
        cls.partner_e = Partner.create(
            {
                "name": "Embajada Ficticia",
                "vat": "199009006",
                "country_id": cls.env.ref("base.do").id,
                "is_company": True,
                "property_account_position_id": ref("position_especial").id,
            }
        )
        Product = cls.env["product.product"]
        cls.desc = Product.create(
            {
                "name": "Descuento",
                "type": "service",
                "l10n_do_ecf_adjustment_kind": "discount",
            }
        )
        cls.cargo = Product.create(
            {
                "name": "Cargo por empaque",
                "type": "service",
                "l10n_do_ecf_adjustment_kind": "surcharge",
            }
        )
        cls.withholding_itbis = ref("tax_18_purch").copy(
            {
                "name": "Retención ITBIS prueba",
                "type_tax_use": "sale",
                "amount": -18.0,
                "l10n_do_ecf_billing_indicator": False,
                "l10n_do_ecf_withholding_kind": "itbis",
            }
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def line(self, name, quantity, price, taxes, product=None, marker=None, **kw):
        values = {
            "name": name,
            "quantity": quantity,
            "price_unit": price,
            "tax_ids": taxes,
            **kw,
        }
        if product:
            values["product_id"] = product.id
        if marker:
            values["extra_tax_data"] = (
                {"computation_key": marker} if isinstance(marker, str) else marker
            )
        return values

    def lines_m(self):
        """Line set M of acceptance test 31."""
        return [
            self.line("Resma de papel", 10, 100.0, self.tax_18),
            self.line("Calculadora", 2, 250.0, self.tax_16),
            self.line("Libro escolar", 4, 50.0, self.tax_exempt),
            self.line("Descuento de temporada", 1, -100.0, self.tax_18, marker=MARKER),
            self.line("Descuento de temporada", 1, -50.0, self.tax_16, marker=MARKER),
            self.line(
                "Descuento de temporada", 1, -20.0, self.tax_exempt, marker=MARKER
            ),
            self.line("Cargo por empaque", 1, 60.0, self.tax_18, product=self.cargo),
        ]

    def base_line(self):
        """Base of acceptance test 38."""
        return self.line("Resma de papel", 10, 100.0, self.tax_18)

    def assertValidates(self, tree, key):
        """Every e-CF and RFCE validates against the shipped XSD and against the
        copy of DGII's XSD under specs/ (issue #66)."""
        self.assertEqual(xmltools.validate(tree, key), [])
        path = _spec_xsd_path(key)
        if path:
            with open(path, "rb") as xsd_file:
                schema = etree.XMLSchema(etree.parse(xsd_file))
            self.assertTrue(schema.validate(tree), str(schema.error_log))

    def entries(self, tree):
        return [
            {name: entry.findtext(name) for name in ENTRY_FIELDS}
            for entry in tree.findall(ENTRY)
        ]

    def entry(self, number, kind, amount, indicator, description=None, value=None):
        return {
            "NumeroLinea": str(number),
            "TipoAjuste": kind,
            "DescripcionDescuentooRecargo": description,
            "TipoValor": "%" if value else "$",
            "ValorDescuentooRecargo": value,
            "MontoDescuentooRecargo": amount,
            "IndicadorFacturacionDescuentooRecargo": indicator,
        }

    def item_numbers(self, tree):
        return [item.findtext("NumeroLinea") for item in tree.iter("Item")]

    def rfce_tree(self, move):
        document = move.l10n_do_ecf_document_id
        self.assertTrue(document.is_rfce)
        return etree.fromstring(base64.b64decode(document.rfce_attachment_id.datas))

    def assertRefused(self, move, pattern):
        """Acceptance 38: posting fails naming the line or type, no e-NCF is
        consumed and no XML is stored."""
        ranges = self.env["l10n_do_ecf.range"].search(
            [("company_id", "=", self.company.id)]
        )
        before = {r.id: r.next_number for r in ranges}
        attachments = self.env["ir.attachment"].search_count(
            [("name", "=like", "199009001E%.xml")]
        )
        with self.assertRaisesRegex(UserError, pattern), self.env.cr.savepoint():
            move.with_context(l10n_do_ecf_no_send=True).action_post()
        self.env.invalidate_all()
        self.assertEqual(move.state, "draft")
        self.assertFalse(move.l10n_do_ecf_document_ids)
        self.assertFalse(move.l10n_do_ecf_encf)
        self.assertEqual({r.id: r.next_number for r in ranges}, before)
        self.assertEqual(
            self.env["ir.attachment"].search_count(
                [("name", "=like", "199009001E%.xml")]
            ),
            attachments,
        )

    def _reverse(self, move, date):
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create(
                {"date": date, "reason": "Devolución", "journal_id": move.journal_id.id}
            )
        )
        action = wizard.refund_moves()
        return self.env["account.move"].browse(action["res_id"])

    def _government_invoice(self):
        laptop = self.env["product.product"].create(
            {"name": "Computadora portátil", "type": "consu"}
        )
        training = self.env["product.product"].create(
            {"name": "Capacitación", "type": "service"}
        )
        marker = "global_discount,9"
        return self.make_invoice(
            partner=self.partner_g,
            type_code="45",
            lines=[
                self.line(
                    "Computadora portátil",
                    2,
                    30000.0,
                    self.tax_18,
                    product=laptop,
                    sequence=1,
                ),
                self.line(
                    "Capacitación",
                    1,
                    5000.0,
                    self.tax_exempt,
                    product=training,
                    sequence=2,
                ),
                self.line(
                    "Descuento institucional",
                    1,
                    -3000.0,
                    self.tax_18,
                    marker=marker,
                    sequence=20,
                ),
                self.line(
                    "Descuento institucional",
                    1,
                    -250.0,
                    self.tax_exempt,
                    marker=marker,
                    sequence=20,
                ),
                self.line(
                    "Cargo por instalación",
                    1,
                    1000.0,
                    self.tax_18,
                    product=self.cargo,
                    sequence=30,
                ),
            ],
        )

    def _html(self, move):
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "account.account_invoices", move.ids
        )
        return html.decode()


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-06-15 12:00:00")
class TestEcfAdjustments(AdjustmentCommon):
    # ------------------------------------------------------------------
    # Acceptance 31: every customer type
    # ------------------------------------------------------------------

    def m_entries(self):
        description = "Descuento de temporada"
        return [
            self.entry(1, "D", "100.00", "1", description),
            self.entry(2, "D", "50.00", "2", description),
            self.entry(3, "D", "20.00", "4", description),
            self.entry(4, "R", "60.00", "1", "Cargo por empaque"),
        ]

    M_TOTALS = {
        f"{TOTALS}/MontoGravadoTotal": "1410.00",
        f"{TOTALS}/MontoGravadoI1": "960.00",
        f"{TOTALS}/MontoGravadoI2": "450.00",
        f"{TOTALS}/MontoExento": "180.00",
        f"{TOTALS}/ITBIS1": "18",
        f"{TOTALS}/ITBIS2": "16",
        f"{TOTALS}/TotalITBIS": "244.80",
        f"{TOTALS}/TotalITBIS1": "172.80",
        f"{TOTALS}/TotalITBIS2": "72.00",
        f"{TOTALS}/MontoTotal": "1834.80",
        "Encabezado/IdDoc/IndicadorMontoGravado": "0",
        f"{ENTRY}/IndicadorNorma1007": None,
        f"{ENTRY}/MontoDescuentooRecargoOtraMoneda": None,
    }

    def assertLineSetM(self, move, key):
        tree = self.xml_tree(move)
        self.assertEqual(self.item_numbers(tree), ["1", "2", "3"], "R29")
        self.assertEqual(
            [item.findtext("DescripcionItem") for item in tree.iter("Item")],
            ["Resma de papel", "Calculadora", "Libro escolar"],
        )
        self.assertEqual(self.entries(tree), self.m_entries())
        self.assertXmlValues(tree, self.M_TOTALS)
        self.assertEqual(
            tree.findtext(f"{TOTALS}/MontoTotal"),
            xmltools.fmt_amount(abs(move.amount_total_signed)),
        )
        self.assertNoEmptyElements(tree)
        self.assertValidates(tree, key)
        return tree

    def test_31_r104_r109_global_adjustments_on_customer_types(self):
        """R29, R104-R109, R111, acceptance 31: line set M on 31, 32, 33, 34 and
        45; its RFCE; and M44 on 44. Every XML validates."""
        invoice = self.make_invoice(lines=self.lines_m(), type_code="31")
        self.assertEqual(invoice.amount_total, 1834.80)
        self.assertLineSetM(invoice, "31")

        consumer = self.make_invoice(
            partner=self.partner_c, lines=self.lines_m(), type_code="32"
        )
        self.assertLineSetM(consumer, "32")
        rfce = self.rfce_tree(consumer)
        self.assertXmlValues(
            rfce,
            {
                f"{TOTALS}/MontoGravadoTotal": "1410.00",
                f"{TOTALS}/MontoGravadoI1": "960.00",
                f"{TOTALS}/MontoGravadoI2": "450.00",
                f"{TOTALS}/MontoExento": "180.00",
                f"{TOTALS}/TotalITBIS": "244.80",
                f"{TOTALS}/MontoTotal": "1834.80",
                "DescuentosORecargos": None,
            },
        )
        self.assertValidates(rfce, "RFCE")

        wizard = (
            self.env["account.debit.note"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"reason": "Ajuste", "copy_lines": True})
        )
        debit = self.env["account.move"].browse(wizard.create_debit()["res_id"])
        self.assertEqual(debit.debit_origin_id, invoice)
        debit.with_context(l10n_do_ecf_no_send=True).action_post()
        tree = self.assertLineSetM(debit, "33")
        self.assertXmlValues(
            tree,
            {
                "InformacionReferencia/NCFModificado": invoice.l10n_do_ecf_encf,
                "InformacionReferencia/CodigoModificacion": "3",
            },
        )

        note = self._reverse(invoice, "2026-06-15")
        markers = note.invoice_line_ids.filtered("extra_tax_data")
        self.assertEqual(len(markers), 3, "the reversal copies lines 4-6 and marker")
        note.with_context(l10n_do_ecf_no_send=True).action_post()
        tree = self.assertLineSetM(note, "34")
        self.assertXmlValues(
            tree,
            {
                "InformacionReferencia/NCFModificado": invoice.l10n_do_ecf_encf,
                "InformacionReferencia/CodigoModificacion": "1",
                "Encabezado/IdDoc/IndicadorNotaCredito": "0",
            },
        )

        gov = self.make_invoice(
            partner=self.partner_g, lines=self.lines_m(), type_code="45"
        )
        self.assertLineSetM(gov, "45")

        lines_m44 = [
            self.line("Resma de papel", 10, 100.0, self.tax_exempt),
            self.line("Calculadora", 2, 250.0, self.tax_exempt),
            self.line("Libro escolar", 4, 50.0, self.tax_exempt),
            self.line(
                "Descuento de temporada", 1, -170.0, self.tax_exempt, marker=MARKER
            ),
            self.line(
                "Cargo por empaque", 1, 60.0, self.tax_exempt, product=self.cargo
            ),
        ]
        special = self.make_invoice(
            partner=self.partner_e, lines=lines_m44, type_code="44"
        )
        tree = self.xml_tree(special)
        self.assertEqual(
            self.entries(tree),
            [
                self.entry(1, "D", "170.00", "4", "Descuento de temporada"),
                self.entry(2, "R", "60.00", "4", "Cargo por empaque"),
            ],
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoExento": "1590.00",
                f"{TOTALS}/MontoTotal": "1590.00",
                "Encabezado/IdDoc/IndicadorMontoGravado": None,
                f"{TOTALS}/TotalITBIS": None,
                f"{TOTALS}/TotalITBIS1": None,
                f"{TOTALS}/MontoGravadoTotal": None,
            },
        )
        self.assertValidates(tree, "44")

    def test_r111_no_adjustments_no_section(self):
        """R111: a move without adjustment lines has no DescuentosORecargos."""
        move = self.make_invoice(lines=[self.base_line()])
        self.assertXmlValues(self.xml_tree(move), {"DescuentosORecargos": None})

    # ------------------------------------------------------------------
    # Acceptance 32-36
    # ------------------------------------------------------------------

    def test_32_r108_r113_one_indicator_amount(self):
        """R108, R113, acceptance 32: one indicator gives an amount, not a
        percentage; the printed representation lists the entry."""
        move = self.make_invoice(
            type_code="31",
            lines=[
                self.line("Silla", 4, 250.0, self.tax_18),
                self.line("Mesa", 1, 500.0, self.tax_18),
                self.line("Descuento 10%", 1, -150.0, self.tax_18, marker=MARKER),
            ],
        )
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree), [self.entry(1, "D", "150.00", "1", "Descuento 10%")]
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoTotal": "1350.00",
                f"{TOTALS}/MontoGravadoI1": "1350.00",
                f"{TOTALS}/TotalITBIS1": "243.00",
                f"{TOTALS}/MontoTotal": "1593.00",
            },
        )
        self.assertValidates(tree, "31")
        html = self._html(move)
        for text in ("Descuento 10%", "ITBIS 18 %", "-150.00", "1350.00"):
            self.assertIn(text, html)

    def test_33_r104_r105_r109_surcharge_on_consumer_invoice(self):
        """R104 (b), R105, R109, acceptance 33: a surcharge product on a 32."""
        delivery = self.env["product.product"].create(
            {
                "name": "Cargo por entrega",
                "type": "service",
                "l10n_do_ecf_adjustment_kind": "surcharge",
            }
        )
        move = self.make_invoice(
            partner=self.partner_c,
            type_code="32",
            lines=[
                self.line("Almuerzo ejecutivo", 2, 400.0, self.tax_18),
                self.line(
                    "Cargo por entrega a domicilio",
                    1,
                    50.0,
                    self.tax_18,
                    product=delivery,
                ),
            ],
        )
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree),
            [self.entry(1, "R", "50.00", "1", "Cargo por entrega a domicilio")],
        )
        self.assertEqual(self.item_numbers(tree), ["1"])
        expected = {
            f"{TOTALS}/MontoGravadoTotal": "850.00",
            f"{TOTALS}/MontoGravadoI1": "850.00",
            f"{TOTALS}/TotalITBIS1": "153.00",
            f"{TOTALS}/MontoTotal": "1003.00",
        }
        self.assertXmlValues(tree, expected)
        self.assertValidates(tree, "32")
        rfce = self.rfce_tree(move)
        self.assertXmlValues(rfce, expected)
        self.assertValidates(rfce, "RFCE")

    def test_34_r108_r109_r113_government_two_adjustments(self):
        """R108, R109, R113, acceptance 34: one wizard adjustment over two
        indicators plus a surcharge; amounts only; printed with discounts
        negative."""
        move = self._government_invoice()
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree),
            [
                self.entry(1, "D", "3000.00", "1", "Descuento institucional"),
                self.entry(2, "D", "250.00", "4", "Descuento institucional"),
                self.entry(3, "R", "1000.00", "1", "Cargo por instalación"),
            ],
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoTotal": "58000.00",
                f"{TOTALS}/MontoGravadoI1": "58000.00",
                f"{TOTALS}/MontoExento": "4750.00",
                f"{TOTALS}/TotalITBIS1": "10440.00",
                f"{TOTALS}/MontoTotal": "73190.00",
            },
        )
        self.assertValidates(tree, "45")
        html = self._html(move)
        for text in (
            "Descuento institucional",
            "Cargo por instalación",
            "ITBIS 18 %",
            "Exento",
            "-3000.00",
            "-250.00",
            "1000.00",
            "58000.00",
            "4750.00",
        ):
            self.assertIn(text, html)
        # R113: the adjustment lines are listed as entries, not as items.
        values = move._l10n_do_ecf_print_values()
        self.assertEqual(
            values["adjustments"],
            [
                ("Descuento institucional", "ITBIS 18 %", False, "-3000.00"),
                ("Descuento institucional", "Exento", False, "-250.00"),
                ("Cargo por instalación", "ITBIS 18 %", False, "1000.00"),
            ],
        )
        reported = move._get_move_lines_to_report()
        self.assertEqual(
            reported.mapped("name"), ["Computadora portátil", "Capacitación"]
        )

    def test_35_r108_r109_r34_foreign_currency(self):
        """R108, R109, R34, acceptance 35: amounts in DOP and in the currency."""
        usd = self.setup_other_currency("USD", rates=[("2026-01-01", 1 / 60.5)])
        move = self.make_invoice(
            currency=usd,
            type_code="31",
            lines=[
                self.line(
                    "Licencia anual", 1, 100.0, self.tax_18, product=self.service
                ),
                self.line("Descuento 10%", 1, -10.0, self.tax_18, marker=MARKER),
            ],
        )
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "DetallesItems/Item/MontoItem": "6050.00",
                f"{ENTRY}/TipoAjuste": "D",
                f"{ENTRY}/TipoValor": "$",
                f"{ENTRY}/ValorDescuentooRecargo": None,
                f"{ENTRY}/MontoDescuentooRecargo": "605.00",
                f"{ENTRY}/MontoDescuentooRecargoOtraMoneda": "10.00",
                f"{ENTRY}/IndicadorFacturacionDescuentooRecargo": "1",
                f"{TOTALS}/MontoGravadoI1": "5445.00",
                f"{TOTALS}/TotalITBIS1": "980.10",
                f"{TOTALS}/MontoTotal": "6425.10",
                f"{OTHER}/MontoGravadoTotalOtraMoneda": "90.00",
                f"{OTHER}/MontoGravado1OtraMoneda": "90.00",
                f"{OTHER}/TotalITBISOtraMoneda": "16.20",
                f"{OTHER}/TotalITBIS1OtraMoneda": "16.20",
                f"{OTHER}/MontoTotalOtraMoneda": "106.20",
            },
        )
        self.assertEqual(len(tree.findall(ENTRY)), 1)
        self.assertValidates(tree, "31")

    def test_36_r33_r109_tax_included_prices(self):
        """R33, R109, acceptance 36: tax-included prices are sent tax-excluded."""
        included = self.tax_18.copy(
            {
                "name": "ITBIS 18 incluido",
                "price_include_override": "tax_included",
                "l10n_do_ecf_billing_indicator": "1",
            }
        )
        move = self.make_invoice(
            type_code="31",
            lines=[
                self.line("Abanico", 1, 1180.0, included),
                self.line("Descuento", 1, -118.0, included, product=self.desc),
            ],
        )
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/IdDoc/IndicadorMontoGravado": "0",
                "DetallesItems/Item/PrecioUnitarioItem": "1000.00",
                "DetallesItems/Item/MontoItem": "1000.00",
                f"{TOTALS}/MontoGravadoI1": "900.00",
                f"{TOTALS}/TotalITBIS1": "162.00",
                f"{TOTALS}/MontoTotal": "1062.00",
            },
        )
        self.assertEqual(
            self.entries(tree), [self.entry(1, "D", "100.00", "1", "Descuento")]
        )
        self.assertValidates(tree, "31")

    # ------------------------------------------------------------------
    # Acceptance 37: line surcharge
    # ------------------------------------------------------------------

    def test_37_r114_line_surcharge(self):
        """R114, acceptance 37: a negative line discount is a line surcharge;
        refused on type 43."""
        move = self.make_invoice(
            type_code="31",
            lines=[
                self.line("Servicio urgente", 5, 200.0, self.tax_18, discount=-10.0)
            ],
        )
        tree = self.xml_tree(move)
        sub = "DetallesItems/Item/TablaSubRecargo/SubRecargo"
        self.assertXmlValues(
            tree,
            {
                "DetallesItems/Item/DescuentoMonto": None,
                "DetallesItems/Item/TablaSubDescuento": None,
                "DetallesItems/Item/RecargoMonto": "100.00",
                f"{sub}/TipoSubRecargo": "%",
                f"{sub}/MontoSubRecargo": "100.00",
                "DetallesItems/Item/MontoItem": "1100.00",
                f"{TOTALS}/TotalITBIS1": "198.00",
                f"{TOTALS}/MontoTotal": "1298.00",
            },
        )
        self.assertEqual(len(tree.findall(sub)), 1)
        self.assertEqual(float(tree.findtext(f"{sub}/SubRecargoPorcentaje")), 10.0)
        self.assertValidates(tree, "31")
        bill = self.make_invoice(
            move_type="in_invoice",
            journal=self.purchase_journal,
            type_code="43",
            post=False,
            lines=[
                self.line("Gasto menor", 1, 500.0, self.tax_0_purchase, discount=-10.0)
            ],
        )
        self.assertRefused(bill, "Gasto menor")

    def test_r114_line_surcharge_foreign_currency(self):
        """R114, R34: the surcharge in the currency is RecargoOtraMoneda."""
        usd = self.setup_other_currency("USD", rates=[("2026-01-01", 1 / 60.5)])
        move = self.make_invoice(
            currency=usd,
            lines=[self.line("Servicio urgente", 1, 100.0, self.tax_18, discount=-10)],
        )
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "DetallesItems/Item/RecargoMonto": "605.00",
                "DetallesItems/Item/OtraMonedaDetalle/RecargoOtraMoneda": "10.00",
                "DetallesItems/Item/OtraMonedaDetalle/DescuentoOtraMoneda": None,
                "DetallesItems/Item/OtraMonedaDetalle/MontoItemOtraMoneda": "110.00",
                "DetallesItems/Item/MontoItem": "6655.00",
            },
        )
        self.assertValidates(tree, "31")

    # ------------------------------------------------------------------
    # Acceptance 38: refusals
    # ------------------------------------------------------------------

    def draft(self, *lines, **kw):
        kw.setdefault("type_code", "31")
        return self.make_invoice(lines=[self.base_line(), *lines], post=False, **kw)

    def test_38_1_r29_plain_negative_line_refused(self):
        """R29, acceptance 38.1: a negative line without marker or kind; the
        message names the line and the three ways to enter a discount."""
        move = self.draft(self.line("Devolución", 1, -50.0, self.tax_18))
        self.assertRefused(move, "Devolución")
        with self.assertRaises(UserError) as caught, self.env.cr.savepoint():
            move.with_context(l10n_do_ecf_no_send=True).action_post()
        message = str(caught.exception)
        for text in ("negative", "discount product", "line discount", "credit note"):
            self.assertIn(text, message)

    def test_38_2_r105_sign_refused(self):
        """R105, acceptance 38.2: a discount must be negative, a surcharge
        positive; a wizard line must be negative too."""
        self.assertRefused(
            self.draft(self.line("Descuento", 1, 50.0, self.tax_18, product=self.desc)),
            "Descuento",
        )
        self.assertRefused(
            self.draft(self.line("Cargo", 1, -50.0, self.tax_18, product=self.cargo)),
            "Cargo",
        )
        self.assertRefused(
            self.draft(self.line("Ajuste", 1, 50.0, self.tax_18, marker=MARKER)),
            "Ajuste",
        )

    def test_r105_sign_from_quantity(self):
        """R105: the sign may come from the quantity."""
        move = self.make_invoice(
            lines=[
                self.base_line(),
                self.line("Descuento", -1, 50.0, self.tax_18, product=self.desc),
            ]
        )
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree), [self.entry(1, "D", "50.00", "1", "Descuento")]
        )
        self.assertValidates(tree, "31")

    def test_38_3_r106_no_item_with_indicator_refused(self):
        """R106.3, acceptance 38.3: no exempt item for an exempt discount."""
        self.assertRefused(
            self.draft(
                self.line(
                    "Descuento exento", 1, -50.0, self.tax_exempt, product=self.desc
                )
            ),
            r"Descuento exento cannot be .*: no item has its billing indicator",
        )

    def test_38_4_r109_negative_total_refused(self):
        """R109, acceptance 38.4: MontoGravadoI1 would be -200.00."""
        self.assertRefused(
            self.draft(
                self.line(
                    "Descuento grande", 1, -1200.0, self.tax_18, product=self.desc
                )
            ),
            "negative total",  # Community refuses it before the e-CF is built
        )
        # With an exempt item the move's total stays positive, and R109 refuses.
        self.assertRefused(
            self.draft(
                self.line("Libro", 1, 1000.0, self.tax_exempt),
                self.line(
                    "Descuento grande", 1, -1200.0, self.tax_18, product=self.desc
                ),
            ),
            "total of ITBIS 18 % below zero",
        )

    def test_38_5_r106_withholding_refused(self):
        """R106.4, acceptance 38.5: an adjustment line with a withholding tax."""
        self.assertRefused(
            self.draft(
                self.line(
                    "Descuento retenido",
                    1,
                    -50.0,
                    self.tax_18 | self.withholding_itbis,
                    product=self.desc,
                )
            ),
            "Descuento retenido cannot be .*: it carries a withholding tax",
        )

    def test_38_6_r108_at_most_20_entries(self):
        """R108, acceptance 38.6: 21 entries are refused; 20 are written."""
        discounts = [
            self.line(f"Descuento {n}", 1, -1.0, self.tax_18, product=self.desc)
            for n in range(1, 22)
        ]
        self.assertRefused(self.draft(*discounts), "20")
        move = self.draft(*discounts[:20])
        move.with_context(l10n_do_ecf_no_send=True).action_post()
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree),
            [self.entry(n, "D", "1.00", "1", f"Descuento {n}") for n in range(1, 21)],
        )
        self.assertXmlValues(tree, {f"{TOTALS}/MontoGravadoI1": "980.00"})
        self.assertValidates(tree, "31")

    def test_38_7_r107_types_43_47_refused(self):
        """R107, acceptance 38.7: no global adjustments on 43 and 47."""
        foreign = self.env["res.partner"].create(
            {
                "name": "Beneficiario Exterior",
                "vat": "US999",
                "country_id": self.env.ref("base.us").id,
            }
        )
        for type_code, partner in (("43", self.partner_a), ("47", foreign)):
            bill = self.make_invoice(
                partner=partner,
                move_type="in_invoice",
                journal=self.purchase_journal,
                type_code=type_code,
                post=False,
                lines=[
                    self.line(
                        "Pago", 1, 500.0, self.tax_0_purchase, product=self.service
                    ),
                    self.line(
                        "Descuento", 1, -50.0, self.tax_0_purchase, product=self.desc
                    ),
                ],
            )
            self.assertRefused(bill, f"type {type_code}")

    def test_38_8_r106_type_44_needs_exempt(self):
        """R106.2, acceptance 38.8: type 44 requires indicator 4."""
        move = self.make_invoice(
            partner=self.partner_e,
            type_code="44",
            post=False,
            lines=[
                self.line("Servicio", 1, 1000.0, self.tax_exempt),
                self.line("Descuento 44", 1, -50.0, self.tax_18, product=self.desc),
            ],
        )
        self.assertRefused(move, "Descuento 44: type 44 requires billing indicator 4")

    def test_r106_not_billable_refused(self):
        """R106.1: an adjustment of indicator 0 is refused."""
        not_billable = self.tax_exempt.copy(
            {"name": "No facturable", "l10n_do_ecf_billing_indicator": "0"}
        )
        move = self.draft(
            self.line("Item no facturable", 1, 100.0, not_billable),
            self.line("Descuento nf", 1, -10.0, not_billable, product=self.desc),
        )
        self.assertRefused(move, r"Descuento nf cannot be .*: it is not billable")

    def test_r106_two_itbis_refused(self):
        """R106 (R30): an adjustment line with two ITBIS taxes is refused."""
        other = self.tax_18.copy({"name": "ITBIS 18 bis"})
        self.assertRefused(
            self.draft(
                self.line(
                    "Descuento doble", 1, -10.0, self.tax_18 | other, product=self.desc
                )
            ),
            "Descuento doble",
        )

    def test_38_9_r104_marker_with_surcharge_product_refused(self):
        """R104, acceptance 38.9: the wizard marker on a surcharge product."""
        self.assertRefused(
            self.draft(
                self.line(
                    "Contradictorio",
                    1,
                    -50.0,
                    self.tax_18,
                    product=self.cargo,
                    marker=MARKER,
                )
            ),
            "Contradictorio carries the global-discount marker .* surcharge",
        )

    def test_38_10_r108_percentage_limits(self):
        """R108, acceptance 38.10 as R108 was merged (Q28): the percentage is
        refused above 999.99 or when it rounds to 0.00. A percentage only exists
        when the items of the indicator carry different additional-tax codes, so
        the items here differ by the legal tip (001)."""
        tipped = self.tax_18 | self.tax_tip
        # 20.00 on items of 2.00: 1000.00 %.
        move = self.make_invoice(
            post=False,
            lines=[
                self.line("Item con propina", 1, 1.0, tipped),
                self.line("Item sin propina", 1, 1.0, self.tax_18),
                self.line("Cargo enorme", 1, 20.0, self.tax_18, product=self.cargo),
            ],
        )
        self.assertRefused(move, r"Cargo enorme: as a percentage .* 1000\.00 %")
        # 0.04 on items of 1,100.00: 0.0036 %, which rounds to 0.00.
        move = self.make_invoice(
            post=False,
            lines=[
                self.line("Item con propina", 1, 1000.0, tipped),
                self.line("Item sin propina", 1, 100.0, self.tax_18),
                self.line("Descuento minimo", 1, -0.04, self.tax_18, product=self.desc),
            ],
        )
        self.assertRefused(move, r"Descuento minimo: as a percentage .* 0\.00 %")

    def test_38_10_literal_inputs_follow_r108(self):
        """R108 (Q28), acceptance 38.10's literal inputs: no item carries an
        additional-tax code, so the entries are amounts and nothing is refused
        (see the PR's question on test 38.10)."""
        move = self.make_invoice(
            lines=[
                self.line("Item gravado", 1, 1000.0, self.tax_18),
                self.line("Item exento", 1, 1.0, self.tax_exempt),
                self.line("Cargo", 1, 20.0, self.tax_exempt, product=self.cargo),
            ]
        )
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree), [self.entry(1, "R", "20.00", "4", "Cargo")]
        )
        self.assertXmlValues(tree, {f"{TOTALS}/MontoExento": "21.00"})
        self.assertValidates(tree, "31")

    def test_38_11_r105_text_correction_refused(self):
        """R105, acceptance 38.11: a credit note with code 2 may not carry a
        non-zero adjustment line, also when its total is zero."""
        for lines in (
            [self.line("Descuento", 1, -10.0, self.tax_18, product=self.desc)],
            [
                self.line("Item", 1, 10.0, self.tax_18),
                self.line("Descuento", 1, -10.0, self.tax_18, product=self.desc),
            ],
        ):
            note = self.make_invoice(
                move_type="out_refund",
                post=False,
                lines=lines,
                l10n_do_ecf_modified_ncf="E310000000099",
                l10n_do_ecf_modified_date="2026-06-01",
                l10n_do_ecf_modification_code="2",
            )
            self.assertRefused(note, "code 2")

    def test_38_12_r105_r111_zero_adjustment_ignored(self):
        """R105, R111, acceptance 38.12: a 0.00 adjustment line is ignored."""
        move = self.draft(
            self.line("Descuento", 1, 0.0, self.tax_18, product=self.desc)
        )
        move.with_context(l10n_do_ecf_no_send=True).action_post()
        tree = self.xml_tree(move)
        self.assertXmlValues(tree, {"DescuentosORecargos": None})
        self.assertEqual(self.item_numbers(tree), ["1"])
        self.assertValidates(tree, "31")

    def test_r104_down_payment_is_never_an_adjustment(self):
        """R104, R131: a down-payment line is never a global adjustment, also
        when its product is marked as a surcharge. A negative one is a
        deduction (R132), written as a discount entry whatever the product's
        kind; before section D3 it was refused under R29 (Q30)."""
        move = self.draft(
            self.line(
                "Anticipo",
                1,
                -50.0,
                self.tax_18,
                product=self.cargo,
                marker={"computation_key": "down_payment,3"},
            )
        )
        line = move.invoice_line_ids.filtered(lambda line: line.name == "Anticipo")
        self.assertFalse(line._l10n_do_ecf_adjustment_kind())
        move.with_context(l10n_do_ecf_no_send=True).action_post()
        tree = self.xml_tree(move)
        self.assertEqual(self.item_numbers(tree), ["1"])
        self.assertEqual(
            self.entries(tree), [self.entry(1, "D", "50.00", "1", "Anticipo")]
        )
        self.assertValidates(tree, "31")

    # ------------------------------------------------------------------
    # Percentages (R108, Q28) and R110
    # ------------------------------------------------------------------

    def test_r108_r110_percentage_when_additional_codes_differ(self):
        """R108, R110, Q28: items of one indicator with and without the legal
        tip get a percentage entry; the tip's header amount is checked against
        its share of the discount."""
        tipped = self.tax_18 | self.tax_tip
        key = "global_discount,5"
        move = self.make_invoice(
            type_code="31",
            lines=[
                self.line("Cena", 1, 1000.0, tipped),
                self.line("Vino", 1, 500.0, self.tax_18),
                self.line("Descuento cliente", 1, -100.0, tipped, marker=key),
                self.line("Descuento cliente", 1, -50.0, self.tax_18, marker=key),
            ],
        )
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree),
            [self.entry(1, "D", "150.00", "1", "Descuento cliente", "10.00")],
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoI1": "1350.00",
                f"{TOTALS}/TotalITBIS1": "243.00",
                f"{TOTALS}/ImpuestosAdicionales/ImpuestoAdicional/"
                "OtrosImpuestosAdicionales": "90.00",
                f"{TOTALS}/MontoTotal": "1683.00",
            },
        )
        self.assertValidates(tree, "31")
        values = move._l10n_do_ecf_print_values()
        self.assertEqual(
            values["adjustments"],
            [("Descuento cliente", "ITBIS 18 %", "10.00 %", "-150.00")],
        )

    def test_r110_additional_tax_share_checked(self):
        """R110: a discount that leaves the tip's base untouched while the
        tipped items share it is more than DGII's tolerance away -> refused."""
        tipped = self.tax_18 | self.tax_tip
        move = self.draft(
            self.line("Cena", 1, 1000.0, tipped),
            self.line("Descuento sin propina", 1, -300.0, self.tax_18, marker=MARKER),
        )
        self.assertRefused(move, "001")

    # ------------------------------------------------------------------
    # Acceptance 39: order and description
    # ------------------------------------------------------------------

    def test_39_r108_r25_order_and_description(self):
        """R108, R25, acceptance 39: entries follow the lines' sequence; the
        description is cut to 45 characters."""
        label = "Descuento por pronto pago acordado con el cliente en junio"
        self.assertEqual(len(label), 58)
        move = self.make_invoice(
            type_code="31",
            lines=[
                self.line("Resma de papel", 10, 100.0, self.tax_18, sequence=1),
                self.line(label, 1, -10.0, self.tax_18, product=self.desc, sequence=10),
                self.line(
                    "Flete", 1, 30.0, self.tax_18, product=self.cargo, sequence=5
                ),
            ],
        )
        tree = self.xml_tree(move)
        short = "Descuento por pronto pago acordado con el cli"
        self.assertEqual(len(short), 45)
        self.assertEqual(
            self.entries(tree),
            [
                self.entry(1, "R", "30.00", "1", "Flete"),
                self.entry(2, "D", "10.00", "1", short),
            ],
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoI1": "1020.00",
                f"{TOTALS}/TotalITBIS1": "183.60",
                f"{TOTALS}/MontoTotal": "1203.60",
            },
        )
        self.assertValidates(tree, "31")


class RoundTripCommon(AdjustmentCommon):
    """Setup of the round trips through the receiver (Q31): a buyer company,
    RNC 199009002, that receives e-CF. The tests run only where
    l10n_do_ecf_receiver is installed; `round_trip_tests` names them in the
    skip message."""

    round_trip_tests = "Acceptance test 40"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.receiver_installed = "l10n_do_ecf.received" in cls.env
        if not cls.receiver_installed:
            return
        data = cls.setup_other_company(name="Comprador Ficticio SRL")
        cls.buyer_company = data["company"]
        # Receiver R1: only an e-CF issuer with a certificate may receive.
        key_data, key, cert = make_certificate(
            serial_number="199009002", common_name="Comprador Ficticio SRL"
        )
        certificate = cls.env["certificate.certificate"].create(
            {
                "name": "Certificado de prueba del comprador",
                "content": base64.b64encode(key_data),
                "pkcs12_password": PASSWORD,
                "company_id": cls.buyer_company.id,
            }
        )
        cls.test_certificates[certificate.id] = (key, cert)
        cls.buyer_company.with_context(no_vat_validation=True).write(
            {
                "vat": "199009002",
                "street": "Calle Ficticia 2",
                "l10n_do_ecf_certificate_id": certificate.id,
                "l10n_do_ecf_start_date": "2026-01-01",
                "l10n_do_ecf_environment": "testecf",
            }
        )
        cls.buyer_company.l10n_do_ecf_enabled = True
        cls.buyer_company.write(
            {
                "l10n_do_ecf_rcv_enabled": True,
                "l10n_do_ecf_rcv_journal_id": data["default_journal_purchase"].id,
                "l10n_do_ecf_rcv_responsible_id": cls.env.user.id,
            }
        )
        cls.env["l10n_do_ecf.received.tax_map"]._fill_defaults(cls.buyer_company)
        cls.env.user.company_ids |= cls.buyer_company

    def setUp(self):
        super().setUp()
        if not self.receiver_installed:
            self.skipTest(
                f"{self.round_trip_tests}: cannot run without "
                "l10n_do_ecf_receiver, which is not installed in this database "
                "(Q31)."
            )

    def bill_of(self, move, buyer_rnc="199009002"):
        """Receiver R33-R45: the bill the receiver builds from `move`'s signed
        XML, received by the company whose RNC is the XML's RNCComprador."""
        data = self.signed_xml(move)
        root = etree.fromstring(data)
        self.assertEqual(root.findtext("Encabezado/Comprador/RNCComprador"), buyer_rnc)
        self.buyer_company.with_context(no_vat_validation=True).vat = buyer_rnc
        record = (
            self.env["l10n_do_ecf.received"]
            .sudo()
            ._create_from_inbound(
                self.buyer_company,
                root,
                data,
                hashlib.sha256(data).hexdigest(),
                "127.0.0.1",
            )
        )
        record.receipt_state = "received"
        record._create_bill()
        self.assertEqual(record.bill_state, "created", record.bill_error)
        self.assertNotIn(
            "totals_mismatch",
            record.reason_ids.mapped("code"),
            record.open_reasons_text,
        )
        return record.bill_id

    def adjustment_lines(self, bill):
        return [
            (line.price_subtotal, line.tax_ids.name)
            for line in bill.invoice_line_ids.filtered(
                lambda line: (line.l10n_do_ecf_rcv_line_key or "").startswith(
                    "adjustment:"
                )
            ).sorted("sequence")
        ]


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-06-15 12:00:00")
class TestEcfAdjustmentsRoundTrip(RoundTripCommon):
    """Acceptance 40 (R112, Q31): the receiver turns what this module sends into
    a bill without totals_mismatch. Runs only where l10n_do_ecf_receiver is
    installed."""

    def test_40_r112_round_trip_through_the_receiver(self):
        """R112, acceptance 40: tests 31 (type 31), 34, 35 and 36."""
        invoice = self.make_invoice(lines=self.lines_m(), type_code="31")
        bill = self.bill_of(invoice)
        self.assertEqual(
            self.adjustment_lines(bill),
            [
                (-100.0, "18% ITBIS"),
                (-50.0, "16% ITBIS"),
                (-20.0, "ITBIS Exempt"),
                (60.0, "18% ITBIS"),
            ],
        )
        self.assertAlmostEqual(bill.amount_untaxed, 1590.00)
        self.assertAlmostEqual(bill.amount_tax, 244.80)
        self.assertAlmostEqual(bill.amount_total, 1834.80)

        bill = self.bill_of(self._government_invoice(), buyer_rnc="199009053")
        self.assertEqual(
            sorted(self.adjustment_lines(bill)),
            sorted(
                [
                    (-3000.0, "18% ITBIS"),
                    (-250.0, "ITBIS Exempt"),
                    (1000.0, "18% ITBIS"),
                ]
            ),
        )
        self.assertAlmostEqual(bill.amount_untaxed, 62750.00)
        self.assertAlmostEqual(bill.amount_tax, 10440.00)
        self.assertAlmostEqual(bill.amount_total, 73190.00)

        usd = self.setup_other_currency("USD", rates=[("2026-01-01", 1 / 60.5)])
        foreign = self.make_invoice(
            currency=usd,
            type_code="31",
            lines=[
                self.line(
                    "Licencia anual", 1, 100.0, self.tax_18, product=self.service
                ),
                self.line("Descuento 10%", 1, -10.0, self.tax_18, marker=MARKER),
            ],
        )
        self.bill_of(foreign)

        included = self.tax_18.copy(
            {
                "name": "ITBIS 18 incluido",
                "price_include_override": "tax_included",
                "l10n_do_ecf_billing_indicator": "1",
            }
        )
        self.bill_of(
            self.make_invoice(
                type_code="31",
                lines=[
                    self.line("Abanico", 1, 1180.0, included),
                    self.line("Descuento", 1, -118.0, included, product=self.desc),
                ],
            )
        )
