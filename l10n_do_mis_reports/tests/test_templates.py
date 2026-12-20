# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from collections import defaultdict

from odoo.tests import tagged

from odoo.addons.mis_builder.tests.common import try_xlsx_report

from .common import L10nDoMisReportsCommon

TEMPLATES = {
    "BS": "l10n_do_mis_reports.mis_report_do_bs",
    "PL": "l10n_do_mis_reports.mis_report_do_pl",
    "CF": "l10n_do_mis_reports.mis_report_do_cf",
    "A1": "l10n_do_mis_reports.mis_report_do_a1",
    "B1": "l10n_do_mis_reports.mis_report_do_b1",
}

# R53: every 8-digit selector of Appendices A-C, typed from the spec.
SELECTORS_8 = {
    # A.1, A.3
    "11100400",
    "11100600",
    "12090100",
    "21010100",
    "21020100",
    "21021200",
    # B
    "11030101",
    "11030201",
    "11030210",
    "11030203",
    "11030204",
    "11050100",
    "11050200",
    "11050300",
    "12010102",
    "12010103",
    "12050100",
    "12010201",
    "12010202",
    "12010101",
    "11090200",
    "11090400",
    "11020100",
    "11090100",
    "12080100",
    "12090300",
    "12090200",
    "12010104",
    "12020100",
    "12060100",
    "12020200",
    "12020300",
    "21010200",
    "21010300",
    "22010200",
    "22012300",
    # C
    "41010200",
    "41020200",
    "42010100",
    "42010200",
    "42010300",
    "42040100",
    "61010100",
    "61010200",
    "61010400",
    "61010500",
    "61010600",
    "61010800",
    "61011200",
    "61011300",
    "61010300",
    "61010202",
    "61010203",
    "61010204",
    "61010102",
    "61010103",
    "61010104",
    "61010201",
    "61010205",
    "61030108",
    "61030109",
    "61030110",
    "61030208",
    "61030209",
    "61030210",
    "61021200",
    "61021300",
    "61020800",
    "61040100",
    "61040200",
    "61040300",
    "61050100",
    "61030104",
    "61030105",
    "61030106",
    "61030204",
    "61030205",
    "61030206",
    "61060100",
    "61060200",
    "61060300",
    "61021500",
    "61060400",
    "61060500",
    "61060600",
    "61020600",
    "61021100",
    "61021400",
    "61070100",
    "61070300",
    "61070200",
    "61080200",
    "61080300",
    "61070800",
    # Terms, R10
    "71010100",
}

# Leaf lines whose own rule selects every PL account (R18, R28, R34).
PL_RESULT_LINES = {
    "BS": {"bs_e5", "bs_e6"},
    "A1": {"a1_10_4", "a1_10_5"},
    "CF": {"cf_o1"},
}


