"""Down payments (spec section D3, R131-R138, and section D4, R139-R145):
deductions on the invoice of the balance and the company settings for them.
Acceptance tests 51-60."""

import base64

from freezegun import freeze_time
from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from ..tools import xmltools
from .certificates import PASSWORD, make_certificate
from .test_adjustments import ENTRY, TOTALS, AdjustmentCommon, RoundTripCommon

ID_DOC = "Encabezado/IdDoc"
ITEM = "DetallesItems/Item"
REFERENCE = "InformacionReferencia"
ITEM_FIELDS = (
    "NumeroLinea",
    "IndicadorFacturacion",
    "IndicadorBienoServicio",
    "CantidadItem",
    "PrecioUnitarioItem",
    "MontoItem",
)
SETTINGS = (
    "l10n_do_ecf_deduction_mode",
    "l10n_do_ecf_deposit_type_check",
    "l10n_do_ecf_deposit_line_kind",
    "l10n_do_ecf_deduction_withholding",
)
# The help text of R139.2, as the module writes it (our wording).
ADVANCE_HELP = (
    "Advance payment: the e-CF of the balance invoice declares the ITBIS of the "
    "whole order, so the ITBIS of the down payment is declared twice"
)
GLOBAL = "global_discount,1"


def item(number, indicator, kind, quantity, price, amount):
    return {
        "NumeroLinea": str(number),
        "IndicadorFacturacion": indicator,
        "IndicadorBienoServicio": kind,
        "CantidadItem": quantity,
        "PrecioUnitarioItem": price,
        "MontoItem": amount,
    }


B_ITEMS = [
    item(1, "1", "1", "2.00", "5000.00", "10000.00"),
    item(2, "4", "2", "1.00", "1000.00", "1000.00"),
]
NO_ADVANCE = {
    f"{TOTALS}/MontoAvancePago": None,
    f"{TOTALS}/ValorPagar": None,
    f"{TOTALS}/MontoPeriodo": None,
    f"{TOTALS}/SaldoAnterior": None,
}
# Acceptance 51.2: B under the default deduction mode (discount entries).
B_DISCOUNT_TOTALS = {
    f"{ID_DOC}/IndicadorMontoGravado": "0",
    f"{TOTALS}/MontoGravadoTotal": "7000.00",
    f"{TOTALS}/MontoGravadoI1": "7000.00",
    f"{TOTALS}/MontoExento": "700.00",
    f"{TOTALS}/ITBIS1": "18",
    f"{TOTALS}/TotalITBIS": "1260.00",
    f"{TOTALS}/TotalITBIS1": "1260.00",
    f"{TOTALS}/MontoTotal": "8960.00",
    **NO_ADVANCE,
}
# Acceptance 56.2: B under the deduction mode `advance`.
B_ADVANCE_TOTALS = {
    f"{ID_DOC}/IndicadorMontoGravado": "0",
    f"{TOTALS}/MontoGravadoTotal": "10000.00",
    f"{TOTALS}/MontoGravadoI1": "10000.00",
    f"{TOTALS}/MontoExento": "1000.00",
    f"{TOTALS}/ITBIS1": "18",
    f"{TOTALS}/TotalITBIS": "1800.00",
    f"{TOTALS}/TotalITBIS1": "1800.00",
    f"{TOTALS}/MontoTotal": "12800.00",
    f"{TOTALS}/MontoAvancePago": "3840.00",
    f"{TOTALS}/ValorPagar": "8960.00",
    f"{TOTALS}/MontoPeriodo": None,
    f"{TOTALS}/SaldoAnterior": None,
    "DescuentosORecargos": None,
}


