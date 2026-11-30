import base64
import csv
import io

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import DataSetM, ReturnsCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestLifecycle(DataSetM):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.accountant = new_test_user(
            cls.env,
            login="contable_returns",
            groups="account.group_account_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    def test_19_life_cycle_and_access(self):
        """Test 19 (R5, R9, R12, R65, R68): life cycle and access."""
        ret = self.new_return("it1", "202608")
        with self.assertRaises(UserError):
            self.new_return("it1", "202608", compute=False)
        as_accountant = ret.with_user(self.accountant)
        as_accountant.action_compute()
        with self.assertRaises(AccessError):
            as_accountant.action_mark_filed()
        ret.action_mark_filed()
        with self.assertRaises(AccessError):
            as_accountant.action_post_closing()
        with self.assertRaises(UserError):
            ret.action_compute()
        with self.assertRaises(UserError):
            ret.ofv_receipt_number = "X-1"
        with self.assertRaises(UserError):
            self.box(ret, "it1_31").manual_amount = 10.0
        with self.assertRaises(UserError):
            ret.unlink()
        self.company.fiscalyear_lock_date = "2026-08-31"
        with self.assertRaisesRegex(UserError, "lock date"):
            ret.action_post_closing()
        self.assertEqual(ret.state, "filed")

    def test_19_errors_block_filing(self):
        """Test 19 (R9, R52): a return with an error cannot be filed."""
        self.invoice(
            self.cliente_dos,
            "B1100000001",
            "2026-08-07",
            [(self.consulting, 100.0, self.taxes("tax_18_sale"))],
        )
        ret = self.new_return("it1", "202608")
        self.assertTrue(ret.error_count)
        with self.assertRaises(UserError):
            ret.action_mark_filed()
        # R12: a computed return can be deleted.
        ret.unlink()

    def test_23_export_and_print(self):
        """Test 23 (R14): the CSV export and the PDF."""
        ret = self.new_return("it1", "202608")
        action = ret.action_export_csv()
        attachment = self.env["ir.attachment"].browse(
            int(action["url"].split("/web/content/")[1].split("?")[0])
        )
        content = base64.b64decode(attachment.datas).decode("utf-8")
        rows = list(csv.DictReader(io.StringIO(content)))
        self.assertEqual(
            list(rows[0])[:8],
            [
                "section",
                "box",
                "column",
                "label_es",
                "label_en",
                "quantity",
                "amount",
                "second_amount",
            ][:8],
        )

        def find(section, box, column):
            return [
                r
                for r in rows
                if (r["section"], r["box"], r["column"]) == (section, box, column)
            ]

        self.assertEqual(
            [(r["quantity"], r["amount"]) for r in find("IT1-III", "34", "")],
            [("", "2828.57")],
        )
        self.assertEqual(
            [(r["quantity"], r["amount"]) for r in find("ANEXO-IX", "56", "services")],
            [("", "10028.57")],
        )
        self.assertEqual(
            [(r["quantity"], r["amount"]) for r in find("ANEXO-II", "1", "")],
            [("2", "150000.00")],
        )
        # R14: the PDF's content (the PDF itself is rendered in test_tour, where
        # an HTTP server serves the report's assets to wkhtmltopdf).
        report = self.env.ref("l10n_do_dgii_returns.action_report_return")
        html, kind = self.env["ir.actions.report"]._render_qweb_html(
            report, ret.ids
        )
        self.assertEqual(kind, "html")
        text = html.decode()
        self.assertIn("IT-1 202608", text)
        self.assertIn("Nuevo saldo a favor", text)
        self.assertIn("2,828.57", text)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestZeroAndLayouts(ReturnsCommon):
    def test_22_zero_returns(self):
        """Test 22 (R13): zero returns say so and can be filed."""
        it1 = self.new_return("it1", "202611")
        ir17 = self.new_return("ir17", "202611")
        for ret in (it1, ir17):
            self.assert_boxes(ret, {})
            self.assertFalse(ret.error_count, self.messages(ret, "error"))
        self.assertIn("Declaraciones en Cero", it1.zero_message)
        self.assertIn("withheld", ir17.zero_message)
        it1.action_mark_filed()
        ir17.action_mark_filed()
        self.assertEqual((it1.state, ir17.state), ("filed", "filed"))

    def test_23_layout_refusal(self):
        """Test 23 (R3): periods before the first layout are refused."""
        with self.assertRaisesRegex(UserError, "202001"):
            self.new_return("it1", "201912", compute=False)
        with self.assertRaisesRegex(UserError, "202506"):
            self.new_return("ir17", "202505", compute=False)

    def test_r1_company_conditions(self):
        """R1: a company outside the Dominican Republic is refused."""
        self.company.country_id = self.env.ref("base.us")
        with self.assertRaisesRegex(UserError, "Dominican"):
            self.new_return("it1", "202608", compute=False)

    def test_20_presets(self):
        """Test 20 (R70, Appendix C): presets of the l10n_do taxes."""
        ref = self.tax_ref
        self.assertEqual(ref("tax_18_sale").l10n_do_dgii_it1_sales_class, "18")
        self.assertEqual(ref("tax_0_sale").l10n_do_dgii_it1_sales_class, "exempt")
        self.assertEqual(
            ref("tax_18_of_10").l10n_do_dgii_it1_sales_class, "construction_10"
        )
        serv = ref("tax_18_purch_serv")
        self.assertEqual(serv.l10n_do_dgii_it1_purchase_column, "services")
        self.assertFalse(serv.l10n_do_dgii_it1_purchase_row)
        self.assertEqual(
            ref("tax_18_importation").l10n_do_dgii_it1_purchase_column, "imports"
        )
        self.assertEqual(
            ref("tax_18_property_cost").l10n_do_dgii_it1_purchase_row, "other"
        )
        for xmlid, box in (
            ("ret_100_tax_person", "39"),
            ("ret_100_tax_security", "42"),
            ("ret_30_tax_moral", "43"),
            ("ret_100_tax_nonformal", "47"),
        ):
            self.assertEqual(ref(xmlid).l10n_do_dgii_it1_withholding_box, box, xmlid)
        for xmlid, concept in (
            ("ret_15_income_rent", "rent"),
            ("ret_10_income_dividend", "dividends"),
            ("ret_15_income_foreign_royalties_technology", "royalties_nr"),
        ):
            self.assertEqual(ref(xmlid).l10n_do_dgii_ir17_concept, concept, xmlid)
        self.assertFalse(ref("ret_5_income_gov").l10n_do_dgii_ir17_concept)

    def test_20_presets_keep_user_values(self):
        """R70: applying the presets again keeps a value set by a user."""
        tax = self.tax_ref("tax_18_purch_serv")
        tax.l10n_do_dgii_it1_purchase_column = "goods"
        self.env["account.tax"]._l10n_do_dgii_returns_apply_presets(self.company)
        self.assertEqual(tax.l10n_do_dgii_it1_purchase_column, "goods")

    def test_r27_concept_default(self):
        """R27: the concept follows the 606 ISR type by default."""
        self.assertEqual(self.tax_isr_fees.l10n_do_dgii_ir17_concept, "fees")


@tagged("post_install_l10n", "post_install", "-at_install")
class TestManualValues(ReturnsCommon):
    def test_r28_tax_attributes_for_managers(self):
        """R28: only accounting managers change the attributes of the returns."""
        accountant = new_test_user(
            self.env,
            login="contable_taxes",
            groups="account.group_account_user",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        tax = self.tax_ref("tax_18_sale").with_user(accountant)
        with self.assertRaises(AccessError):
            tax.l10n_do_dgii_it1_sales_class = "16"

    def test_r8_r42_previous_credit_override(self):
        """R8, R42: a typed previous credit updates the formulas at once, asks for
        Compute before filing, and gets a warning."""
        ret = self.new_return("it1", "202611")
        box = self.box(ret, "it1_29")
        box.manual_amount = 100.0
        self.assertTrue(box.overridden)
        self.assertAlmostEqual(box.amount, 100.0, 2)
        self.assertAlmostEqual(self.box(ret, "it1_34").amount, 100.0, 2)
        self.assertTrue(ret.needs_compute)
        with self.assertRaises(UserError):
            ret.action_mark_filed()
        ret.action_compute()
        self.assertFalse(ret.needs_compute)
        self.assertAlmostEqual(self.box(ret, "it1_29").amount, 100.0, 2)
        self.assertTrue(
            any("previous credit" in w for w in self.messages(ret, "warning"))
        )

    def test_r30_negative_entry(self):
        """R29, R30, R40: a negative manual entry goes to Anexo 10 and is
        subtracted from its IT-1 class."""
        ret = self.new_return("it1", "202611")
        self.env["l10n_do_dgii.return.entry"].create(
            {
                "return_id": ret.id,
                "name": "First-plate tax collected for the State",
                "sign": "negative",
                "it1_class": "11",
                "amount": 500.0,
            }
        )
        self.assert_values(
            ret,
            {
                "anexo_10": (1, 500.0),
                "anexo_11": -500.0,
                "it1_1": -500.0,
                "it1_10": -500.0,
                "it1_11": -500.0,
            },
        )
        ret.action_compute()
        self.assertFalse(self.messages(ret, "error"))

    def test_r71_spanish(self):
        """R71: English in the source, with a Spanish translation; DGII's names
        are shown as they are."""
        self.env["res.lang"]._activate_lang("es_ES")
        self.env["ir.module.module"]._load_module_terms(
            ["l10n_do_dgii_returns"], ["es_ES"], overwrite=True
        )
        ret = self.new_return("it1", "202611")
        box = self.box(ret, "anexo_11")
        self.assertEqual(box.label_en, "Total operations")
        self.assertEqual(box.label_es, "Total operaciones")
        spanish = self.box(ret.with_context(lang="es_ES"), "it1_34")
        self.assertEqual(spanish.label_en, "Nuevo saldo a favor")
        self.assertEqual(spanish.label_es, "Nuevo saldo a favor")
        self.assertIn(
            "Declaraciones en Cero", ret.with_context(lang="es_ES").zero_message
        )
        self.assertIn("casillas", ret.with_context(lang="es_ES").zero_message)