@tagged("post_install", "-at_install")
class TestTemplates(L10nDoMisReportsCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Fixture of acceptance test 17: a fresh company, one bank and one cash
        # journal.
        cls.fresh = cls._create_do_company("Nueva Ficticia, SRL", "199000048")
        cls.env["account.journal"].create(
            {
                "name": "Caja",
                "code": "CAJA",
                "type": "cash",
                "company_id": cls.fresh.id,
            }
        )
        cls.accounts = (
            cls.env["account.account"]
            .with_company(cls.fresh)
            .search([("company_ids", "in", cls.fresh.ids)])
        )

    def _code(self, account):
        return account.with_company(self.fresh).code

    def _is_pl(self, code):
        return code[0] in "4567" and not code.startswith("7101")

    def _kpis_by_account(self, key):
        """MIS's own resolution of each leaf line's accounts (R58)."""
        report = self.env.ref(TEMPLATES[key])
        by_account = report.get_kpis_by_account_id(self.fresh)
        res = defaultdict(set)
        for account_id, kpis in by_account.items():
            res[account_id] = {k.name for k in kpis}
        return res

    def test_02_templates_created(self):
        """R2, R3: five templates, no company, with their names."""
        names = {
            "BS": "DO – Statement of financial position (NIIF for SMEs)",
            "PL": "DO – Income statement by nature (NIIF for SMEs)",
            "CF": "DO – Statement of cash flows, indirect method (NIIF for SMEs)",
            "A1": "DO – IR-2 annex A-1, balance sheet (working paper)",
            "B1": "DO – IR-2 annex B-1, income statement (working paper)",
        }
        for key, xmlid in TEMPLATES.items():
            report = self.env.ref(xmlid)
            self.assertEqual(report._name, "mis.report")
            self.assertEqual(report.with_context(lang="en_US").name, names[key])
            self.assertIn(report, self.env["mis.report"].search([]))
        # R3: a user may duplicate a template
        copy = self.env.ref(TEMPLATES["BS"]).copy()
        self.assertEqual(len(copy.kpi_ids), len(self.env.ref(TEMPLATES["BS"]).kpi_ids))

    def test_17_completeness_balance_templates(self):
        """Acceptance test 17. R9, R58(a): BS, A1, CF cover every account once."""
        for key in ("BS", "A1", "CF"):
            by_account = self._kpis_by_account(key)
            for account in self.accounts:
                code = self._code(account)
                kpis = by_account.get(account.id, set())
                msg = f"{key}: account {code} is in {sorted(kpis)}"
                if key == "CF" and code.startswith("1101"):
                    self.assertEqual(kpis, {"cf_c0", "cf_c1"}, msg)
                elif self._is_pl(code) and key in PL_RESULT_LINES:
                    # PL accounts are matched by their own rule (A.1 notes)
                    self.assertEqual(kpis, PL_RESULT_LINES[key], msg)
                else:
                    self.assertEqual(len(kpis), 1, msg)

    def test_17_completeness_result_templates(self):
        """Acceptance test 17. R9, R58(a): PL, B1 hold every PL account once."""
        for key in ("PL", "B1"):
            by_account = self._kpis_by_account(key)
            for account in self.accounts:
                code = self._code(account)
                kpis = by_account.get(account.id, set())
                msg = f"{key}: account {code} is in {sorted(kpis)}"
                if self._is_pl(code):
                    self.assertEqual(len(kpis), 1, msg)
                else:
                    self.assertFalse(kpis, msg)

    def test_17_particular_accounts(self):
        """Acceptance test 17, particular accounts. R8, R10, R27."""
        codes = {self._code(a): a.id for a in self.accounts}
        bs = self._kpis_by_account("BS")
        a1 = self._kpis_by_account("A1")
        cf = self._kpis_by_account("CF")
        pl = self._kpis_by_account("PL")
        b1 = self._kpis_by_account("B1")
        self.assertEqual(b1[codes["61010100"]], {"b1_6_1"})
        self.assertEqual(bs[codes["11010100"]], {"bs_a1"})
        self.assertEqual(bs[codes["71010100"]], {"bs_e5"})
        self.assertEqual(a1[codes["71010100"]], {"a1_10_4"})
        self.assertEqual(cf[codes["71010100"]], {"cf_f2"})
        self.assertFalse(pl.get(codes["71010100"]))
        self.assertFalse(b1.get(codes["71010100"]))
        # longest match (R8, examples of the spec)
        self.assertEqual(bs[codes["11030201"]], {"bs_a3"})
        self.assertEqual(b1[codes["61070800"]], {"b1_13_5"})
        self.assertEqual(b1[codes["61040600"]], {"b1_9_3"})  # Q3 default
        self.assertEqual(a1[codes["11100400"]], {"a1_4_2"})
        self.assertEqual(a1[codes["11100600"]], {"a1_1_11"})
        self.assertEqual(a1[codes["22010100"]], {"a1_8_2"})
        self.assertEqual(pl[codes["71020100"]], {"pl_t1"})  # Q4 default
        self.assertEqual(bs[codes["22030100"]], {"bs_l9"})  # Q2 default
        # cash accounts of the new journals are cash in every template
        for journal in self.env["account.journal"].search(
            [("company_id", "=", self.fresh.id), ("type", "in", ("bank", "cash"))]
        ):
            account = journal.default_account_id
            self.assertTrue(self._code(account).startswith("1101"))
            self.assertEqual(bs[account.id], {"bs_a1"})
            self.assertEqual(a1[account.id], {"a1_1_1"})
            self.assertEqual(cf[account.id], {"cf_c0", "cf_c1"})

    def test_53_selectors_exist(self):
        """R53, R58(c): every 8-digit selector of Appendices A-C is in the chart."""
        codes = {self._code(a) for a in self.accounts}
        missing = sorted(SELECTORS_8 - codes)
        self.assertFalse(missing, f"selectors not in the l10n_do chart: {missing}")

    def test_53_template_selectors_exist(self):
        """R53: the 8-digit selectors written in the templates are in the chart."""
        codes = {self._code(a) for a in self.accounts}
        for xmlid in TEMPLATES.values():
            for kpi in self.env.ref(xmlid).kpi_ids:
                for expression in kpi.expression_ids:
                    for part in (expression.name or "").split("'"):
                        if len(part) == 9 and part.endswith("%") and part[0].isdigit():
                            self.assertIn(part[:-1], codes, kpi.name)

    def test_18_kpi_names(self):
        """Acceptance test 18. R47: KPI technical names."""
        kpis = self.env["mis.report.kpi"].search(
            [("report_id", "in", [self.env.ref(x).id for x in TEMPLATES.values()])]
        )
        names = set(kpis.mapped("name"))
        for name in ("bs_a1", "a1_1_10", "b1_12_10", "a1_6", "b1_x1"):
            self.assertIn(name, names)
        self.assertNotIn("b1_11_3", names)  # box 11.3 does not exist in 2026

    def test_18_spanish(self):
        """Acceptance test 18. R46: Spanish texts; DGII boxes not translated."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            ["l10n_do_mis_reports"], ["es_DO"], overwrite=True
        )
        bs = self.env.ref(TEMPLATES["BS"]).with_context(lang="es_DO")
        self.assertEqual(
            bs.name, "RD – Estado de situación financiera (NIIF para PYMES)"
        )
        kpi = self.env.ref("l10n_do_mis_reports.kpi_bs_a1")
        self.assertEqual(
            kpi.with_context(lang="es_DO").description,
            "Efectivo y equivalentes de efectivo",
        )
        box = self.env.ref("l10n_do_mis_reports.kpi_a1_1_1")
        self.assertEqual(
            box.with_context(lang="es_DO").description, "1.1 Cajas y bancos"
        )
        self.assertEqual(
            box.with_context(lang="en_US").description, "1.1 Cajas y bancos"
        )
        # the wizard and the journal setting are translated too
        field = (
            self.env["account.journal"]
            .with_context(lang="es_DO")
            ._fields["l10n_do_year_end_closing"]
        )
        self.assertEqual(
            field._description_string(self.env(context={"lang": "es_DO"})),
            "Diario de cierre del ejercicio",
        )

    def test_48_styles(self):
        """R48, R49: styles round to 2 decimals with factor 1; KPI settings."""
        styles = self.env["mis.report.style"].search(
            [("name", "=like", "DO statements – %")]
        )
        self.assertGreaterEqual(len(styles), 6)
        for style in styles:
            self.assertFalse(style.dp_inherit)
            self.assertEqual(style.dp, 2)
            self.assertEqual(style.divider, "1")
        for key, xmlid in TEMPLATES.items():
            for kpi in self.env.ref(xmlid).kpi_ids:
                if kpi.type == "str":
                    continue  # headings (R50)
                self.assertEqual(kpi.type, "num")
                if kpi.name.endswith("_chk") or kpi.name in ("a1_x2", "b1_x3"):
                    self.assertEqual(kpi.compare_method, "none", kpi.name)
                    self.assertTrue(kpi.style_expression)
                else:
                    self.assertEqual(kpi.compare_method, "diff", kpi.name)
                if key in ("BS", "A1") or kpi.name in ("cf_c0", "cf_c1"):
                    self.assertEqual(kpi.accumulation_method, "none", kpi.name)
                else:
                    self.assertEqual(kpi.accumulation_method, "sum", kpi.name)

    def test_56_grouped_queries(self):
        """R56: one grouped query per expression mode and move-line filter."""
        for xmlid in TEMPLATES.values():
            report = self.env.ref(xmlid)
            aep = report._prepare_aep(self.fresh)
            # (move-line filter, mode) keys: at most 2 filters x 4 modes
            self.assertLessEqual(len(aep._map_account_ids), 8, xmlid)


@tagged("post_install", "-at_install")
class TestExport(L10nDoMisReportsCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_do1()

    def test_19_export(self):
        """Acceptance test 19. R3: Excel and PDF exports of MIS Builder."""
        instance = self._instance("BS", "2026-12-31", comparative=True)
        instance.export_xls()
        workbook = try_xlsx_report(
            self.env.cr,
            self.env.uid,
            "mis_builder.mis_report_instance_xlsx",
            [instance.id],
            report_type="xlsx",
        )
        sheet = workbook[workbook.sheetnames[0]]
        rows = [[c.value for c in row] for row in sheet.iter_rows()]
        total = [r for r in rows if r and r[0] == "Total assets"]
        self.assertTrue(total, "no 'Total assets' row in the workbook")
        numbers = [v for v in total[0][1:] if isinstance(v, int | float)]
        self.assertAlmostEqual(numbers[0], 1710600.00, places=2)
        self.assertAlmostEqual(numbers[1], 1642000.00, places=2)
        instance.print_pdf()
        html, _fmt = self.env["ir.actions.report"]._render_qweb_html(
            "mis_builder.report_mis_report_instance", instance.ids
        )
        self.assertIn(b"Total assets", html)

    def test_20_uninstall_ownership(self):
        """R54 (partly): everything uninstall must remove belongs to this module.

        Uninstalling cannot run inside a test transaction; this checks that the
        templates, styles, tags and new fields are records of this module, which
        is what makes Odoo remove them, and that accounts and journals are not.
        """
        data = self.env["ir.model.data"].search(
            [("module", "=", "l10n_do_mis_reports")]
        )
        models = set(data.mapped("model"))
        for model in (
            "mis.report",
            "mis.report.kpi",
            "mis.report.style",
            "account.account.tag",
            "ir.model.fields",
        ):
            self.assertIn(model, models)
        self.assertNotIn("account.account", models)
        self.assertNotIn("account.journal", models)
        self.assertNotIn("account.move", models)
        fields_data = data.filtered(lambda d: d.model == "ir.model.fields")
        field_names = set(
            self.env["ir.model.fields"]
            .browse(fields_data.mapped("res_id"))
            .mapped("name")
        )
        self.assertIn("l10n_do_ir2_box", field_names)
        self.assertIn("l10n_do_year_end_closing", field_names)
        self.assertEqual(len(data.filtered(lambda d: d.model == "mis.report")), 5)