class DownPaymentCommon(AdjustmentCommon):
    """Common setup of acceptance tests 51-60: taxes T18 and EX, partners A, C
    and E and products DESC and CARGO as in test 31; documents D and B."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Product = cls.env["product.product"]
        cls.escritorio = Product.create({"name": "Escritorio", "type": "consu"})
        cls.instalacion = Product.create({"name": "Instalación", "type": "service"})
        cls.t18 = cls.tax_18
        cls.ex = cls.tax_exempt

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def settings(self, company=None, **values):
        """Write down-payment settings: deduction_mode, deposit_type_check,
        deposit_line_kind, deduction_withholding (R139)."""
        (company or self.company).write(
            {f"l10n_do_ecf_{key}": value for key, value in values.items()}
        )

    def dp(self, name, quantity, price, taxes, key=7, **values):
        """A line "with down-payment marker `key`", without product."""
        values.setdefault("product_id", False)
        return self.line(
            name, quantity, price, taxes, marker=f"down_payment,{key}", **values
        )

    def section(self, name="Anticipos", sequence=30):
        return {
            "display_type": "line_section",
            "name": name,
            "product_id": False,
            "sequence": sequence,
        }

    def lines_d(self):
        return [
            self.dp("Anticipo 30%", 1, 3000.0, self.t18),
            self.dp("Anticipo 30%", 1, 300.0, self.ex),
        ]

    def doc_d(self, type_code="31", partner=None, post=True, **kw):
        return self.make_invoice(
            partner=partner,
            type_code=type_code,
            date="2026-06-01",
            lines=self.lines_d(),
            post=post,
            **kw,
        )

    def items_b(self):
        return [
            self.line(
                "Escritorio", 2, 5000.0, self.t18, product=self.escritorio, sequence=10
            ),
            self.line(
                "Instalación", 1, 1000.0, self.ex, product=self.instalacion, sequence=20
            ),
        ]

    def deductions_b(self, t18=3000.0, ex=300.0, t18_taxes=None):
        return [
            self.dp("Anticipo 30%", -1, t18, t18_taxes or self.t18, sequence=40),
            self.dp("Anticipo 30%", -1, ex, self.ex, sequence=50),
        ]

    def lines_b(self, before=(), deductions=None, after=(), items=None):
        return [
            *(self.items_b() if items is None else items),
            *before,
            self.section(),
            *(self.deductions_b() if deductions is None else deductions),
            *after,
        ]

    def doc_b(self, type_code="31", partner=None, post=True, lines=None, **kw):
        return self.make_invoice(
            partner=partner,
            type_code=type_code,
            date="2026-07-20",
            lines=lines or self.lines_b(),
            post=post,
            **kw,
        )

    def post(self, move, send=False):
        move.with_context(l10n_do_ecf_no_send=not send).action_post()
        if send:
            self.run_postcommit()
        return move

    def items(self, tree):
        return [
            {name: node.findtext(name) for name in ITEM_FIELDS}
            for node in tree.iter("Item")
        ]

    def refusal(self, move):
        """Posting `move` is refused: it stays in draft, no e-NCF is taken and
        no XML is stored (as in acceptance 38). Returns the message."""
        ranges = self.env["l10n_do_ecf.range"].search([])
        before = {r.id: r.next_number for r in ranges}
        with self.assertRaises(UserError) as caught, self.env.cr.savepoint():
            move.with_context(l10n_do_ecf_no_send=True).action_post()
        self.env.invalidate_all()
        self.assertEqual(move.state, "draft")
        self.assertFalse(move.l10n_do_ecf_document_ids)
        self.assertFalse(move.l10n_do_ecf_encf)
        self.assertEqual({r.id: r.next_number for r in ranges}, before)
        return str(caught.exception)

    def assertD(self, move, encf="E310000000001", key="31"):
        """Acceptance 51.1: the deposit invoice D."""
        self.assertEqual(move.name, encf)
        tree = self.xml_tree(move)
        self.assertEqual(
            [
                (i["NumeroLinea"], i["IndicadorFacturacion"], i["MontoItem"])
                for i in self.items(tree)
            ],
            [("1", "1", "3000.00"), ("2", "4", "300.00")],
        )
        self.assertXmlValues(
            tree,
            {
                "DescuentosORecargos": None,
                f"{TOTALS}/MontoGravadoI1": "3000.00",
                f"{TOTALS}/MontoExento": "300.00",
                f"{TOTALS}/TotalITBIS1": "540.00",
                f"{TOTALS}/MontoTotal": "3840.00",
                **NO_ADVANCE,
            },
        )
        self.assertValidates(tree, key)
        return tree

    def assertBDiscount(self, move, entries=None, key="31", description="Anticipo 30%"):
        """Acceptance 51.2: B with its deductions as discount entries."""
        tree = self.xml_tree(move)
        self.assertEqual(self.items(tree), B_ITEMS)
        self.assertEqual(
            self.entries(tree),
            entries
            or [
                self.entry(1, "D", "3000.00", "1", description),
                self.entry(2, "D", "300.00", "4", description),
            ],
        )
        self.assertXmlValues(tree, B_DISCOUNT_TOTALS)
        self.assertEqual(
            tree.findtext(f"{TOTALS}/MontoTotal"),
            xmltools.fmt_amount(move.amount_total),
        )
        self.assertNoEmptyElements(tree)
        self.assertValidates(tree, key)
        return tree

    def assertBAdvance(self, move, key="31"):
        """Acceptance 56.2: B under the deduction mode `advance`."""
        tree = self.xml_tree(move)
        self.assertEqual(self.items(tree), B_ITEMS)
        self.assertXmlValues(tree, B_ADVANCE_TOTALS)
        self.assertEqual(
            tree.findtext(f"{TOTALS}/ValorPagar"),
            xmltools.fmt_amount(move.amount_total),
        )
        self.assertNoEmptyElements(tree)
        self.assertValidates(tree, key)
        return tree


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-09-30 12:00:00")
class TestEcfDownPayments(DownPaymentCommon):
    # ------------------------------------------------------------------
    # Acceptance 51: deposit and balance (R31, R109, R111, R131, R132)
    # ------------------------------------------------------------------

    def test_51_1_2_r131_r132_deposit_and_balance(self):
        """R131.1, R131.2, R132, R109, R111, acceptance 51.1-51.2: the deposit
        invoice is an ordinary e-CF; each deduction of the balance invoice is a
        discount entry per billing indicator, and MontoTotal is Odoo's total."""
        self.assertD(self.doc_d())
        balance = self.doc_b()
        self.assertEqual(balance.name, "E310000000002")
        self.assertAlmostEqual(balance.amount_total, 8960.0)
        self.assertBDiscount(balance)
        # R142: what a document with deductions records.
        self.assertEqual(balance.l10n_do_ecf_document_id.deduction_mode, "discount")

    def test_51_3_r132_two_down_payments(self):
        """R132.1, acceptance 51.3: each down payment is an adjustment of its
        own, ordered by its first line, then by indicator."""
        deductions = [
            self.dp("Anticipo 10%", -1, 1000.0, self.t18, key=7, sequence=40),
            self.dp("Anticipo 10%", -1, 100.0, self.ex, key=7, sequence=41),
            self.dp("Anticipo 20%", -1, 2000.0, self.t18, key=8, sequence=42),
            self.dp("Anticipo 20%", -1, 200.0, self.ex, key=8, sequence=43),
        ]
        move = self.doc_b(lines=self.lines_b(deductions=deductions))
        self.assertBDiscount(
            move,
            entries=[
                self.entry(1, "D", "1000.00", "1", "Anticipo 10%"),
                self.entry(2, "D", "100.00", "4", "Anticipo 10%"),
                self.entry(3, "D", "2000.00", "1", "Anticipo 20%"),
                self.entry(4, "D", "200.00", "4", "Anticipo 20%"),
            ],
        )

    def test_r132_1_never_grouped_with_a_global_discount(self):
        """R132.1: a down payment is never grouped with a global discount, even
        on the same indicator."""
        discount = self.line(
            "Descuento de temporada", 1, -100.0, self.ex, marker=GLOBAL, sequence=45
        )
        move = self.doc_b(lines=self.lines_b(after=[discount]))
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree),
            [
                self.entry(1, "D", "3000.00", "1", "Anticipo 30%"),
                self.entry(2, "D", "300.00", "4", "Anticipo 30%"),
                self.entry(3, "D", "100.00", "4", "Descuento de temporada"),
            ],
        )
        self.assertXmlValues(tree, {f"{TOTALS}/MontoExento": "600.00"})
        self.assertValidates(tree, "31")

    def test_51_4_r132_with_a_global_discount(self):
        """R132.1, R108, acceptance 51.4: a global discount placed before the
        section line comes first and is never grouped with the deductions."""
        discount = self.line(
            "Descuento de temporada", 1, -500.0, self.t18, marker=GLOBAL, sequence=25
        )
        move = self.doc_b(lines=self.lines_b(before=[discount]))
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree),
            [
                self.entry(1, "D", "500.00", "1", "Descuento de temporada"),
                self.entry(2, "D", "3000.00", "1", "Anticipo 30%"),
                self.entry(3, "D", "300.00", "4", "Anticipo 30%"),
            ],
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoI1": "6500.00",
                f"{TOTALS}/TotalITBIS1": "1170.00",
                f"{TOTALS}/MontoExento": "700.00",
                f"{TOTALS}/MontoTotal": "8370.00",
            },
        )
        self.assertAlmostEqual(move.amount_total, 8370.0)
        self.assertValidates(tree, "31")

    def test_51_5_r132_consumer_invoices(self):
        """R132, R58, acceptance 51.5: D and B as type 32 to C; B's RFCE carries
        the totals net of the deposit."""
        deposit = self.doc_d(type_code="32", partner=self.partner_c)
        self.assertD(deposit, "E320000000001", "32")
        balance = self.doc_b(type_code="32", partner=self.partner_c)
        self.assertEqual(balance.name, "E320000000002")
        self.assertBDiscount(balance, key="32")
        rfce = self.rfce_tree(balance)
        self.assertXmlValues(
            rfce,
            {
                f"{TOTALS}/MontoGravadoTotal": "7000.00",
                f"{TOTALS}/MontoGravadoI1": "7000.00",
                f"{TOTALS}/MontoExento": "700.00",
                f"{TOTALS}/TotalITBIS": "1260.00",
                f"{TOTALS}/TotalITBIS1": "1260.00",
                f"{TOTALS}/MontoTotal": "8960.00",
            },
        )
        self.assertValidates(rfce, "RFCE")

    def test_51_6_r131_product_kind_ignored(self):
        """R131, acceptance 51.6: the product's e-CF adjustment kind is ignored
        on down-payment lines; CARGO is a surcharge, yet nothing is refused as
        contradictory."""
        deductions = self.deductions_b()
        for values in deductions:
            values["product_id"] = self.cargo.id
        move = self.doc_b(lines=self.lines_b(deductions=deductions))
        self.assertBDiscount(move)

    def test_51_7_r131_3_zero_deduction_ignored(self):
        """R131.3, acceptance 51.7: a 0.00 deduction is neither an item nor an
        entry."""
        zero = self.dp("Anticipo", -1, 0.0, self.t18, key=9, sequence=60)
        move = self.doc_b(lines=self.lines_b(after=[zero]))
        self.assertBDiscount(move)

    def test_r131_3_zero_down_payment_line_ignored_on_a_deposit(self):
        """R131.3: a 0.00 down-payment line is not an item either."""
        move = self.make_invoice(
            type_code="31",
            date="2026-06-01",
            lines=[*self.lines_d(), self.dp("Anticipo", 1, 0.0, self.t18, key=9)],
        )
        self.assertD(move)

    def test_r131_down_payment_line_without_marker_is_an_item(self):
        """R131, R29: a negative line without down-payment marker is not a
        deduction; it is refused under R29 as before."""
        lines = self.lines_b()
        lines[-1].pop("extra_tax_data")
        self.assertIn("negative", self.refusal(self.doc_b(lines=lines, post=False)))

    # ------------------------------------------------------------------
    # Acceptance 53: credit notes on a balance invoice (R123-R125, R135)
    # ------------------------------------------------------------------

    def test_53_1_r135_credit_note_within_30_days(self):
        """R135, R117, R120, R125, acceptance 53.1: the full reversal of B is a
        34 with code 1 that repeats B's items, entries and totals."""
        self.doc_d()
        balance = self.doc_b()
        note = self._reverse(balance, "2026-08-10")
        self.assertEqual(note.l10n_do_ecf_modification_code, "1")
        self.post(note)
        self.assertEqual(note.name, "E340000000001")
        tree = self.assertBDiscount(note, key="34")
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/IndicadorNotaCredito": "0",
                f"{REFERENCE}/NCFModificado": "E310000000002",
                f"{REFERENCE}/FechaNCFModificado": "20-07-2026",
                f"{REFERENCE}/CodigoModificacion": "1",
            },
        )

    def test_53_2_r135_credit_note_after_30_days(self):
        """R135, R123, R124, acceptance 53.2: after 30 days the deduction loses
        its ITBIS like the item; both deductions then share indicator 4 and
        give one entry."""
        self.doc_d()
        balance = self.doc_b()
        note = self._reverse(balance, "2026-08-25")
        lines = note.invoice_line_ids
        self.assertFalse(lines.filtered(lambda line: self.t18 in line.tax_ids))
        log = note.message_ids.filtered(lambda m: "more than 30 days" in m.body)
        self.assertEqual(len(log), 1)
        self.assertIn("Escritorio", log.body)
        self.assertIn("Anticipo 30%", log.body)
        self.assertEqual(note.l10n_do_ecf_modification_code, "3")
        self.post(note)
        tree = self.xml_tree(note)
        self.assertEqual(
            [(i["IndicadorFacturacion"], i["MontoItem"]) for i in self.items(tree)],
            [("4", "10000.00"), ("4", "1000.00")],
        )
        self.assertEqual(
            self.entries(tree), [self.entry(1, "D", "3300.00", "4", "Anticipo 30%")]
        )
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/IndicadorNotaCredito": "1",
                f"{ID_DOC}/IndicadorMontoGravado": None,
                f"{TOTALS}/MontoExento": "7700.00",
                f"{TOTALS}/MontoTotal": "7700.00",
                f"{TOTALS}/TotalITBIS": None,
                f"{TOTALS}/MontoGravadoTotal": None,
                f"{REFERENCE}/CodigoModificacion": "3",
            },
        )
        self.assertValidates(tree, "34")

    def test_r135_text_correction_needs_zero_deductions(self):
        """R135, R105: on a credit note with code 2 every deduction must be
        0.00."""
        note = self.make_invoice(
            type_code="34",
            move_type="out_refund",
            post=False,
            date="2026-07-25",
            lines=[
                self.line("Escritorio", 1, 0.0, self.t18, product=self.escritorio),
                self.dp("Anticipo 30%", -1, 10.0, self.t18),
                self.line("Escritorio", 1, 10.0, self.t18, product=self.escritorio),
            ],
            l10n_do_ecf_modified_ncf="E310000000099",
            l10n_do_ecf_modified_date="2026-07-20",
            l10n_do_ecf_modification_code="2",
        )
        self.assertIn("Anticipo 30%", self.refusal(note))

    # ------------------------------------------------------------------
    # Acceptance 54: refusals (R107, R133, R136)
    # ------------------------------------------------------------------

    def test_54_1_r133_down_payment_larger_than_the_rest(self):
        """R133, acceptance 54.1: MontoGravadoI1 would be -2000.00. The message
        names the line, says the down payment is larger than the remaining
        items with ITBIS 18 % and points to a credit note on the deposit
        invoice."""
        move = self.doc_b(
            post=False, lines=self.lines_b(deductions=self.deductions_b(t18=12000.0))
        )
        message = self.refusal(move)
        for text in ("Anticipo 30%", "larger", "ITBIS 18 %", "credit note"):
            self.assertIn(text, message)
        self.assertIn("deposit invoice", message)

    def test_54_2_r133_no_item_with_the_indicator(self):
        """R133, R106.3, acceptance 54.2: without "Instalación" the EX
        deduction has no exempt item."""
        items = self.items_b()[:1]
        move = self.doc_b(post=False, lines=self.lines_b(items=items))
        message = self.refusal(move)
        self.assertIn("Anticipo 30%", message)
        self.assertIn("Exento", message)

    def test_54_3_r133_withholding_refused(self):
        """R133, R145.1, Q41, acceptance 54.3: a deduction that carries an
        ITBIS withholding tax is refused under the default setting."""
        deductions = self.deductions_b(t18_taxes=self.t18 | self.withholding_itbis)
        move = self.doc_b(post=False, lines=self.lines_b(deductions=deductions))
        message = self.refusal(move)
        self.assertIn("Anticipo 30%", message)
        self.assertIn("withholding", message)

    def test_54_4_r133_type_44_requires_exempt(self):
        """R133, R106.2, acceptance 54.4: 44 requires indicator 4 on the
        deduction; with EX it is posted."""
        service = self.env["product.product"].create(
            {"name": "Servicio de mantenimiento", "type": "service"}
        )

        def lines(taxes):
            return [
                self.line(
                    "Servicio de mantenimiento", 1, 5000.0, self.ex, product=service
                ),
                self.dp("Anticipo 20%", -1, 1000.0, taxes),
            ]

        refused = self.make_invoice(
            partner=self.partner_e, type_code="44", post=False, lines=lines(self.t18)
        )
        self.assertIn("Anticipo 20%", self.refusal(refused))
        move = self.make_invoice(
            partner=self.partner_e, type_code="44", lines=lines(self.ex)
        )
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree), [self.entry(1, "D", "1000.00", "4", "Anticipo 20%")]
        )
        self.assertXmlValues(
            tree,
            {f"{TOTALS}/MontoExento": "4000.00", f"{TOTALS}/MontoTotal": "4000.00"},
        )
        self.assertValidates(tree, "44")

    def test_54_5_r133_type_43_refused(self):
        """R133, R107, acceptance 54.5: no deduction on a type 43."""
        toll = self.env["product.product"].create(
            {"name": "Peaje autopista", "type": "service"}
        )
        bill = self.make_invoice(
            partner=self.partner_c,
            move_type="in_invoice",
            journal=self.purchase_journal,
            type_code="43",
            post=False,
            date="2026-08-05",
            lines=[
                self.line(
                    "Peaje autopista", 1, 500.0, self.tax_0_purchase, product=toll
                ),
                self.dp("Anticipo", -1, 50.0, self.tax_0_purchase),
            ],
        )
        self.assertIn("43", self.refusal(bill))

    def test_54_6_r136_switched_final_invoice_refused(self):
        """R136, R29, acceptance 54.6: the credit note Community makes of a
        final invoice with too large down payments has a negative order line.
        It is refused, naming the line, and the message points to crediting
        the deposit invoice."""
        self.doc_d()
        note = self.make_invoice(
            type_code="34",
            move_type="out_refund",
            post=False,
            date="2026-06-20",
            lines=[
                self.line("Escritorio", -1, 1000.0, self.t18, product=self.escritorio),
                self.dp("Anticipo 30%", 1, 3000.0, self.t18),
            ],
            l10n_do_ecf_modified_ncf="E310000000001",
            l10n_do_ecf_modified_date="2026-06-01",
            l10n_do_ecf_modification_code="3",
        )
        message = self.refusal(note)
        self.assertIn("Escritorio", message)
        self.assertIn("deposit invoice", message)

    # ------------------------------------------------------------------
    # Acceptance 55: printed representation (R137)
    # ------------------------------------------------------------------

    def test_55_r137_printed_representation(self):
        """R137, R113, acceptance 55: each deduction entry is listed between
        the items and the totals, negative; the subtotals are those of R109."""
        html = self._html(self.doc_b())
        tree = etree.fromstring(html, etree.HTMLParser())
        rows = [
            [" ".join(cell.itertext()).strip() for cell in row.iter("td")]
            for row in tree.iterfind(".//table[@name='l10n_do_ecf_adjustments']//tr")
        ]
        self.assertIn(["Anticipo 30%", "ITBIS 18 %", "", "-3000.00"], rows)
        self.assertIn(["Anticipo 30%", "Exento", "", "-300.00"], rows)
        self.assertIn("7000.00", html)
        self.assertIn("700.00", html)

    # ------------------------------------------------------------------
    # Acceptance 56: advance payment (R139-R142)
    # ------------------------------------------------------------------

    def test_56_1_2_r140_advance_payment(self):
        """R140, R142, acceptance 56.1-56.2: under `advance` the deductions are
        neither items nor entries; the totals are the whole order's, and
        MontoAvancePago and ValorPagar carry the down payment."""
        self.settings(deduction_mode="advance")
        deposit = self.doc_d()
        self.assertD(deposit)
        self.assertFalse(deposit.l10n_do_ecf_document_id.deduction_mode)
        balance = self.doc_b()
        self.assertEqual(balance.name, "E310000000002")
        self.assertAlmostEqual(balance.amount_total, 8960.0)
        self.assertBAdvance(balance)
        self.assertEqual(balance.l10n_do_ecf_document_id.deduction_mode, "advance")

    def test_56_3_r140_advance_with_a_global_discount(self):
        """R140.2, R140.3, acceptance 56.3: only the global discount is an
        entry."""
        self.settings(deduction_mode="advance")
        discount = self.line(
            "Descuento de temporada", 1, -500.0, self.t18, marker=GLOBAL, sequence=25
        )
        move = self.doc_b(lines=self.lines_b(before=[discount]))
        tree = self.xml_tree(move)
        self.assertEqual(
            self.entries(tree),
            [self.entry(1, "D", "500.00", "1", "Descuento de temporada")],
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoTotal": "9500.00",
                f"{TOTALS}/MontoGravadoI1": "9500.00",
                f"{TOTALS}/MontoExento": "1000.00",
                f"{TOTALS}/TotalITBIS1": "1710.00",
                f"{TOTALS}/MontoTotal": "12210.00",
                f"{TOTALS}/MontoAvancePago": "3840.00",
                f"{TOTALS}/ValorPagar": "8370.00",
            },
        )
        self.assertAlmostEqual(move.amount_total, 8370.0)
        self.assertValidates(tree, "31")

    def test_56_4_r141_1_no_refusal_below_zero(self):
        """R141.1, R141.3, acceptance 56.4: under `advance` a deduction larger
        than its indicator's items lowers no total; under `discount` the same
        move is refused (R133)."""
        lines = self.lines_b(deductions=self.deductions_b(ex=1500.0))
        refused = self.doc_b(post=False, lines=lines)
        self.assertIn("Anticipo 30%", self.refusal(refused))
        self.settings(deduction_mode="advance")
        move = self.doc_b(lines=self.lines_b(deductions=self.deductions_b(ex=1500.0)))
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoExento": "1000.00",
                f"{TOTALS}/MontoTotal": "12800.00",
                f"{TOTALS}/MontoAvancePago": "5040.00",
                f"{TOTALS}/ValorPagar": "7760.00",
            },
        )
        self.assertAlmostEqual(move.amount_total, 7760.0)
        self.assertValidates(tree, "31")

    def test_56_5_r141_3_refusals_that_stay(self):
        """R141.3, acceptance 56.5: no item with the indicator and a
        withholding tax are refused under `advance` too; a ValorPagar below
        0.00 is refused before a number is taken."""
        self.settings(deduction_mode="advance")
        no_exempt = self.doc_b(post=False, lines=self.lines_b(items=self.items_b()[:1]))
        self.assertIn("Exento", self.refusal(no_exempt))
        deductions = self.deductions_b(t18_taxes=self.t18 | self.withholding_itbis)
        withheld = self.doc_b(post=False, lines=self.lines_b(deductions=deductions))
        self.assertIn("withholding", self.refusal(withheld))
        negative = self.doc_b(
            post=False, lines=self.lines_b(deductions=self.deductions_b(t18=12000.0))
        )
        self.refusal(negative)

    def test_r141_3_negative_amount_to_pay_refused(self):
        """R141.3: a ValorPagar below 0.00 is refused with R133's message (the
        builder's own check, behind Community's refusal of a negative
        total)."""
        self.settings(deduction_mode="advance")
        move = self.doc_b(
            post=False, lines=self.lines_b(deductions=self.deductions_b(t18=12000.0))
        )
        with self.assertRaises(UserError) as caught:
            move._l10n_do_ecf_prebuild("31")
        self.assertIn("larger", str(caught.exception))
        self.assertIn("deposit invoice", str(caught.exception))

    def test_56_6_r140_7_consumer_invoices(self):
        """R140.7, acceptance 56.6: the RFCE carries the whole order's totals
        and no element for the advance."""
        self.settings(deduction_mode="advance")
        self.assertD(
            self.doc_d(type_code="32", partner=self.partner_c), "E320000000001", "32"
        )
        balance = self.doc_b(type_code="32", partner=self.partner_c)
        self.assertEqual(balance.name, "E320000000002")
        self.assertBAdvance(balance, key="32")
        rfce = self.rfce_tree(balance)
        self.assertXmlValues(
            rfce,
            {
                f"{TOTALS}/MontoGravadoTotal": "10000.00",
                f"{TOTALS}/MontoGravadoI1": "10000.00",
                f"{TOTALS}/MontoExento": "1000.00",
                f"{TOTALS}/TotalITBIS": "1800.00",
                f"{TOTALS}/TotalITBIS1": "1800.00",
                f"{TOTALS}/MontoTotal": "12800.00",
                f"{TOTALS}/MontoAvancePago": None,
                f"{TOTALS}/ValorPagar": None,
            },
        )
        self.assertValidates(rfce, "RFCE")

    def lines_threshold(self):
        return [
            self.line(
                "Escritorio",
                2,
                110000.0,
                self.t18,
                product=self.escritorio,
                sequence=10,
            ),
            self.section(),
            self.dp("Anticipo 30%", -1, 66000.0, self.t18, sequence=40),
        ]

    def test_56_7_r140_7_rfce_threshold(self):
        """R140.7, R58, R9, acceptance 56.7: under `advance` MontoTotal is the
        whole order's, so a consumer balance invoice can reach the threshold."""
        under = self.doc_b(
            type_code="32", partner=self.partner_c, lines=self.lines_threshold()
        )
        self.assertAlmostEqual(under.amount_total, 181720.0)
        self.assertXmlValues(
            self.xml_tree(under), {f"{TOTALS}/MontoTotal": "181720.00"}
        )
        self.assertTrue(under.l10n_do_ecf_document_id.is_rfce)
        self.settings(deduction_mode="advance")
        refused = self.doc_b(
            type_code="32",
            partner=self.partner_c,
            lines=self.lines_threshold(),
            post=False,
        )
        self.assertIn("RNC", self.refusal(refused))
        full = self.doc_b(type_code="32", lines=self.lines_threshold())
        tree = self.xml_tree(full)
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoTotal": "259600.00",
                f"{TOTALS}/MontoAvancePago": "77880.00",
                f"{TOTALS}/ValorPagar": "181720.00",
            },
        )
        self.assertFalse(full.l10n_do_ecf_document_id.is_rfce)
        self.assertFalse(full.l10n_do_ecf_document_id.rfce_attachment_id)
        self.assertValidates(tree, "32")

    def assertAdvanceNote(self, note):
        """Acceptance 56.8: the full reversal of 56.2's B."""
        self.assertEqual(note.name, "E340000000001")
        tree = self.assertBAdvance(note, key="34")
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/IndicadorNotaCredito": "0",
                f"{REFERENCE}/NCFModificado": "E310000000002",
                f"{REFERENCE}/FechaNCFModificado": "20-07-2026",
                f"{REFERENCE}/CodigoModificacion": "1",
            },
        )
        self.assertEqual(note.l10n_do_ecf_document_id.deduction_mode, "advance")

    def test_56_8_r142_credit_note_within_30_days(self):
        """R142.1, R125, acceptance 56.8: the full reversal repeats the items,
        totals, MontoAvancePago and ValorPagar; its default code is 1 because
        MontoTotal (12800.00) is the open balance."""
        self.settings(deduction_mode="advance")
        self.doc_d()
        note = self._reverse(self.doc_b(), "2026-08-10")
        self.assertEqual(note.l10n_do_ecf_modification_code, "1")
        self.assertAdvanceNote(self.post(note))

    def test_56_8_r142_note_follows_the_recorded_mode(self):
        """R142, acceptance 56.8: the company switched to `discount` before the
        note is posted gives the same note; 51.2's B posted under `discount`
        and reversed under `advance` gives the note of 53.1."""
        self.settings(deduction_mode="advance")
        self.doc_d()
        note = self._reverse(self.doc_b(), "2026-08-10")
        self.settings(deduction_mode="discount")
        note.invalidate_recordset()
        self.assertEqual(note.l10n_do_ecf_modification_code, "1")
        self.assertAdvanceNote(self.post(note))

        other = self.doc_b(post=False)
        self.post(other)
        self.settings(deduction_mode="advance")
        note = self._reverse(other, "2026-08-10")
        self.assertEqual(note.l10n_do_ecf_modification_code, "1")
        self.post(note)
        self.assertBDiscount(note, key="34")
        self.assertEqual(note.l10n_do_ecf_document_id.deduction_mode, "discount")

    def test_56_9_r142_2_credit_note_after_30_days(self):
        """R142.2, R124, acceptance 56.9: after 30 days MontoAvancePago is the
        deductions' untaxed amount."""
        self.settings(deduction_mode="advance")
        self.doc_d()
        note = self._reverse(self.doc_b(), "2026-08-25")
        self.assertFalse(
            note.invoice_line_ids.filtered(lambda line: self.t18 in line.tax_ids)
        )
        self.assertEqual(note.l10n_do_ecf_modification_code, "3")
        self.post(note)
        tree = self.xml_tree(note)
        self.assertEqual(
            [(i["IndicadorFacturacion"], i["MontoItem"]) for i in self.items(tree)],
            [("4", "10000.00"), ("4", "1000.00")],
        )
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/IndicadorNotaCredito": "1",
                f"{ID_DOC}/IndicadorMontoGravado": None,
                "DescuentosORecargos": None,
                f"{TOTALS}/TotalITBIS": None,
                f"{TOTALS}/MontoExento": "11000.00",
                f"{TOTALS}/MontoTotal": "11000.00",
                f"{TOTALS}/MontoAvancePago": "3300.00",
                f"{TOTALS}/ValorPagar": "7700.00",
                f"{REFERENCE}/CodigoModificacion": "3",
            },
        )
        self.assertAlmostEqual(note.amount_total, 7700.0)
        self.assertValidates(tree, "34")

    def test_r142_3_text_correction_has_no_advance(self):
        """R142.3: under code 2 every amount is 0.00 and MontoAvancePago is not
        written."""
        self.settings(deduction_mode="advance")
        note = self.make_invoice(
            type_code="34",
            move_type="out_refund",
            date="2026-07-25",
            lines=[
                self.line("Escritorio", 1, 0.0, self.t18, product=self.escritorio),
                self.dp("Anticipo 30%", -1, 0.0, self.t18),
            ],
            l10n_do_ecf_modified_ncf="E310000000099",
            l10n_do_ecf_modified_date="2026-07-20",
            l10n_do_ecf_modification_code="2",
        )
        tree = self.xml_tree(note)
        self.assertXmlValues(tree, NO_ADVANCE)
        self.assertFalse(note.l10n_do_ecf_document_id.deduction_mode)

    def test_56_11_r141_6_printed_representation(self):
        """R141.6, acceptance 56.11: no deduction row between the items and the
        totals; after the total, "Anticipo" and "Valor a pagar"."""
        self.settings(deduction_mode="advance")
        html = self._html(self.doc_b())
        self.assertNotIn("Anticipo 30%", html)
        tree = etree.fromstring(html, etree.HTMLParser())
        rows = [
            [" ".join(cell.itertext()).strip() for cell in row.iter("td")]
            for row in tree.iterfind(".//div[@name='l10n_do_ecf_totals']//tr")
        ]
        self.assertEqual(
            rows,
            [
                ["Subtotal gravado", "10000.00"],
                ["Subtotal exento", "1000.00"],
                ["Total ITBIS", "1800.00"],
                ["Total", "12800.00"],
                ["Anticipo", "-3840.00"],
                ["Valor a pagar", "8960.00"],
            ],
        )

    def usd_b(self):
        usd = self.setup_other_currency("USD", rates=[("2026-01-01", 1 / 60.5)])
        return self.doc_b(
            currency=usd,
            lines=[
                self.line(
                    "Escritorio",
                    2,
                    100.0,
                    self.t18,
                    product=self.escritorio,
                    sequence=10,
                ),
                self.section(),
                self.dp("Anticipo 30%", -1, 60.0, self.t18, sequence=40),
            ],
        )

    def test_r108_r34_deduction_in_another_currency(self):
        """R132, R108, R34: in USD at 60.5 the entry is in DOP, with its amount
        in the move's currency."""
        tree = self.xml_tree(self.usd_b())
        entry = tree.find(ENTRY)
        self.assertEqual(entry.findtext("MontoDescuentooRecargo"), "3630.00")
        self.assertEqual(entry.findtext("MontoDescuentooRecargoOtraMoneda"), "60.00")
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoI1": "8470.00",
                f"{TOTALS}/MontoTotal": "9994.60",
                "Encabezado/OtraMoneda/MontoGravado1OtraMoneda": "140.00",
                "Encabezado/OtraMoneda/MontoTotalOtraMoneda": "165.20",
            },
        )
        self.assertValidates(tree, "31")

    def test_r140_6_advance_in_another_currency(self):
        """R140.4-R140.6, R34: MontoAvancePago and ValorPagar are in DOP;
        OtraMoneda mirrors the whole order's totals and has no advance."""
        self.settings(deduction_mode="advance")
        move = self.usd_b()
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "DescuentosORecargos": None,
                f"{TOTALS}/MontoGravadoI1": "12100.00",
                f"{TOTALS}/TotalITBIS1": "2178.00",
                f"{TOTALS}/MontoTotal": "14278.00",
                f"{TOTALS}/MontoAvancePago": "4283.40",
                f"{TOTALS}/ValorPagar": "9994.60",
                "Encabezado/OtraMoneda/MontoGravado1OtraMoneda": "200.00",
                "Encabezado/OtraMoneda/TotalITBIS1OtraMoneda": "36.00",
                "Encabezado/OtraMoneda/MontoTotalOtraMoneda": "236.00",
            },
        )
        self.assertAlmostEqual(abs(move.amount_total_signed), 9994.60)
        self.assertValidates(tree, "31")

    # ------------------------------------------------------------------
    # Acceptance 58.4: kind of a deposit line without a product (R144)
    # ------------------------------------------------------------------

    def test_58_4_r144_order_without_sale_lines(self):
        """R144.2, acceptance 58.4: under `order`, D typed by hand (no
        sale_line_ids) gives goods, as in 51.1."""
        self.settings(deposit_line_kind="order")
        tree = self.assertD(self.doc_d())
        self.assertEqual(
            [i["IndicadorBienoServicio"] for i in self.items(tree)], ["1", "1"]
        )

    # ------------------------------------------------------------------
    # Acceptance 59: withholding taxes on a deduction (R145)
    # ------------------------------------------------------------------

    @classmethod
    def isr_tax(cls, name, amount):
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        return ref("tax_18_purch").copy(
            {
                "name": name,
                "type_tax_use": "sale",
                "amount": amount,
                "l10n_do_ecf_billing_indicator": False,
                "l10n_do_ecf_withholding_kind": "isr",
            }
        )

    def doc_w(self, item_taxes=None, post=True):
        """Acceptance 59: document W."""
        r10 = self.isr_tax("ISR retenido 10 % prueba", -10.0)
        item_taxes = self.t18 | r10 if item_taxes is None else item_taxes
        lines = [
            self.line(name, 1, 1000.0, item_taxes, product=self.service, sequence=n)
            for n, name in enumerate(("Consultoría", "Auditoría", "Capacitación"), 1)
        ]
        lines += [
            self.section(),
            self.dp("Anticipo", -1, 1000.0, self.t18 | r10, sequence=40),
        ]
        return self.doc_b(lines=lines, post=post)

    def assertWItems(self, tree):
        self.assertEqual(
            [
                (
                    node.findtext("IndicadorFacturacion"),
                    node.findtext("IndicadorBienoServicio"),
                    node.findtext("MontoItem"),
                    node.findtext("Retencion/IndicadorAgenteRetencionoPercepcion"),
                    node.findtext("Retencion/MontoISRRetenido"),
                    node.findtext("Retencion/MontoITBISRetenido"),
                )
                for node in tree.iter("Item")
            ],
            [
                ("1", "2", "1000.00", "1", "66.66", None),
                ("1", "2", "1000.00", "1", "66.67", None),
                ("1", "2", "1000.00", "1", "66.67", None),
            ],
        )

    def test_59_1_r145_1_refused_by_default(self):
        """R145.1, R133, acceptance 59.1."""
        move = self.doc_w(post=False)
        self.assertAlmostEqual(move.amount_total, 2160.0)
        message = self.refusal(move)
        self.assertIn("Anticipo", message)
        self.assertIn("withholding", message)

    def test_59_2_r145_2_spread_discount_mode(self):
        """R145.2, acceptance 59.2: W = 100.00 is shared over the three items;
        the item with the largest MontoItem and the lowest NumeroLinea takes
        the remainder."""
        self.settings(deduction_withholding="spread")
        move = self.doc_w()
        tree = self.xml_tree(move)
        self.assertWItems(tree)
        self.assertEqual(
            self.entries(tree), [self.entry(1, "D", "1000.00", "1", "Anticipo")]
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoTotal": "2000.00",
                f"{TOTALS}/MontoGravadoI1": "2000.00",
                f"{TOTALS}/TotalITBIS": "360.00",
                f"{TOTALS}/TotalITBIS1": "360.00",
                f"{TOTALS}/MontoTotal": "2360.00",
                f"{TOTALS}/TotalISRRetencion": "200.00",
                f"{TOTALS}/TotalITBISRetenido": None,
            },
        )
        self.assertValidates(tree, "31")

    def test_59_3_r145_2_spread_advance_mode(self):
        """R145.2, R140.4, acceptance 59.3: MontoAvancePago leaves the
        withholding out."""
        self.settings(deduction_withholding="spread", deduction_mode="advance")
        move = self.doc_w()
        tree = self.xml_tree(move)
        self.assertWItems(tree)
        self.assertXmlValues(
            tree,
            {
                "DescuentosORecargos": None,
                f"{TOTALS}/MontoGravadoTotal": "3000.00",
                f"{TOTALS}/MontoGravadoI1": "3000.00",
                f"{TOTALS}/TotalITBIS": "540.00",
                f"{TOTALS}/TotalITBIS1": "540.00",
                f"{TOTALS}/MontoTotal": "3540.00",
                f"{TOTALS}/MontoAvancePago": "1180.00",
                f"{TOTALS}/ValorPagar": "2360.00",
                f"{TOTALS}/TotalISRRetencion": "200.00",
            },
        )
        self.assertAlmostEqual(move.amount_total, 2160.0)
        self.assertValidates(tree, "31")

    def test_59_4_r145_2_no_receiving_item(self):
        """R145.2, acceptance 59.4: no item with ITBIS 18 % carries an ISR
        withholding."""
        self.settings(deduction_withholding="spread")
        message = self.refusal(self.doc_w(item_taxes=self.t18, post=False))
        for text in ("Anticipo", "ITBIS 18 %", "ISR"):
            self.assertIn(text, message)

    def test_59_5_r145_2_item_below_zero(self):
        """R145.2, acceptance 59.5: each item would be -5.00; both are named."""
        self.settings(deduction_withholding="spread")
        r2 = self.isr_tax("ISR retenido 2 % prueba", -2.0)
        r10 = self.isr_tax("ISR retenido 10 % prueba", -10.0)
        move = self.doc_b(
            post=False,
            lines=[
                self.line("Consultoría", 1, 1000.0, self.t18 | r2, sequence=1),
                self.line("Auditoría", 1, 1000.0, self.t18 | r2, sequence=2),
                self.section(),
                self.dp("Anticipo", -1, 500.0, self.t18 | r10, sequence=40),
            ],
        )
        message = self.refusal(move)
        self.assertIn("Consultoría", message)
        self.assertIn("Auditoría", message)

    def test_r145_global_adjustment_withholding_stays_refused(self):
        """R145: the setting covers deductions only; a global adjustment line
        with a withholding tax stays refused (R106.4)."""
        self.settings(deduction_withholding="spread")
        discount = self.line(
            "Descuento de temporada",
            1,
            -100.0,
            self.t18 | self.withholding_itbis,
            marker=GLOBAL,
            sequence=25,
        )
        move = self.doc_b(post=False, lines=self.lines_b(before=[discount]))
        self.assertIn("Descuento de temporada", self.refusal(move))


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-09-30 12:00:00")
class TestEcfDownPaymentSettings(DownPaymentCommon):
    """Acceptance 60 (R139, R100)."""

    def test_60_1_r139_defaults(self):
        """R139, acceptance 60.1: a new company has the defaults."""
        company = self.env["res.company"].create({"name": "Nueva Ficticia SRL"})
        self.assertEqual(
            [company[name] for name in SETTINGS],
            ["discount", "none", "goods", "refuse"],
        )

    def test_60_2_r139_r100_who_may_change_them(self):
        """R139, R100, acceptance 60.2: an accounting manager changes the four
        settings in the settings form; an invoicing user cannot, on the company
        or through the settings, and nor can an administrator who is not an
        accounting manager. Invoicing users can read them."""
        groups = "base.group_user,account.group_account_manager,base.group_system"
        manager = new_test_user(
            self.env,
            login="dp_manager",
            groups=groups,
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        clerk = new_test_user(
            self.env,
            login="dp_clerk",
            groups="base.group_user,account.group_account_invoice",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        admin = new_test_user(
            self.env,
            login="dp_admin",
            groups="base.group_user,base.group_system",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        values = {
            "l10n_do_ecf_deduction_mode": "advance",
            "l10n_do_ecf_deposit_type_check": "warn",
            "l10n_do_ecf_deposit_line_kind": "order",
            "l10n_do_ecf_deduction_withholding": "spread",
        }
        defaults = ["discount", "none", "goods", "refuse"]
        for name, value in values.items():
            for user in (clerk, admin):
                with self.assertRaises(AccessError), self.env.cr.savepoint():
                    self.company.with_user(user).write({name: value})
            with self.assertRaises(AccessError), self.env.cr.savepoint():
                self.env["res.config.settings"].with_user(clerk).create(
                    {name: value}
                ).execute()
            self.company.invalidate_recordset()
            self.assertEqual([self.company[n] for n in SETTINGS], defaults)
        self.assertEqual([self.company.with_user(clerk)[n] for n in SETTINGS], defaults)
        settings = self.env["res.config.settings"].with_user(manager).create(values)
        settings.execute()
        self.company.invalidate_recordset()
        self.assertEqual(
            [self.company[n] for n in SETTINGS],
            ["advance", "warn", "order", "spread"],
        )
        # Unchanged values are not written: an administrator who is not an
        # accounting manager may still write other company fields.
        self.company.with_user(admin).write(
            {"l10n_do_ecf_deduction_mode": "advance", "l10n_do_ecf_send_rate": 20}
        )
        self.assertEqual(self.company.l10n_do_ecf_send_rate, 20)

    def test_60_3_r139_2_help_text_shown(self):
        """R139.2, acceptance 60.3: the settings form shows the module's own
        help text next to the deduction mode, not only in a tooltip."""
        views = self.env["res.config.settings"].get_views([(False, "form")])
        arch = etree.fromstring(views["views"]["form"]["arch"])
        field = arch.find(".//field[@name='l10n_do_ecf_deduction_mode']")
        self.assertIsNotNone(field)
        texts = [
            " ".join(" ".join(node.itertext()).split())
            for node in arch.iter("div")
            if node.get("name") == "l10n_do_ecf_deduction_mode_help"
        ]
        self.assertEqual(len(texts), 1)
        self.assertIn(ADVANCE_HELP, texts[0])
        self.assertIn("credit note", texts[0])
        self.assertIn("30 days", texts[0])

    def test_60_4_r139_per_company(self):
        """R139.1, acceptance 60.4: a move uses its own company's settings."""
        data = self.setup_other_company(name="Segunda Ficticia SRL")
        company_2 = data["company"]
        pkcs12_data, key, cert = make_certificate(
            serial_number="99920000005", common_name="Segunda Ficticia SRL"
        )
        certificate = self.env["certificate.certificate"].create(
            {
                "name": "Certificado de prueba 2",
                "content": base64.b64encode(pkcs12_data),
                "pkcs12_password": PASSWORD,
                "company_id": company_2.id,
            }
        )
        self.test_certificates[certificate.id] = (key, cert)
        self.fake.issuer_certificates.append(cert)
        company_2.with_context(no_vat_validation=True).write(
            {
                "vat": "199009037",
                "street": "Calle Ficticia 2",
                "city": "Santo Domingo",
                "state_id": self.env.ref("base.state_DO_01").id,
                "l10n_do_ecf_certificate_id": certificate.id,
                "l10n_do_ecf_start_date": "2026-01-01",
            }
        )
        company_2.l10n_do_ecf_enabled = True
        data["default_journal_sale"].l10n_latam_use_documents = True
        self.create_range("31", 1, 100, "2026-12-31", company=company_2)
        self.settings(company=self.company, deduction_mode="advance")
        ref = self.env["account.chart.template"].with_company(company_2).ref
        t18_2, ex_2 = ref("tax_18_sale"), ref("tax_0_sale")
        lines = [
            self.line(
                "Escritorio", 2, 5000.0, t18_2, product=self.escritorio, sequence=10
            ),
            self.line(
                "Instalación", 1, 1000.0, ex_2, product=self.instalacion, sequence=20
            ),
            {**self.section(), "tax_ids": self.env["account.tax"]},
            self.dp("Anticipo 30%", -1, 3000.0, t18_2, sequence=40),
            self.dp("Anticipo 30%", -1, 300.0, ex_2, sequence=50),
        ]
        in_2 = (
            self.env["account.move"]
            .with_company(company_2)
            .create(
                {
                    "move_type": "out_invoice",
                    "partner_id": self.partner_a.id,
                    "journal_id": data["default_journal_sale"].id,
                    "invoice_date": "2026-07-20",
                    "date": "2026-07-20",
                    "l10n_latam_document_type_id": self.doc_types["31"].id,
                    "invoice_line_ids": [
                        Command.create(
                            {
                                **values,
                                "tax_ids": [Command.set(values["tax_ids"].ids)],
                            }
                        )
                        for values in lines
                    ],
                }
            )
        )
        self.post(in_2)
        self.assertEqual(in_2.company_id, company_2)
        self.assertEqual(in_2.name, "E310000000001")
        self.assertBDiscount(in_2)
        self.assertBAdvance(self.doc_b())


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-09-30 12:00:00")
class TestEcfDownPaymentsSale(DownPaymentCommon):
    """Acceptance 52, 57 and 58.1-58.3 (Q42): through a sales order. They run
    only where `sale` is installed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if "sale.order" in cls.env:
            cls.env.user.group_ids |= cls.env.ref("sales_team.group_sale_manager")

    def setUp(self):
        super().setUp()
        if "sale.order" not in self.env:
            self.skipTest(
                "Acceptance tests 52, 57 and 58.1-58.3 need `sale`, which is not "
                "installed in this database (Q42)."
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def order(self, lines=None, partner=None):
        """A confirmed sales order; by default the order of acceptance 52."""
        lines = lines or [
            (self.escritorio, 2, 5000.0, self.t18),
            (self.instalacion, 1, 1000.0, self.ex),
        ]
        for product, *_rest in lines:
            product.invoice_policy = "order"
        order = self.env["sale.order"].create(
            {
                "partner_id": (partner or self.partner_a).id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": product.id,
                            "product_uom_qty": quantity,
                            "price_unit": price,
                            "tax_ids": [Command.set(taxes.ids)],
                        }
                    )
                    for product, quantity, price, taxes in lines
                ],
            }
        )
        order.action_confirm()
        return order

    def wizard(self, order, **values):
        return (
            self.env["sale.advance.payment.inv"]
            .with_context(
                active_model="sale.order", active_ids=order.ids, active_id=order.id
            )
            .create(values)
        )

    def deposit(self, order, type_code="31", post=True, send=False, **values):
        """Community's wizard, down payment of 30 %, dated 01-06-2026."""
        invoice = self.wizard(
            order, advance_payment_method="percentage", amount=30
        )._create_invoices(order)
        invoice.write(
            {
                "invoice_date": "2026-06-01",
                "date": "2026-06-01",
                "l10n_latam_document_type_id": self.doc_types[type_code].id,
                **values,
            }
        )
        if post:
            self.post(invoice, send=send)
        return invoice

    def balance(self, order, type_code="31", post=True):
        """Community's wizard, regular invoice with the down payments deducted,
        dated 20-07-2026."""
        invoice = self.wizard(
            order, advance_payment_method="delivered", deduct_down_payments=True
        )._create_invoices(order)
        invoice.write(
            {
                "invoice_date": "2026-07-20",
                "date": "2026-07-20",
                "l10n_latam_document_type_id": self.doc_types[type_code].id,
            }
        )
        if post:
            self.post(invoice)
        return invoice

    def type_alerts(self, move):
        return [
            alert
            for key, alert in move._get_alerts().items()
            if key.startswith("l10n_do_ecf_deposit")
        ]

    def type_messages(self, move):
        return move.message_ids.filtered(lambda m: "E320000000001" in (m.body or ""))

    # ------------------------------------------------------------------
    # Acceptance 52: through the sales order (R131-R134, R138)
    # ------------------------------------------------------------------

    def test_52_1_2_r131_r134_through_the_sales_order(self):
        """R131, R132.3, R134, acceptance 52.1-52.2: the deposit invoice is an
        ordinary e-CF; the balance invoice describes each entry with the
        deposit's e-NCF."""
        order = self.order()
        deposit = self.deposit(order)
        self.assertEqual(
            [line.price_subtotal for line in deposit.invoice_line_ids],
            [3000.0, 300.0],
        )
        self.assertTrue(all(deposit.invoice_line_ids.mapped("is_downpayment")))
        tree = self.assertD(deposit)
        self.assertEqual(
            [node.findtext("NombreItem") for node in tree.iter("Item")],
            [
                xmltools.clean_text(xmltools.first_line(line.name), 80)
                for line in deposit.invoice_line_ids
            ],
        )
        balance = self.balance(order)
        self.assertEqual(balance.name, "E310000000002")
        self.assertAlmostEqual(balance.amount_total, 8960.0)
        self.assertBDiscount(balance, description="Anticipo E310000000001")

    def test_52_3_r134_1_draft_deposit_refused(self):
        """R134.1, acceptance 52.3: the deposit invoice is still a draft."""
        order = self.order()
        deposit = self.deposit(order, post=False)
        balance = self.balance(order, post=False)
        message = self.refusal(balance)
        self.assertIn(deposit.display_name, message)

    def test_52_4_r134_3_rejected_deposit_refused(self):
        """R134.3, acceptance 52.4: a deposit rejected by DGII holds no valid
        document; one still waiting to be sent does not block."""
        order = self.order()
        self.fake.status.append(
            {"codigo": 2, "estado": "Rechazado", "secuenciaUtilizada": True}
        )
        deposit = self.deposit(order, send=True)
        self.assertEqual(deposit.l10n_do_ecf_state, "rejected")
        message = self.refusal(self.balance(order, post=False))
        self.assertIn("E310000000001", message)
        self.assertIn("rejected", message)

        other = self.order()
        self.fake.refuse_connections = True
        try:
            deposit = self.deposit(other, send=True)
        finally:
            self.fake.refuse_connections = False
        self.assertEqual(deposit.l10n_do_ecf_state, "to_send")
        balance = self.balance(other)
        self.assertEqual(balance.state, "posted")

    def test_52_5_r134_2_other_partner_refused(self):
        """R134.2, acceptance 52.5: the deposit invoice went to another buyer.
        (The spec's RNC 199009003 fails the check digit that R9 applies to
        type 31, so this buyer uses another fictional RNC.)"""
        other = (
            self.env["res.partner"]
            .with_context(no_vat_validation=True)
            .create(
                {
                    "name": "Otro Comprador SRL",
                    "vat": "199009037",
                    "country_id": self.env.ref("base.do").id,
                    "is_company": True,
                }
            )
        )
        order = self.order()
        self.deposit(order, partner_id=other.id)
        message = self.refusal(self.balance(order, post=False))
        self.assertIn("Otro Comprador SRL", message)
        self.assertIn("Comprador Ficticio SRL", message)

    def test_r131_r132_1_is_downpayment_without_key(self):
        """R131, R132.1: a line with `is_downpayment` but without
        computation_key is a deduction too, and an adjustment of its own."""
        order = self.order()
        self.deposit(order)
        balance = self.balance(order, post=False)
        deductions = balance.invoice_line_ids.filtered("is_downpayment")
        deductions.write({"extra_tax_data": False})
        self.assertFalse(deductions[0]._l10n_do_ecf_computation_key())
        self.post(balance)
        self.assertBDiscount(balance, description="Anticipo E310000000001")

    def test_r134_reversed_deposit_left_out(self):
        """R134, R132.3: a reversed deposit invoice is left out, so the
        description falls back to the deduction's label."""
        order = self.order()
        deposit = self.deposit(order)
        balance = self.balance(order, post=False)
        action = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=deposit.ids)
            .create(
                {
                    "date": "2026-06-10",
                    "reason": "Anulación",
                    "journal_id": deposit.journal_id.id,
                }
            )
            .modify_moves()
        )
        self.assertEqual(deposit.payment_state, "reversed")
        # The draft copy that "modify" leaves would be a deposit invoice in
        # draft (R134.1); this test is about the reversed one only.
        self.env["account.move"].browse(action["res_id"]).unlink()
        self.post(balance)
        label = xmltools.first_line(
            balance.invoice_line_ids.filtered("is_downpayment")[0].name
        )
        self.assertFalse(label.startswith("Anticipo"))
        self.assertBDiscount(balance, description=label[:45])

    # ------------------------------------------------------------------
    # Acceptance 57: deposit and balance of different types (R143)
    # ------------------------------------------------------------------

    def test_57_1_r143_none(self):
        """R143.1, acceptance 57.1."""
        order = self.order()
        self.deposit(order, type_code="32")
        balance = self.balance(order, post=False)
        self.assertFalse(self.type_alerts(balance))
        self.post(balance)
        self.assertEqual(balance.name, "E310000000001")
        self.assertFalse(self.type_messages(balance))

    def test_57_2_r143_warn(self):
        """R143.2, acceptance 57.2: a form alert on the draft and a chatter
        message on posting."""
        self.settings(deposit_type_check="warn")
        order = self.order()
        self.deposit(order, type_code="32")
        balance = self.balance(order, post=False)
        alerts = self.type_alerts(balance)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["level"], "warning")
        for text in ("E320000000001", "32", "31"):
            self.assertIn(text, alerts[0]["message"])
        self.post(balance)
        self.assertEqual(balance.name, "E310000000001")
        messages = self.type_messages(balance)
        self.assertEqual(len(messages), 1)
        self.assertIn("32", messages.body)
        self.assertIn("31", messages.body)
        self.assertEqual(messages.author_id, self.env.user.partner_id)
        self.assertFalse(self.type_alerts(balance))

    def test_57_2_r143_warn_from_the_list(self):
        """R143.2, acceptance 57.2: posting from the list gives the message on
        the balance invoice only."""
        self.settings(deposit_type_check="warn")
        order = self.order()
        self.deposit(order, type_code="32")
        balance = self.balance(order, post=False)
        unrelated = self.make_invoice(type_code="31", post=False, date="2026-07-20")
        self.post(balance | unrelated)
        self.assertEqual(len(self.type_messages(balance)), 1)
        self.assertFalse(
            unrelated.message_ids.filtered(lambda m: "32" in (m.body or ""))
        )

    def test_57_3_r143_refuse(self):
        """R143.3, acceptance 57.3: refused before a number is taken."""
        self.settings(deposit_type_check="refuse")
        order = self.order()
        self.deposit(order, type_code="32")
        balance = self.balance(order, post=False)
        message = self.refusal(balance)
        for text in ("E320000000001", "32", "31"):
            self.assertIn(text, message)
        unrelated = self.make_invoice(type_code="31", date="2026-07-20")
        self.assertEqual(unrelated.name, "E310000000001")

    def test_57_4_r143_refuse_same_type(self):
        """R143.3, acceptance 57.4: deposit and balance both 31."""
        self.settings(deposit_type_check="refuse")
        order = self.order()
        self.deposit(order, type_code="31")
        balance = self.balance(order, post=False)
        self.assertFalse(self.type_alerts(balance))
        self.post(balance)
        self.assertEqual(balance.name, "E310000000002")
        self.assertFalse(
            balance.message_ids.filtered(lambda m: "type 32" in (m.body or ""))
        )

    # ------------------------------------------------------------------
    # Acceptance 58: kind of a deposit line without a product (R144)
    # ------------------------------------------------------------------

    def order_s2(self):
        maintenance = self.env["product.product"].create(
            {"name": "Mantenimiento anual", "type": "service"}
        )
        return self.order(
            [
                (maintenance, 2, 1500.0, self.t18),
                (self.instalacion, 1, 1000.0, self.ex),
            ]
        )

    def deposit_kinds(self, order):
        deposit = self.deposit(order)
        self.assertFalse(deposit.invoice_line_ids.product_id)
        return [
            node.findtext("IndicadorBienoServicio")
            for node in self.xml_tree(deposit).iter("Item")
        ]

    def test_58_1_r144_goods(self):
        """R144.1, acceptance 58.1."""
        self.assertEqual(self.deposit_kinds(self.order_s2()), ["1", "1"])

    def test_58_2_r144_order_of_services(self):
        """R144.2, acceptance 58.2."""
        self.settings(deposit_line_kind="order")
        order = self.order_s2()
        deposit = self.deposit(order)
        self.assertEqual(
            [line.price_subtotal for line in deposit.invoice_line_ids], [900.0, 300.0]
        )
        self.assertEqual(
            [
                node.findtext("IndicadorBienoServicio")
                for node in self.xml_tree(deposit).iter("Item")
            ],
            ["2", "2"],
        )

    def test_58_3_r144_order_mixed(self):
        """R144.2, acceptance 58.3: goods and a service give goods."""
        self.settings(deposit_line_kind="order")
        self.assertEqual(self.deposit_kinds(self.order()), ["1", "1"])


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-09-30 12:00:00")
class TestEcfDownPaymentsRoundTrip(RoundTripCommon, DownPaymentCommon):
    """Acceptance 51.8 and 56.10 (R112, R138, R141.7, Q31): the receiver turns
    the balance invoice into a bill without totals_mismatch."""

    round_trip_tests = "Acceptance tests 51.8 and 56.10"

    def test_51_8_r138_round_trip_discount(self):
        """R138, R112, acceptance 51.8: the buyer's bill is net of the
        deposit."""
        bill = self.bill_of(self.doc_b())
        self.assertAlmostEqual(bill.amount_untaxed, 7700.00)
        self.assertAlmostEqual(bill.amount_tax, 1260.00)
        self.assertAlmostEqual(bill.amount_total, 8960.00)

    def test_56_10_r141_7_round_trip_advance(self):
        """R141.7, acceptance 56.10: the buyer's bill carries the whole
        order."""
        self.settings(deduction_mode="advance")
        bill = self.bill_of(self.doc_b())
        self.assertAlmostEqual(bill.amount_untaxed, 11000.00)
        self.assertAlmostEqual(bill.amount_tax, 1800.00)
        self.assertAlmostEqual(bill.amount_total, 12800.00)
