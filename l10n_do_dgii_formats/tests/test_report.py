from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.account.models.account_move import AccountMove

from .common import DgiiCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestReport(DgiiCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t_serv = cls.taxes("tax_18_purch_serv")
        cls.t_goods = cls.taxes("tax_18_purch")
        cls.accountant = new_test_user(
            cls.env,
            login="contable_ficticio",
            groups="account.group_account_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.reader = new_test_user(
            cls.env,
            login="lector_ficticio",
            groups="account.group_account_readonly",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    def bill_at1(self, partner=None, when="2026-03-10"):
        return self.bill(
            partner or self.suplidor,
            "B0100000123",
            when,
            [
                (self.consulting, 10000.0, self.t_serv),
                (self.paper, 5000.0, self.t_goods),
            ],
        )

    def test_at18_sent_locked_new_version(self):
        """AT-18 (R45, R51-R53): sent reports are locked; a new version shows its
        differences with the sent one."""
        self.bill_at1()
        report = self.report("606", "202603")
        with self.assertRaises(AccessError):
            report.with_user(self.accountant).action_mark_sent()
        report.action_mark_sent()
        self.assertEqual(report.state, "sent")
        self.assert_dgii_file(report, "at18_v1")
        self.assertEqual(report.sent_by_id, self.env.user)
        self.assertTrue(report.sent_at)
        file_before = report.attachment_id.raw
        with self.assertRaises(UserError):
            report.action_generate()
        with self.assertRaises(UserError):
            report.unlink()
        with self.assertRaises(UserError):
            report.line_ids.unlink()
        with self.assertRaises(UserError):
            report.write({"zero_filing": True})
        self.assertEqual(report.attachment_id.raw, file_before)
        action = report.action_new_version()
        second = self.env["l10n_do_dgii.report"].browse(action["res_id"])
        self.assertEqual((second.state, second.version), ("draft", 2))
        self.assertEqual(second.previous_version_id, report)
        added = self.bill(
            self.pedro, "B0100000124", "2026-03-15", [(self.consulting, 500.0, False)]
        )
        second.action_generate()
        self.assert_dgii_file(second, "at18_v2")
        self.assertEqual(second.difference_ids.mapped("change"), ["added"])
        self.assertEqual(second.difference_ids.move_id, added)

    def test_r45_one_open_report(self):
        """R45: a second report for the same company, format and period while one
        is not sent is refused."""
        self.report("606", "202603", generate=False)
        with self.assertRaises(UserError):
            self.report("606", "202603", generate=False)
        self.report("607", "202603", generate=False)

    def test_r01_r02_company_conditions(self):
        """R1, R2: only Dominican companies in DOP with a valid tax ID."""
        self.company.with_context(no_vat_validation=True).vat = "1310"
        with self.assertRaisesRegex(UserError, "9-digit RNC"):
            self.report("606", "202603", generate=False)
        self.company.with_context(no_vat_validation=True).vat = "131-00000-1"
        report = self.report("606", "202603")
        self.assertEqual(report.company_vat, "131000001")
        other = self.env["res.company"].create(
            {"name": "Otra Ficticia", "country_id": self.env.ref("base.us").id}
        )
        with self.assertRaisesRegex(UserError, "Dominican Republic"):
            self.env["l10n_do_dgii.report"].create(
                {"company_id": other.id, "format": "606", "period": "202603"}
            )

    def test_form_defaults(self):
        """R45, R47: the check view creates a report with the previous month as
        default period."""
        with Form(self.env["l10n_do_dgii.report"]) as form:
            self.assertEqual(form.format, "606")
            self.assertRegex(form.period, r"^\d{6}$")
            form.period = "202603"
        report = form.record
        self.assertEqual((report.company_id, report.state), (self.company, "draft"))

    def test_period_format(self):
        """Data: the period is AAAAMM."""
        with self.assertRaises(ValidationError):
            self.report("606", "2026-3", generate=False)

    def test_at20_report_level_checks(self):
        """AT-20 (R48, R54, R70, R77): not reported documents, ledger comparison,
        re-entered NCF, zero filing."""
        unnumbered = self.bill(
            self.suplidor, False, "2026-03-20", [(self.paper, 1000.0, self.t_goods)]
        )
        first = self.bill_at1()
        report = self.report("606", "202603")
        warnings = [f for f in report.report_finding_ids if f.severity == "warning"]
        self.assertTrue(
            any(
                f.record_ref == unnumbered and f.message.startswith("no fiscal number")
                for f in warnings
            )
        )
        itbis = report.ledger_ids.filtered(lambda r: r.category == "itbis")
        self.assertAlmostEqual(itbis.reported_amount, 2700.0)
        self.assertAlmostEqual(itbis.ledger_amount, 2880.0)
        self.assertAlmostEqual(itbis.difference, 180.0)
        self.assertEqual(itbis.move_ids, unnumbered)
        self.assertTrue(
            any(
                f.message.startswith("ledger comparison")
                and unnumbered.name in f.message
                for f in warnings
            )
        )
        self.assert_dgii_file(report, "at20_202603")
        report.action_mark_sent()

        # Same NCF, another supplier: fine. Same supplier: refused (R17).
        self.bill(
            self.pedro, "B0100000123", "2026-04-02", [(self.consulting, 10.0, False)]
        )
        with self.assertRaises(UserError):
            self.bill_at1(when="2026-04-03")
        # R54: once the first bill is cancelled, re-entering it is allowed and is
        # flagged as already reported.
        first.button_cancel()
        again = self.bill_at1(when="2026-04-03")
        april = self.report("606", "202604")
        self.assertIn(
            "NCF already reported in period 202603",
            self.messages(april, again, "warning"),
        )
        self.assert_dgii_file(april, "at20_202604")

        empty = self.report("608", "202604")
        self.assertTrue(empty.zero_filing)
        self.assertFalse(empty.attachment_id)
        self.assertFalse(empty.line_ids)
        empty.action_mark_sent()
        self.assertEqual(empty.state, "sent")

    def test_at19_presets(self):
        """AT-19 (R29, R30, R31, Appendix C): l10n_do taxes come preset."""
        ref = self.tax_ref
        expected = {
            "tax_18_purch": ("itbis", "deductible", False),
            "tax_18_serv_cost": ("itbis", "cost", False),
            "tax_tip_purch": ("legal_tip", None, False),
            "tax_10_telco": ("isc", None, False),
            "tax_2_telco": ("other", None, False),
            "ret_30_tax_moral": ("itbis_withholding", None, False),
            "ret_15_income_rent": ("isr_withholding", None, "01"),
            "ret_15_income_person": ("isr_withholding", None, "02"),
            "ret_10_income_dividend": ("isr_withholding", None, False),
        }
        for xmlid, (category, treatment, isr_type) in expected.items():
            tax = ref(xmlid)
            self.assertEqual(tax.l10n_do_dgii_category, category, xmlid)
            if treatment:
                self.assertEqual(tax.l10n_do_dgii_itbis_treatment, treatment, xmlid)
            self.assertEqual(tax.l10n_do_dgii_isr_type, isr_type, xmlid)
        self.assertFalse(ref("tax_group_telco").l10n_do_dgii_category)

    def test_r29_category_from_ecf_attributes(self):
        """R29: without a template, the category follows l10n_do_ecf's attributes."""
        Tax = self.env["account.tax"]
        common = {
            "amount_type": "percent",
            "amount": 1.0,
            "type_tax_use": "purchase",
            "company_id": self.company.id,
            "country_id": self.do.id,
        }
        cases = {
            "itbis_withholding": {"l10n_do_ecf_withholding_kind": "itbis"},
            "isr_withholding": {"l10n_do_ecf_withholding_kind": "isr"},
            "legal_tip": {"l10n_do_ecf_additional_tax_code": "001"},
            "isc": {"l10n_do_ecf_additional_tax_code": "006"},
            "other": {"l10n_do_ecf_additional_tax_code": "005"},
            "itbis": {"l10n_do_ecf_billing_indicator": "1"},
        }
        for index, (category, values) in enumerate(cases.items()):
            tax = Tax.create({**common, "name": f"Tax {index}", **values})
            self.assertEqual(tax.l10n_do_dgii_category, category)

    def test_r90_access(self):
        """R90: read-only accountants read, accountants create and generate."""
        self.bill_at1()
        report = self.report("606", "202603")
        self.assertEqual(report.with_user(self.reader).line_ids.ncf, "B0100000123")
        with self.assertRaises(AccessError):
            self.env["l10n_do_dgii.report"].with_user(self.reader).create(
                {"company_id": self.company.id, "format": "607", "period": "202603"}
            )
        with self.assertRaises(AccessError):
            report.with_user(self.reader).action_generate()
        own = (
            self.env["l10n_do_dgii.report"]
            .with_user(self.accountant)
            .create(
                {"company_id": self.company.id, "format": "607", "period": "202603"}
            )
        )
        own.action_generate()
        self.assertEqual(own.state, "generated")
        with self.assertRaises(AccessError):
            own.action_new_version()

    def test_r92_defaults_need_manager(self):
        """R92: DGII defaults on partners and products are for accounting managers;
        the move fields are for whoever edits the move."""
        editor = new_test_user(
            self.env,
            login="editor_ficticio",
            groups="account.group_account_user,base.group_partner_manager,"
            "product.group_product_manager",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        with self.assertRaises(AccessError):
            self.suplidor.with_user(editor).write({"l10n_do_dgii_related_party": True})
        # Other fields, and writing an unchanged value, are allowed.
        self.suplidor.with_user(editor).write(
            {"phone": "809-555-0101", "l10n_do_dgii_related_party": False}
        )
        with self.assertRaises(AccessError):
            self.paper.with_user(editor).l10n_do_dgii_expense_type = "05"
        with self.assertRaises(AccessError):
            self.office.with_user(editor).l10n_do_dgii_expense_type = "05"
        self.paper.with_user(editor).name = "Paper A4"
        move = self.bill_at1()
        move.with_user(self.accountant).l10n_do_dgii_expense_type = "05"
        self.assertEqual(move.l10n_do_dgii_expense_type, "05")

    def test_r93_generation_writes_no_move(self):
        """R93: generating reads moves and writes nothing on them."""
        move = self.bill_at1()
        self.pay(move, 1000.0, "2026-03-20", self.cash)
        with patch.object(AccountMove, "write", side_effect=AssertionError("write")):
            report = self.report("606", "202603")
        self.assertTrue(report.attachment_id)

    def test_r56_row_limit(self):
        """R56: more rows than DGII's tool accepts is a report error."""
        self.bill_at1()
        with patch.dict(
            "odoo.addons.l10n_do_dgii_formats.models.l10n_do_dgii_report.ROW_LIMITS",
            {"606": 0},
        ):
            report = self.report("606", "202603")
        self.assertTrue(
            any("at most 0" in m for m in report.report_finding_ids.mapped("message"))
        )
        self.assertFalse(report.attachment_id)
