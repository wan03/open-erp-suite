"""Notes, references and modification codes (spec R115-R130, acceptance tests
41-49): credit and debit notes on the company's own documents of types 41, 43 and
47, the 30-day rule, the open balance, and CodigoModificacion 5."""

import os

from freezegun import freeze_time
from lxml import etree

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import file_path

from ..const import XSD_FILES
from ..tools import xmltools
from .common import EcfCommon

ID_DOC = "Encabezado/IdDoc"
BUYER = "Encabezado/Comprador"
TOTALS = "Encabezado/Totales"
ITEM = "DetallesItems/Item"
REFERENCE = "InformacionReferencia"
TAX_CREDIT_REASON = "Sustituida por factura de crédito fiscal"


def _spec_xsd_path(key):
    """The copy of DGII's XSD under specs/l10n_do_ecf/xsd, the oracle the issue
    names (the patched copy where there is one); None when the repository's
    specs folder is not next to the module."""
    module = os.path.dirname(file_path("l10n_do_ecf/__manifest__.py"))
    folder = os.path.join(os.path.dirname(module), "specs", "l10n_do_ecf", "xsd")
    for sub in ("patched", "dgii"):
        path = os.path.join(folder, sub, XSD_FILES[key])
        if os.path.exists(path):
            return path
    return None


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-09-30 12:00:00")
class TestEcfNotes(EcfCommon):
    """Common setup of acceptance tests 41-50: DGII's pre-certification ranges
    (R93), the purchase taxes P18, PEX, RIT, RISR and R27, partners S, F, P and U,
    and documents B41, B43 and B47 (built by the tests that need them)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.l10n_do_ecf_action_create_precertification_ranges()
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.p18 = ref("tax_18_purch_serv")
        cls.pex = ref("tax_0_purch")
        cls.rit = ref("ret_100_tax_nonformal")
        cls.risr = ref("ret_15_income_person")
        cls.r27 = ref("ret_27_income_remittance")
        cls.t18 = cls.tax_18
        cls.ex = cls.tax_exempt
        Partner = cls.env["res.partner"].with_context(no_vat_validation=True)
        do = cls.env.ref("base.do")
        cls.partner_s = Partner.create(
            {
                "name": "Juan Pérez Ficticio",
                "vat": "00100000002",
                "country_id": do.id,
                "property_account_position_id": ref("position_nonformal").id,
            }
        )
        cls.partner_f = Partner.create(
            {
                "name": "Foreign Consulting LLC",
                "vat": "US123456789",
                "country_id": cls.env.ref("base.us").id,
                "is_company": True,
                "property_account_position_id": ref("position_exterior").id,
            }
        )
        cls.partner_p = Partner.create({"name": "Peaje Ficticio"})
        cls.partner_u = Partner.create(
            {
                "name": "Suplidor Uno SRL",
                "vat": "131000002",
                "country_id": do.id,
                "is_company": True,
            }
        )
        cls.partner_c = cls.partner_b  # "Consumidor Ficticio", no tax ID
        cls.desc = cls.env["product.product"].create(
            {
                "name": "Descuento",
                "type": "service",
                "l10n_do_ecf_adjustment_kind": "discount",
            }
        )

    def setUp(self):
        super().setUp()
        self.products = {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def named_product(self, name, service=True):
        if name not in self.products:
            self.products[name] = self.env["product.product"].create(
                {"name": name, "type": "service" if service else "consu"}
            )
        return self.products[name]

    def line(self, name, quantity, price, taxes, service=True, **values):
        return {
            "product_id": self.named_product(name, service).id,
            "name": name,
            "quantity": quantity,
            "price_unit": price,
            "tax_ids": taxes,
            **values,
        }

    def bill(self, partner, date, lines, type_code=None, **kwargs):
        return self.make_invoice(
            partner=partner,
            move_type="in_invoice",
            journal=self.purchase_journal,
            date=date,
            lines=lines,
            type_code=type_code,
            **kwargs,
        )

    def b41(self, **kwargs):
        bill = self.bill(
            self.partner_s,
            "2026-08-03",
            [
                self.line(
                    "Servicio de jardinería",
                    1,
                    10000.0,
                    self.p18 | self.rit | self.risr,
                )
            ],
            **kwargs,
        )
        if bill.state == "posted":
            self.assertEqual(bill.name, "E410000000001")
            self.assertAlmostEqual(bill.amount_total, 8500.0)
            self.assertXmlValues(
                self.xml_tree(bill),
                {
                    f"{TOTALS}/MontoTotal": "11800.00",
                    f"{TOTALS}/TotalITBISRetenido": "1800.00",
                    f"{TOTALS}/TotalISRRetencion": "1500.00",
                },
            )
        return bill

    def b43(self):
        bill = self.bill(
            self.partner_p,
            "2026-08-05",
            [
                self.line("Peaje autopista", 4, 100.0, self.pex),
                self.line("Parqueo", 1, 150.0, self.pex),
            ],
            type_code="43",
        )
        self.assertEqual(bill.name, "E430000000001")
        self.assertXmlValues(
            self.xml_tree(bill),
            {f"{TOTALS}/MontoExento": "550.00", f"{TOTALS}/MontoTotal": "550.00"},
        )
        return bill

    def b47(self):
        bill = self.bill(
            self.partner_f,
            "2026-08-03",
            [self.line("Consultoría remota", 1, 50000.0, self.pex | self.r27)],
        )
        self.assertEqual(bill.name, "E470000000001")
        self.assertXmlValues(
            self.xml_tree(bill),
            {
                f"{TOTALS}/MontoTotal": "50000.00",
                f"{ITEM}/Retencion/MontoISRRetenido": "13500.00",
            },
        )
        return bill

    def reverse(self, move, date, reason=None, modify=False, **values):
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create(
                {
                    "date": date,
                    "reason": reason,
                    "journal_id": move.journal_id.id,
                    **values,
                }
            )
        )
        action = wizard.modify_moves() if modify else wizard.refund_moves()
        if modify:
            return wizard.new_move_ids
        return self.env["account.move"].browse(action["res_id"])

    def debit(self, move, date, reason, copy_lines=False):
        wizard = (
            self.env["account.debit.note"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create({"date": date, "reason": reason, "copy_lines": copy_lines})
        )
        return self.env["account.move"].browse(wizard.create_debit()["res_id"])

    def add_line(self, move, values):
        values = dict(values)
        taxes = values.pop("tax_ids")
        values["tax_ids"] = [Command.set(taxes.ids)]
        move.write({"invoice_line_ids": [Command.create(values)]})

    def drop_line(self, move, name):
        line = move.invoice_line_ids.filtered(lambda line: line.name == name)
        self.assertTrue(line, name)
        move.write({"invoice_line_ids": [Command.delete(line.id)]})

    def post(self, move, send=False):
        move.with_context(l10n_do_ecf_no_send=not send).action_post()
        if send:
            self.run_postcommit()
        return move

    def assertValidates(self, tree, key):
        """Every e-CF validates against the shipped XSD and against the copy of
        DGII's XSD under specs/ (issue #98)."""
        self.assertEqual(xmltools.validate(tree, key), [])
        path = _spec_xsd_path(key)
        if path:
            with open(path, "rb") as xsd_file:
                schema = etree.XMLSchema(etree.parse(xsd_file))
            self.assertTrue(schema.validate(tree), str(schema.error_log))

    def assertChildren(self, tree, path, tags):
        node = tree.find(path)
        self.assertIsNotNone(node, path)
        self.assertEqual([child.tag for child in node], tags, path)

    def assertRefused(self, move, *texts):
        """R130: posting stops before a number is taken; the message names each
        of `texts` (plain strings)."""
        ranges = self.env["l10n_do_ecf.range"].search(
            [("company_id", "=", self.company.id)]
        )
        before = {r.id: r.next_number for r in ranges}
        with self.assertRaises(UserError) as caught, self.env.cr.savepoint():
            move.with_context(l10n_do_ecf_no_send=True).action_post()
        message = str(caught.exception)
        for text in texts:
            self.assertIn(text, message)
        self.env.invalidate_all()
        self.assertEqual(move.state, "draft")
        self.assertFalse(move.l10n_do_ecf_document_ids)
        self.assertFalse(move.l10n_do_ecf_encf)
        self.assertEqual({r.id: r.next_number for r in ranges}, before)
        return message

    def assertNoBuyerTraffic(self):
        """R67, R118.6: no directory call and nothing sent to a buyer."""
        operations = self.fake.operations()
        self.assertNotIn("directory", operations)
        self.assertFalse([op for op in operations if op.startswith("buyer_")])

    def _html(self, move):
        html, _type = self.env["ir.actions.report"]._render_qweb_html(
            "account.account_invoices", move.ids
        )
        return html.decode()

    # ------------------------------------------------------------------
    # Acceptance 41: credit note on a purchase (41)
    # ------------------------------------------------------------------

    def test_41_credit_note_on_purchase(self):
        """R8, R115-R118, R117.1, R120, R123, R125, acceptance 41."""
        bill = self.b41()
        note = self.reverse(bill, "2026-08-20", "Servicio no prestado")
        self.assertEqual(note.move_type, "in_refund")
        self.assertEqual(note.l10n_latam_document_type_id.code, "34")
        self.assertEqual(note.partner_id, self.partner_s)
        self.assertEqual(note.invoice_line_ids.tax_ids, self.p18 | self.rit | self.risr)
        self.assertEqual(note.l10n_do_ecf_modification_code, "1")
        self.post(note, send=True)
        self.assertEqual(note.name, "E340000000001")
        self.assertEqual(note.l10n_do_ecf_state, "accepted")
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "34",
                f"{ID_DOC}/IndicadorNotaCredito": "0",
                f"{ID_DOC}/IndicadorMontoGravado": "0",
                f"{ID_DOC}/TipoIngresos": "01",
                f"{ID_DOC}/TipoPago": "1",
                f"{ID_DOC}/FechaVencimientoSecuencia": None,
                "Encabezado/Emisor/CodigoVendedor": None,
                f"{BUYER}/RNCComprador": "00100000002",
                f"{BUYER}/RazonSocialComprador": "Juan Pérez Ficticio",
                f"{ITEM}/IndicadorFacturacion": "1",
                f"{ITEM}/Retencion/IndicadorAgenteRetencionoPercepcion": "1",
                f"{ITEM}/Retencion/MontoITBISRetenido": "1800.00",
                f"{ITEM}/Retencion/MontoISRRetenido": "1500.00",
                f"{ITEM}/IndicadorBienoServicio": "2",
                f"{ITEM}/MontoItem": "10000.00",
                f"{TOTALS}/MontoGravadoI1": "10000.00",
                f"{TOTALS}/TotalITBIS1": "1800.00",
                f"{TOTALS}/MontoTotal": "11800.00",
                f"{TOTALS}/TotalITBISRetenido": "1800.00",
                f"{TOTALS}/TotalISRRetencion": "1500.00",
                f"{REFERENCE}/NCFModificado": "E410000000001",
                f"{REFERENCE}/FechaNCFModificado": "03-08-2026",
                f"{REFERENCE}/CodigoModificacion": "1",
                f"{REFERENCE}/RazonModificacion": "Servicio no prestado",
            },
        )
        self.assertChildren(tree, BUYER, ["RNCComprador", "RazonSocialComprador"])
        self.assertEqual(len(tree.findall(ITEM)), 1)
        self.assertValidates(tree, "34")
        self.assertNoBuyerTraffic()
        document = note.l10n_do_ecf_document_id
        self.assertEqual(document.delivery_state, "not_applicable")
        # R129, R75: what l10n_do_dgii_formats reads per note.
        self.assertEqual(
            (
                document.ecf_type,
                document.encf,
                document.modified_ncf,
                document.modification_code,
                document.base_type,
                document.total_text,
            ),
            ("34", "E340000000001", "E410000000001", "1", "41", "11800.00"),
        )

    # ------------------------------------------------------------------
    # Acceptance 42: debit note on a purchase (41)
    # ------------------------------------------------------------------

    def test_42_debit_note_on_purchase(self):
        """R115, R117.3, R118, R120, acceptance 42."""
        bill = self.b41()
        debit = self.debit(bill, "2026-08-25", "Trabajo adicional")
        self.assertEqual(debit.move_type, "in_invoice")
        self.assertEqual(debit.debit_origin_id, bill)
        self.assertEqual(debit.l10n_latam_document_type_id.code, "33")
        self.assertFalse(debit.invoice_line_ids)
        self.add_line(
            debit,
            self.line(
                "Materiales adicionales", 1, 2000.0, self.p18 | self.rit | self.risr
            ),
        )
        self.assertEqual(debit.l10n_do_ecf_modification_code, "3")
        for code in ("1", "2"):
            debit.l10n_do_ecf_modification_code = code
            self.assertRefused(debit, "33", f"code {code}")
        debit.l10n_do_ecf_modification_code = "3"
        self.post(debit, send=True)
        self.assertEqual(debit.name, "E330000000001")
        tree = self.xml_tree(debit)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "33",
                f"{ID_DOC}/FechaVencimientoSecuencia": "31-12-2028",
                f"{ID_DOC}/IndicadorNotaCredito": None,
                f"{ID_DOC}/TipoIngresos": "01",
                "Encabezado/Emisor/CodigoVendedor": None,
                f"{BUYER}/RNCComprador": "00100000002",
                f"{BUYER}/RazonSocialComprador": "Juan Pérez Ficticio",
                f"{ITEM}/Retencion/IndicadorAgenteRetencionoPercepcion": "1",
                f"{ITEM}/Retencion/MontoITBISRetenido": "360.00",
                f"{ITEM}/Retencion/MontoISRRetenido": "300.00",
                f"{TOTALS}/MontoGravadoI1": "2000.00",
                f"{TOTALS}/TotalITBIS1": "360.00",
                f"{TOTALS}/MontoTotal": "2360.00",
                f"{TOTALS}/TotalITBISRetenido": "360.00",
                f"{TOTALS}/TotalISRRetencion": "300.00",
                f"{REFERENCE}/NCFModificado": "E410000000001",
                f"{REFERENCE}/FechaNCFModificado": "03-08-2026",
                f"{REFERENCE}/CodigoModificacion": "3",
                f"{REFERENCE}/RazonModificacion": "Trabajo adicional",
            },
        )
        self.assertChildren(tree, BUYER, ["RNCComprador", "RazonSocialComprador"])
        self.assertValidates(tree, "33")
        self.assertNoBuyerTraffic()

    # ------------------------------------------------------------------
    # Acceptance 43: notes on minor expenses (43)
    # ------------------------------------------------------------------

    def test_43_notes_on_minor_expenses(self):
        """R115, R118, R120, R125, acceptance 43.1-43.3."""
        bill = self.b43()
        # 43.1: partial credit note, default code 3.
        note = self.reverse(bill, "2026-08-10")
        self.assertEqual(note.l10n_latam_document_type_id.code, "34")
        self.drop_line(note, "Peaje autopista")
        self.assertEqual(note.l10n_do_ecf_modification_code, "3")
        self.post(note)
        self.assertEqual(note.name, "E340000000001")
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                BUYER: None,
                f"{ID_DOC}/IndicadorNotaCredito": "0",
                f"{ID_DOC}/IndicadorMontoGravado": None,
                f"{ITEM}/NombreItem": "Parqueo",
                f"{ITEM}/IndicadorFacturacion": "4",
                f"{TOTALS}/MontoExento": "150.00",
                f"{TOTALS}/MontoTotal": "150.00",
                f"{REFERENCE}/NCFModificado": "E430000000001",
                f"{REFERENCE}/FechaNCFModificado": "05-08-2026",
                f"{REFERENCE}/CodigoModificacion": "3",
            },
        )
        self.assertEqual(len(tree.findall(ITEM)), 1)
        self.assertValidates(tree, "34")
        # 43.2: the open balance is now 400.00.
        second = self.reverse(bill, "2026-08-11")
        self.assertEqual(len(second.invoice_line_ids), 2)
        second.l10n_do_ecf_modification_code = "1"
        self.assertRefused(second, "400.00", "550.00")
        self.drop_line(second, "Parqueo")
        self.assertEqual(second.l10n_do_ecf_modification_code, "1")
        self.post(second)
        self.assertEqual(second.name, "E340000000002")
        tree = self.xml_tree(second)
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoTotal": "400.00",
                f"{REFERENCE}/CodigoModificacion": "1",
            },
        )
        self.assertValidates(tree, "34")
        third = self.reverse(bill, "2026-08-11")
        self.drop_line(third, "Parqueo")
        third.invoice_line_ids.write({"quantity": 1, "price_unit": 10.0})
        self.assertRefused(third, "0.00", "10.00")
        # 43.3: debit note.
        debit = self.debit(bill, "2026-08-12", "Peaje adicional")
        self.assertEqual(debit.l10n_latam_document_type_id.code, "33")
        self.add_line(debit, self.line("Peaje autopista", 1, 100.0, self.pex))
        self.post(debit)
        self.assertEqual(debit.name, "E330000000001")
        tree = self.xml_tree(debit)
        self.assertXmlValues(
            tree,
            {
                BUYER: None,
                f"{TOTALS}/MontoExento": "100.00",
                f"{REFERENCE}/NCFModificado": "E430000000001",
                f"{REFERENCE}/CodigoModificacion": "3",
            },
        )
        self.assertValidates(tree, "33")

    def test_43_4_line_rules_of_base_43(self):
        """R118.2, R130, acceptance 43.4: each refusal names the line and base
        type 43."""
        bill = self.b43()
        note = self.reverse(bill, "2026-08-10")
        self.drop_line(note, "Peaje autopista")
        note.invoice_line_ids.tax_ids = self.p18
        message = self.assertRefused(note, "Parqueo", "43")
        self.assertIn("exempt", message)
        note.invoice_line_ids.tax_ids = self.pex
        self.add_line(
            note,
            {
                "product_id": self.desc.id,
                "name": "Descuento",
                "quantity": 1,
                "price_unit": -10.0,
                "tax_ids": self.pex,
            },
        )
        self.assertRefused(note, "Descuento", "43")
        self.drop_line(note, "Descuento")
        note.invoice_line_ids.discount = 10.0
        self.assertRefused(note, "Parqueo", "43", "discount")
        note.invoice_line_ids.discount = 0.0
        self.post(note)
        self.assertValidates(self.xml_tree(note), "34")

    # ------------------------------------------------------------------
    # Acceptance 44: notes on a payment abroad (47)
    # ------------------------------------------------------------------

    def test_44_notes_on_payment_abroad(self):
        """R115, R118, R123, acceptance 44."""
        bill = self.b47()
        # 44.1: 43 days later, partial credit note.
        note = self.reverse(bill, "2026-09-15")
        self.assertEqual(note.l10n_latam_document_type_id.code, "34")
        self.assertEqual(note.invoice_line_ids.tax_ids, self.pex | self.r27)
        note.invoice_line_ids.write({"quantity": 1, "price_unit": 10000.0})
        self.assertEqual(note.l10n_do_ecf_modification_code, "3")
        self.post(note)
        self.assertEqual(note.name, "E340000000001")
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/IndicadorNotaCredito": "1",
                f"{BUYER}/IdentificadorExtranjero": "US123456789",
                f"{BUYER}/RazonSocialComprador": "Foreign Consulting LLC",
                f"{ITEM}/IndicadorFacturacion": "4",
                f"{ITEM}/IndicadorBienoServicio": "2",
                f"{ITEM}/Retencion/IndicadorAgenteRetencionoPercepcion": "1",
                f"{ITEM}/Retencion/MontoITBISRetenido": None,
                f"{ITEM}/Retencion/MontoISRRetenido": "2700.00",
                f"{TOTALS}/MontoExento": "10000.00",
                f"{TOTALS}/MontoTotal": "10000.00",
                f"{TOTALS}/TotalISRRetencion": "2700.00",
                f"{TOTALS}/TotalITBISRetenido": None,
            },
        )
        self.assertChildren(
            tree, BUYER, ["IdentificadorExtranjero", "RazonSocialComprador"]
        )
        self.assertValidates(tree, "34")
        url = note._l10n_do_ecf_qr_url(note.l10n_do_ecf_document_id)
        self.assertNotIn("RncComprador", url)
        # 44.2: debit note.
        debit = self.debit(bill, "2026-08-20", "Horas adicionales")
        self.add_line(
            debit, self.line("Consultoría remota", 1, 5000.0, self.pex | self.r27)
        )
        self.post(debit)
        self.assertEqual(debit.name, "E330000000001")
        tree = self.xml_tree(debit)
        self.assertXmlValues(
            tree,
            {
                f"{BUYER}/IdentificadorExtranjero": "US123456789",
                f"{BUYER}/RazonSocialComprador": "Foreign Consulting LLC",
                f"{ITEM}/IndicadorFacturacion": "4",
                f"{ITEM}/IndicadorBienoServicio": "2",
                f"{ITEM}/Retencion/MontoITBISRetenido": None,
                f"{ITEM}/Retencion/MontoISRRetenido": "1350.00",
                f"{TOTALS}/MontoTotal": "5000.00",
            },
        )
        self.assertChildren(
            tree, BUYER, ["IdentificadorExtranjero", "RazonSocialComprador"]
        )
        self.assertValidates(tree, "33")
        url = debit._l10n_do_ecf_qr_url(debit.l10n_do_ecf_document_id)
        self.assertNotIn("RncComprador", url)
        # 44.3: base 47 needs ISR withheld on every line.
        third = self.reverse(bill, "2026-08-21")
        third.invoice_line_ids.write(
            {
                "quantity": 1,
                "price_unit": 1000.0,
                "tax_ids": [Command.set(self.pex.ids)],
            }
        )
        self.assertRefused(third, "Consultoría remota", "47", "ISR")

    # ------------------------------------------------------------------
    # Acceptance 45: the 30-day rule
    # ------------------------------------------------------------------

    def _invoice_45(self):
        invoice = self.make_invoice(
            date="2026-06-01",
            lines=[self.line("Resma de papel", 10, 100.0, self.t18, service=False)],
        )
        self.assertEqual(invoice.name, "E310000000001")
        self.assertXmlValues(
            self.xml_tree(invoice), {f"{TOTALS}/MontoTotal": "1180.00"}
        )
        return invoice

    def test_45_1_thirty_days(self):
        """R123, R120, acceptance 45.1: 30 days later the ITBIS is credited."""
        invoice = self._invoice_45()
        note = self.reverse(invoice, "2026-07-01")
        self.assertEqual(note.invoice_line_ids.tax_ids, self.t18)
        self.assertEqual(note.l10n_do_ecf_modification_code, "1")
        self.post(note)
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/IndicadorNotaCredito": "0",
                f"{TOTALS}/MontoGravadoI1": "1000.00",
                f"{TOTALS}/TotalITBIS1": "180.00",
                f"{TOTALS}/MontoTotal": "1180.00",
            },
        )
        self.assertValidates(tree, "34")

    def test_45_2_after_thirty_days(self):
        """R123, R124, R120, acceptance 45.2 and 45.3."""
        invoice = self._invoice_45()
        note = self.reverse(invoice, "2026-07-02")
        line = note.invoice_line_ids
        self.assertFalse(line.tax_ids)
        self.assertAlmostEqual(line.price_unit, 100.0)
        logged = note.message_ids.filtered(lambda m: "Resma de papel" in (m.body or ""))
        self.assertTrue(logged, "R124: the chatter lists the line changed")
        self.assertEqual(note.l10n_do_ecf_modification_code, "3")
        # 45.3: code 1 needs the open balance.
        note.l10n_do_ecf_modification_code = "1"
        self.assertRefused(note, "1180.00", "1000.00")
        note.l10n_do_ecf_modification_code = "3"
        # 45.3: the ITBIS cannot come back after 30 days.
        line.tax_ids = self.t18
        self.assertRefused(note, "Resma de papel", "01-06-2026", "02-07-2026")
        line.tax_ids = False
        note.l10n_do_ecf_modification_code = "3"
        self.post(note)
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/IndicadorNotaCredito": "1",
                f"{ID_DOC}/IndicadorMontoGravado": None,
                f"{ITEM}/IndicadorFacturacion": "4",
                f"{ITEM}/MontoItem": "1000.00",
                f"{TOTALS}/MontoExento": "1000.00",
                f"{TOTALS}/MontoTotal": "1000.00",
                f"{TOTALS}/MontoGravadoTotal": None,
                f"{TOTALS}/MontoGravadoI1": None,
                f"{TOTALS}/TotalITBIS": None,
                f"{TOTALS}/TotalITBIS1": None,
                f"{REFERENCE}/CodigoModificacion": "3",
            },
        )
        self.assertValidates(tree, "34")

    def test_45_4_price_included(self):
        """R124, acceptance 45.4: a tax included in the price is taken out."""
        included = self.tax_18.copy(
            {"name": "ITBIS 18 incl", "price_include_override": "tax_included"}
        )
        invoice = self.make_invoice(
            date="2026-06-01",
            lines=[self.line("Abanico", 1, 1180.0, included, service=False)],
        )
        note = self.reverse(invoice, "2026-07-15")
        line = note.invoice_line_ids
        self.assertFalse(line.tax_ids)
        self.assertAlmostEqual(line.price_unit, 1000.0)
        self.post(note)
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/IndicadorNotaCredito": "1",
                f"{TOTALS}/MontoExento": "1000.00",
                f"{TOTALS}/MontoTotal": "1000.00",
            },
        )
        self.assertValidates(tree, "34")

    # ------------------------------------------------------------------
    # Acceptance 46: received notes stay received
    # ------------------------------------------------------------------

    def test_46_received_notes(self):
        """R116, R115, R130, acceptance 46."""
        # An e-CF of the same journal comes first: received documents never
        # continue its numbering.
        self.b41()
        bill = self.bill(
            self.partner_u,
            "2026-08-03",
            [self.line("Papel", 1, 1000.0, self.p18, service=False)],
            post=False,
        )
        self.assertFalse(bill.l10n_latam_document_type_id)
        self.post(bill)
        self.assertEqual(bill.state, "posted")
        self.assertTrue(bill.name and bill.name != "/")
        self.assertFalse(bill.name.startswith("E"), bill.name)
        self.assertFalse(bill.l10n_do_ecf_document_ids)
        note = self.reverse(bill, "2026-08-10")
        self.assertEqual(note.move_type, "in_refund")
        self.assertFalse(note.l10n_latam_document_type_id)
        self.assertFalse(note.l10n_latam_available_document_type_ids)
        self.post(note)
        self.assertEqual(note.state, "posted")
        self.assertFalse(note.name.startswith("E"), note.name)
        self.assertFalse(note.l10n_do_ecf_encf)
        self.assertFalse(note.l10n_do_ecf_document_ids)
        debit = self.debit(bill, "2026-08-12", "Flete", copy_lines=True)
        self.assertFalse(debit.l10n_latam_document_type_id)
        self.assertFalse(debit.l10n_latam_available_document_type_ids)
        self.post(debit)
        self.assertEqual(debit.state, "posted")
        self.assertFalse(debit.l10n_do_ecf_document_ids)
        by_hand = self.make_invoice(
            partner=self.partner_u,
            move_type="in_refund",
            journal=self.purchase_journal,
            date="2026-08-15",
            lines=[self.line("Papel", 1, 100.0, self.p18, service=False)],
        )
        self.assertEqual(by_hand.state, "posted")
        self.assertFalse(by_hand.l10n_do_ecf_document_ids)
        self.assertFalse(
            {bill.name, note.name, debit.name, by_hand.name} & {"/", False}
        )
        self.assertEqual(self.fake.calls, [])
        own = self.make_invoice(
            partner=self.partner_u,
            move_type="in_refund",
            journal=self.purchase_journal,
            date="2026-08-15",
            type_code="34",
            lines=[self.line("Papel", 1, 100.0, self.p18, service=False)],
            post=False,
            l10n_do_ecf_modified_ncf="E310000000077",
            l10n_do_ecf_modified_date="2026-08-01",
            l10n_do_ecf_modification_code="3",
        )
        self.assertRefused(own, "E310000000077", "41, 43", "47")
        customer = self.make_invoice(
            partner=self.partner_s,
            move_type="out_refund",
            date="2026-08-15",
            lines=[self.line("Papel", 1, 100.0, self.t18, service=False)],
            post=False,
            l10n_do_ecf_modified_ncf="E410000000001",
            l10n_do_ecf_modified_date="2026-08-03",
            l10n_do_ecf_modification_code="3",
        )
        self.assertEqual(customer.l10n_latam_document_type_id.code, "34")
        self.assertRefused(customer, "E410000000001", "41")

    # ------------------------------------------------------------------
    # Acceptance 47: references
    # ------------------------------------------------------------------

    def test_47_1_rejected_origin(self):
        """R122, acceptance 47.1: no note on a document DGII rejected."""
        self.fake.status.append(
            {"codigo": 2, "estado": "Rechazado", "secuenciaUtilizada": True}
        )
        bill = self.b41(send=True)
        self.assertEqual(bill.l10n_do_ecf_state, "rejected")
        note = self.reverse(bill, "2026-08-20")
        self.assertRefused(note, "E410000000001", "rejected")

    def test_47_2_same_acquirer(self):
        """R121, acceptance 47.2: the note's partner is the origin's."""
        bill = self.b41()
        note = self.reverse(bill, "2026-08-20")
        note.partner_id = self.partner_p
        self.assertRefused(note, "Juan Pérez Ficticio", "Peaje Ficticio")

    def test_47_3_notes_on_credit_notes(self):
        """R117.4, R119, R115, acceptance 47.3."""
        invoice = self.make_invoice(date="2026-08-01", send=True)
        self.assertEqual(invoice.l10n_do_ecf_state, "accepted")
        note = self.reverse(invoice, "2026-08-05")
        self.post(note)
        self.assertEqual(note.name, "E340000000001")
        again = self.reverse(note, "2026-08-07")
        self.assertEqual(again.move_type, "out_invoice")
        self.assertEqual(again.l10n_latam_document_type_id.code, "31")
        self.assertFalse(again.l10n_do_ecf_modified_ncf)
        self.assertFalse(again.l10n_do_ecf_modification_code)
        self.post(again)
        tree = self.xml_tree(again)
        self.assertXmlValues(tree, {REFERENCE: None, f"{ID_DOC}/TipoeCF": "31"})
        self.assertValidates(tree, "31")
        debit = self.debit(note, "2026-08-08", "Cargo", copy_lines=True)
        self.assertEqual(debit.l10n_latam_document_type_id.code, "33")
        self.assertRefused(debit, "E340000000001", "34")

    def test_47_4_credit_note_on_debit_note(self):
        """R115, acceptance 47.4: a 34 on a 33 recorded in Odoo."""
        invoice = self.make_invoice(date="2026-08-01")
        debit = self.debit(invoice, "2026-08-03", "Intereses", copy_lines=True)
        self.post(debit)
        self.assertEqual(debit.name, "E330000000001")
        note = self.reverse(debit, "2026-08-05")
        self.assertEqual(note.l10n_latam_document_type_id.code, "34")
        self.assertEqual(note.l10n_do_ecf_modified_ncf, "E330000000001")
        self.post(note)
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                f"{REFERENCE}/NCFModificado": "E330000000001",
                f"{BUYER}/RNCComprador": "131000002",
                f"{BUYER}/RazonSocialComprador": "Comprador Ficticio SRL",
            },
        )
        self.assertValidates(tree, "34")
        self.assertEqual(note.l10n_do_ecf_document_id.base_type, "31")

    def test_47_5_reference_by_hand(self):
        """R119, R123, acceptance 47.5."""
        note = self.make_invoice(
            move_type="out_refund",
            date="2026-08-15",
            lines=[self.line("Ajuste de precio", 1, 500.0, self.ex)],
            post=False,
            l10n_do_ecf_modified_ncf="B0100000456",
            l10n_do_ecf_modified_date="2026-01-10",
            l10n_do_ecf_modification_code="3",
        )
        note.l10n_do_ecf_other_rnc = "13100009"
        self.assertRefused(note, "13100009")
        note.l10n_do_ecf_other_rnc = "131000001"
        self.assertRefused(note, "131000001")
        note.l10n_do_ecf_other_rnc = "131000099"
        note.l10n_do_ecf_modified_date = "2026-08-16"
        self.assertRefused(note, "16-08-2026", "15-08-2026")
        note.l10n_do_ecf_modified_date = "2026-01-10"
        self.post(note)
        tree = self.xml_tree(note)
        self.assertChildren(
            tree,
            REFERENCE,
            [
                "NCFModificado",
                "RNCOtroContribuyente",
                "FechaNCFModificado",
                "CodigoModificacion",
            ],
        )
        self.assertXmlValues(
            tree,
            {
                f"{REFERENCE}/NCFModificado": "B0100000456",
                f"{REFERENCE}/RNCOtroContribuyente": "131000099",
                f"{REFERENCE}/FechaNCFModificado": "10-01-2026",
                f"{REFERENCE}/CodigoModificacion": "3",
                f"{ID_DOC}/IndicadorNotaCredito": "1",
            },
        )
        self.assertValidates(tree, "34")
        # Not on a note whose origin is in Odoo (it is the company's own).
        invoice = self.make_invoice(date="2026-08-01")
        from_odoo = self.reverse(invoice, "2026-08-05")
        from_odoo.l10n_do_ecf_other_rnc = "131000099"
        self.assertRefused(from_odoo, "131000099")

    def test_47_6_codes_4_and_5_on_credit_notes(self):
        """R120, acceptance 47.6."""
        invoice = self.make_invoice(date="2026-08-01")
        note = self.reverse(invoice, "2026-08-05")
        for code in ("4", "5"):
            note.l10n_do_ecf_modification_code = code
            self.assertRefused(note, "34", f"code {code}")

    # ------------------------------------------------------------------
    # Acceptance 48: the credited total uses MontoTotal
    # ------------------------------------------------------------------

    def test_48_open_balance_uses_monto_total(self):
        """R125, acceptance 48."""
        bill = self.b41()
        first = self.reverse(bill, "2026-08-20")
        first.invoice_line_ids.price_unit = 6000.0
        self.assertAlmostEqual(first.amount_total, 5100.0)
        self.assertEqual(first.l10n_do_ecf_modification_code, "3")
        self.post(first)
        self.assertXmlValues(
            self.xml_tree(first), {f"{TOTALS}/MontoTotal": "7080.00"}
        )
        second = self.reverse(bill, "2026-08-21")
        second.invoice_line_ids.price_unit = 5000.0
        self.assertAlmostEqual(second.amount_total, 4250.0)
        self.assertRefused(second, "5900.00", "4720.00")
        second.invoice_line_ids.price_unit = 4000.0
        self.assertEqual(second.l10n_do_ecf_modification_code, "1")
        self.post(second)
        tree = self.xml_tree(second)
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoTotal": "4720.00",
                f"{REFERENCE}/CodigoModificacion": "1",
            },
        )
        self.assertValidates(tree, "34")

    # ------------------------------------------------------------------
    # Acceptance 49: code 5
    # ------------------------------------------------------------------

    def _consumer_invoice(self, date="2026-08-10"):
        return self.make_invoice(
            partner=self.partner_c,
            date=date,
            lines=[self.line("Almuerzo ejecutivo", 2, 400.0, self.t18)],
            send=True,
        )

    def test_49_code_5(self):
        """R126, R127, R80, acceptance 49."""
        consumer = self._consumer_invoice()
        self.assertEqual(consumer.name, "E320000000001")
        self.assertEqual(consumer.l10n_do_ecf_state, "accepted")
        self.assertTrue(consumer.l10n_do_ecf_document_id.is_rfce)
        self.assertEqual(consumer.l10n_do_ecf_document_id.total_text, "944.00")
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=consumer.ids)
            .create({"date": "2026-08-12", "journal_id": consumer.journal_id.id})
        )
        self.assertTrue(wizard.l10n_do_ecf_tax_credit_available)
        wizard.l10n_do_ecf_tax_credit_invoice = True
        wizard.l10n_do_ecf_tax_credit_partner_id = self.partner_a
        with self.assertRaises(UserError), self.env.cr.savepoint():
            wizard.refund_moves()
        wizard.modify_moves()
        note = self.env["account.move"].search(
            [("reversed_entry_id", "=", consumer.id)]
        )
        copy = wizard.new_move_ids
        # 49.1: the credit note is posted at once.
        self.assertEqual(note.state, "posted")
        self.assertEqual(note.name, "E340000000001")
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                f"{REFERENCE}/NCFModificado": "E320000000001",
                f"{REFERENCE}/FechaNCFModificado": "10-08-2026",
                f"{REFERENCE}/CodigoModificacion": "1",
                f"{REFERENCE}/RazonModificacion": TAX_CREDIT_REASON,
                f"{ID_DOC}/IndicadorNotaCredito": "0",
                f"{TOTALS}/MontoTotal": "944.00",
                f"{BUYER}/RNCComprador": None,
            },
        )
        self.assertValidates(tree, "34")
        # 49.2: the draft tax-credit invoice.
        self.assertEqual(copy.state, "draft")
        self.assertEqual(copy.move_type, "out_invoice")
        self.assertEqual(copy.partner_id, self.partner_a)
        self.assertEqual(copy.l10n_latam_document_type_id.code, "31")
        self.assertEqual(copy.invoice_line_ids.mapped("name"), ["Almuerzo ejecutivo"])
        self.assertEqual(
            (
                copy.l10n_do_ecf_modified_ncf,
                str(copy.l10n_do_ecf_modified_date),
                copy.l10n_do_ecf_modification_code,
            ),
            ("E320000000001", "2026-08-10", "5"),
        )
        copy.invoice_date = "2026-08-12"
        self.post(copy)
        self.assertEqual(copy.name, "E310000000001")
        tree = self.xml_tree(copy)
        self.assertChildren(
            tree,
            REFERENCE,
            ["NCFModificado", "FechaNCFModificado", "CodigoModificacion"],
        )
        self.assertXmlValues(
            tree,
            {
                f"{REFERENCE}/NCFModificado": "E320000000001",
                f"{REFERENCE}/FechaNCFModificado": "10-08-2026",
                f"{REFERENCE}/CodigoModificacion": "5",
                f"{TOTALS}/MontoTotal": "944.00",
                f"{BUYER}/RNCComprador": "131000002",
            },
        )
        self.assertValidates(tree, "31")
        html = self._html(copy)
        self.assertIn("E320000000001", html)
        self.assertIn("Referencia a factura de consumo electrónica", html)
        # 49.3: refusals.
        values = {
            "l10n_do_ecf_modified_ncf": "E320000000001",
            "l10n_do_ecf_modified_date": "2026-08-10",
            "l10n_do_ecf_modification_code": "5",
        }
        line = [self.line("Almuerzo ejecutivo", 2, 400.0, self.t18)]
        second = self.make_invoice(
            date="2026-08-13", lines=line, post=False, **values
        )
        self.assertRefused(second, "E320000000001", "E310000000001")
        consumer_code_5 = self.make_invoice(
            partner=self.partner_c,
            date="2026-08-13",
            lines=line,
            post=False,
            **values,
        )
        self.assertEqual(consumer_code_5.l10n_latam_document_type_id.code, "32")
        self.assertRefused(consumer_code_5, "32", "code 5")
        not_consumer = self.make_invoice(
            date="2026-08-13",
            lines=line,
            post=False,
            **dict(values, l10n_do_ecf_modified_ncf="E310000000001"),
        )
        self.assertRefused(not_consumer, "E310000000001", "32")
        other = self._consumer_invoice("2026-08-11")
        self.assertEqual(other.name, "E320000000002")
        self.assertEqual(other.l10n_do_ecf_state, "accepted")
        no_credit_note = self.make_invoice(
            date="2026-08-13",
            lines=line,
            post=False,
            **dict(
                values,
                l10n_do_ecf_modified_ncf="E320000000002",
                l10n_do_ecf_modified_date="2026-08-11",
            ),
        )
        self.assertRefused(no_credit_note, "E320000000002", "credit note")
        wrong_date = self.make_invoice(
            date="2026-08-13",
            lines=line,
            post=False,
            **dict(values, l10n_do_ecf_modified_date="2026-08-11"),
        )
        self.assertRefused(wrong_date, "11-08-2026", "10-08-2026")
        # 49.4: a consumer invoice that is not in Odoo is taken as given.
        paper = self.make_invoice(
            date="2026-08-13",
            lines=line,
            **dict(
                values,
                l10n_do_ecf_modified_ncf="B0200000123",
                l10n_do_ecf_modified_date="2026-08-05",
            ),
        )
        tree = self.xml_tree(paper)
        self.assertXmlValues(
            tree,
            {
                f"{REFERENCE}/NCFModificado": "B0200000123",
                f"{REFERENCE}/FechaNCFModificado": "05-08-2026",
                f"{REFERENCE}/CodigoModificacion": "5",
            },
        )
        self.assertValidates(tree, "31")

    def test_49_code_5_needs_type_32_date_order(self):
        """R126.2: the consumer invoice may not be dated after the 31."""
        move = self.make_invoice(
            date="2026-08-13",
            post=False,
            l10n_do_ecf_modified_ncf="B0200000123",
            l10n_do_ecf_modified_date="2026-08-14",
            l10n_do_ecf_modification_code="5",
        )
        self.assertRefused(move, "14-08-2026", "13-08-2026")
        move.l10n_do_ecf_modified_ncf = "B0100000123"
        move.l10n_do_ecf_modified_date = "2026-08-05"
        self.assertRefused(move, "B0100000123", "32")

    # ------------------------------------------------------------------
    # R80, R128: printed representation of notes
    # ------------------------------------------------------------------

    def test_r128_printed_notes(self):
        """R80, R128: a note on a 43 has no buyer block; a note on a 47 shows the
        beneficiary's name and foreign tax ID and, after 30 days, the 30-day text;
        a note shows the modified NCF and its code in words."""
        b43 = self.b43()
        note_43 = self.reverse(b43, "2026-08-10")
        self.post(note_43)
        html = self._html(note_43)
        self.assertIn("E430000000001", html)
        self.assertIn("Anula el NCF modificado", html)
        # R128: the buyer block of R81 (Community's own address block stays).
        self.assertNotIn('name="l10n_do_ecf_buyer"', html)
        b47 = self.b47()
        note_47 = self.reverse(b47, "2026-09-15")
        note_47.invoice_line_ids.write({"quantity": 1, "price_unit": 10000.0})
        self.post(note_47)
        html = self._html(note_47)
        self.assertIn('name="l10n_do_ecf_buyer"', html)
        self.assertIn("Foreign Consulting LLC", html)
        self.assertIn("Identificador extranjero: <span>US123456789</span>", html)
        self.assertIn("US123456789", html)
        self.assertIn(
            "Nota de crédito emitida después de 30 días: no reduce el ITBIS", html
        )
        self.assertIn("Corrige montos del NCF modificado", html)
