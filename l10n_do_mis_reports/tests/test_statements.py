# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import L10nDoMisReportsCommon


@tagged("post_install", "-at_install")
class TestStatements(L10nDoMisReportsCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_do1()

    # ------------------------------------------------------------------
    # Section C: statement of financial position
    # ------------------------------------------------------------------
    def test_01_bs(self):
        """Acceptance test 1. R2, R12, R14, R16-R20, R40-R44."""
        instance = self._instance("BS", "2026-12-31", comparative=True)
        self.assertEqual(
            instance.name,
            "DO – Statement of financial position (NIIF for SMEs) — Comercial "
            "Ficticia del Caribe, SRL — RNC 199000005 — 31/12/2026",
        )
        periods = instance.period_ids.sorted("sequence")
        self.assertEqual(periods.mapped("name"), ["Al 31/12/2026", "Al 31/12/2025"])
        self.assertEqual(
            [(str(p.date_from), str(p.date_to)) for p in periods],
            [("2026-01-01", "2026-12-31"), ("2025-01-01", "2025-12-31")],
        )
        self.assertTrue(instance.comparison_mode)
        self.assertEqual(instance.target_move, "posted")
        self.assertTrue(instance.temporary)
        self.assertTrue(instance.no_auto_expand_accounts)
        self.assertEqual(instance.company_id, self.company)
        self.assertFalse(instance.multi_company)
        values = self._values(instance)
        self.assertAmounts(
            values,
            {
                "bs_a1": [961400.00, 700000.00],
                "bs_a3": [374200.00, 590000.00],
                "bs_a4": [136000.00, 100000.00],
                "bs_a5": [99000.00, 72000.00],
                "bs_t0": [1570600.00, 1462000.00],
                "bs_a8": [140000.00, 180000.00],
                "bs_t00": [140000.00, 180000.00],
                "bs_t1": [1710600.00, 1642000.00],
                "bs_l2": [177000.00, 472000.00],
                "bs_l4": [137970.00, 111600.00],
                "bs_t2": [314970.00, 583600.00],
                "bs_l7": [300000.00, None],
                "bs_t22": [300000.00, "0e"],
                "bs_t3": [614970.00, 583600.00],
                "bs_e1": [1000000.00, 1000000.00],
                "bs_e5": [58400.00, None],
                "bs_e6": [37230.00, 58400.00],
                "bs_t5": [1095630.00, 1058400.00],
                "bs_t6": [1710600.00, 1642000.00],
                "bs_chk": [0.0, 0.0],
                # "Amounts not listed for a leaf line are empty."
                "bs_a2": [None, None],
                "bs_a6": [None, None],
                "bs_a7": [None, None],
                "bs_a9": [None, None],
                "bs_a10": [None, None],
                "bs_a11": [None, None],
                "bs_a12": [None, None],
                "bs_a13": [None, None],
                "bs_l1": [None, None],
                "bs_l3": [None, None],
                "bs_l5": [None, None],
                "bs_l6": [None, None],
                "bs_l8": [None, None],
                "bs_l9": [None, None],
                "bs_l10": [None, None],
                "bs_l11": [None, None],
                "bs_e2": [None, None],
                "bs_e3": [None, None],
                "bs_e4": [None, None],
            },
        )
        # R20: empty leaf lines hidden; totals and the check line shown
        labels = self._displayed_labels(instance)
        self.assertNotIn("Short-term investments", labels)
        self.assertNotIn("Prepayments", labels)
        self.assertIn("Cash and cash equivalents", labels)
        self.assertIn("Total non-current liabilities", labels)
        self.assertIn("Difference (assets − liabilities and equity)", labels)
        # account details disabled
        self.assertFalse(self._details(instance))

    def test_02_bs_details(self):
        """Acceptance test 2. R20, R43: details by account."""
        instance = self._instance(
            "BS", "2026-12-31", comparative=True, show_details=True
        )
        self.assertFalse(instance.no_auto_expand_accounts)
        details = self._details(instance)
        self.assertAmounts(
            {f"{k[0]}/{k[1]}": v for k, v in details.items()},
            {
                f"bs_a1/{self.bank.with_company(self.company).code}": [
                    961400.00,
                    700000.00,
                ],
                "bs_a8/12010201": [200000.00, 200000.00],
                "bs_a8/12020200": [-60000.00, -20000.00],
            },
        )

    def test_03_bs_contra_account(self):
        """Acceptance test 3. R17, R8: the allowance 1104 reduces BS-A3."""
        self._entry(
            self.company,
            self.misc,
            "2026-12-31",
            [("61080300", 5000, 0), ("11040100", 0, 5000)],
        )
        instance = self._instance(
            "BS", "2026-12-31", comparative=True, show_details=True
        )
        values = self._values(instance)
        self.assertAmounts(
            values,
            {
                "bs_a3": [369200.00, 590000.00],
                "bs_a7": [None, None],
                "bs_e6": [32230.00, 58400.00],
                "bs_chk": [0.0, 0.0],
            },
        )
        details = self._details(instance)
        self.assertAlmostEqual(details[("bs_a3", "11030201")][0], 374200.00)
        self.assertAlmostEqual(details[("bs_a3", "11040100")][0], -5000.00)

    # ------------------------------------------------------------------
    # Section D: income statement
    # ------------------------------------------------------------------
    def test_04_pl(self):
        """Acceptance test 4. R21-R25, R13."""
        instance = self._instance("PL", "2026-12-31", comparative=True)
        self.assertEqual(
            instance.period_ids.sorted("sequence").mapped("name"),
            ["Del 01/01/2026 al 31/12/2026", "Del 01/01/2025 al 31/12/2025"],
        )
        values = self._values(instance)
        self.assertAmounts(
            values,
            {
                "pl_i1": [350000.00, 500000.00],
                "pl_i2": [-10000.00, None],
                "pl_i3": [340000.00, 500000.00],
                "pl_c1": [114000.00, 300000.00],
                "pl_gp": [226000.00, 200000.00],
                "pl_g1": [120000.00, 100000.00],
                "pl_g4": [40000.00, 20000.00],
                "pl_gt": [160000.00, 120000.00],
                "pl_op": [66000.00, 80000.00],
                "pl_f2": [15000.00, None],
                "pl_r7": [51000.00, 80000.00],
                "pl_t1": [13770.00, 21600.00],
                "pl_r8": [37230.00, 58400.00],
                "pl_g2": [None, None],
                "pl_g3": [None, None],
                "pl_g5": [None, None],
                "pl_g6": [None, None],
                "pl_g7": [None, None],
                "pl_f1": [None, None],
                "pl_o1": [None, None],
                "pl_o2": [None, None],
            },
        )
        # R18: PL-R8 equals BS-E6 for the same company and end date
        bs = self._values(self._instance("BS", "2026-12-31", comparative=False))
        self.assertAlmostEqual(bs["bs_e6"][0], values["pl_r8"][0], places=2)

    def test_04b_pl_equals_minus_movement(self):
        """R24: PL-R8 = -M(PL accounts, from, to), closing journals excluded."""
        instance = self._instance("PL", "2026-12-31", comparative=False)
        values = self._values(instance)
        lines = self.env["account.move.line"].search(
            [
                ("company_id", "=", self.company.id),
                ("parent_state", "=", "posted"),
                ("date", ">=", "2026-01-01"),
                ("date", "<=", "2026-12-31"),
                ("journal_id.l10n_do_year_end_closing", "=", False),
            ]
        )
        pl_lines = lines.filtered(
            lambda aml: aml.account_id.with_company(self.company).code[0] in "4567"
            and not aml.account_id.with_company(self.company).code.startswith("7101")
        )
        self.assertAlmostEqual(
            values["pl_r8"][0], -sum(pl_lines.mapped("balance")), places=2
        )

    def test_05_pl_half_year(self):
        """Acceptance test 5. R22."""
        instance = self._instance("PL", "2026-06-30", comparative=False)
        self.assertEqual(
            instance.period_ids.mapped("name"), ["Del 01/01/2026 al 30/06/2026"]
        )
        values = self._values(instance)
        self.assertAmounts(
            values,
            {
                "pl_i1": [350000.00],
                "pl_i2": [-10000.00],
                "pl_c1": [114000.00],
                "pl_g1": [120000.00],
                "pl_g4": [None],
                "pl_f2": [None],
                "pl_t1": [None],
                "pl_r8": [106000.00],
            },
        )

    # ------------------------------------------------------------------
    # Section E: statement of cash flows
    # ------------------------------------------------------------------
    def test_06_cf(self):
        """Acceptance test 6. R26-R30."""
        instance = self._instance("CF", "2026-12-31", comparative=True)
        values = self._values(instance)
        self.assertAmounts(
            values,
            {
                "cf_o1": [37230.00, 58400.00],
                "cf_o2": [40000.00, 20000.00],
                "cf_o3": [215800.00, -590000.00],
                "cf_o4": [-36000.00, -100000.00],
                "cf_o5": [-27000.00, -72000.00],
                "cf_o7": [-295000.00, 472000.00],
                "cf_o9": [26370.00, 111600.00],
                "cf_ot": [-38600.00, -100000.00],
                "cf_i1": [None, -200000.00],
                "cf_it": ["0e", -200000.00],
                "cf_f1": [300000.00, None],
                "cf_f2": [None, 1000000.00],
                "cf_ft": [300000.00, 1000000.00],
                "cf_net": [261400.00, 700000.00],
                "cf_c0": [700000.00, None],
                "cf_c1": [961400.00, 700000.00],
                "cf_chk": [0.0, 0.0],
                "cf_o6": [None, None],
                "cf_o8": [None, None],
                "cf_o10": [None, None],
                "cf_o11": [None, None],
                "cf_o12": [None, None],
                "cf_i2": [None, None],
                "cf_i3": [None, None],
                "cf_i4": [None, None],
                "cf_f3": [None, None],
                "cf_x1": [None, None],
            },
        )

    # ------------------------------------------------------------------
    # Section F: IR-2 working papers
    # ------------------------------------------------------------------
    def test_07_a1(self):
        """Acceptance test 7. R31-R34."""
        instance = self._instance("A1", "2026-12-31")
        periods = instance.period_ids
        self.assertEqual(periods.mapped("name"), ["Año fiscal 01/01/2026 – 31/12/2026"])
        self.assertEqual(str(periods.date_from), "2026-01-01")
        self.assertEqual(str(periods.date_to), "2026-12-31")
        values = self._values(instance)
        expected = {
            "a1_1_1": [961400.00],
            "a1_1_2": [374200.00],
            "a1_1_5": [136000.00],
            "a1_1_11": [99000.00],
            "a1_1": [1570600.00],
            "a1_2_3": [200000.00],
            "a1_2": [200000.00],
            "a1_5_3": [-60000.00],
            "a1_5": [-60000.00],
            "a1_6": [1710600.00],
            "a1_7_2": [177000.00],
            "a1_7_3": [137970.00],
            "a1_7": [314970.00],
            "a1_8_2": [300000.00],
            "a1_8": [300000.00],
            "a1_10_1": [1000000.00],
            "a1_10_4": [58400.00],
            "a1_10_5": [37230.00],
            "a1_10": [1095630.00],
            "a1_11": [1710600.00],
            "a1_x1": [None],
            "a1_x2": [0.0],
        }
        self.assertAmounts(values, expected)
        # every other leaf box is empty
        report = instance.report_id
        for kpi in report.kpi_ids:
            if kpi.name in expected or kpi.type == "str":
                continue
            if kpi.style_id == self.env.ref("l10n_do_mis_reports.style_box"):
                self.assertIsNone(values[kpi.name][0], kpi.name)
        # R31: every box is listed, in DGII's order, empty ones included
        labels = self._displayed_labels(instance)
        self.assertEqual(
            labels, report.kpi_ids.sorted("sequence").mapped("description")
        )
        self.assertEqual(labels[2], "1.1 Cajas y bancos")
        self.assertIn("1.7 Inventario de productos en proceso", labels)
        self.assertLess(
            labels.index("1.9 Mercancías en tránsito"),
            labels.index("1.10 Gastos pagados por adelantado"),
        )

    def test_08_b1(self):
        """Acceptance test 8. R35-R37."""
        instance = self._instance("B1", "2026-12-31")
        values = self._values(instance)
        self.assertAmounts(
            values,
            {
                "b1_1_1": [200000.00],
                "b1_1_2": [150000.00],
                "b1_1_3": [-10000.00],
                "b1_1": [340000.00],
                "b1_2": ["0e"],
                "b1_3": ["0e"],
                "b1_4": [340000.00],
                "b1_5": [114000.00],
                "b1_6_1": [120000.00],
                "b1_6": [120000.00],
                "b1_9_2": [40000.00],
                "b1_9": [40000.00],
                "b1_12_1": [15000.00],
                "b1_12": [15000.00],
                "b1_14": [51000.00],
                "b1_15": [340000.00],
                "b1_x1": [13770.00],
                "b1_x2": [37230.00],
                "b1_x3": [0.0],
                "b1_6_4": [None],
                "b1_13_6": [None],
            },
        )
        a1 = self._values(self._instance("A1", "2026-12-31"))
        self.assertAlmostEqual(values["b1_x2"][0], a1["a1_10_5"][0], places=2)
        labels = self._displayed_labels(instance)
        self.assertIn("8.4 ITBIS pagado en proporcionalidad", labels)
        self.assertNotIn("11.3", " ".join(labels))

    def test_10_box_tags(self):
        """Acceptance test 10. R38, R39: box overrides by account tag."""
        account = self._account(self.company, "61020800")
        account.tag_ids = [
            (4, self.env.ref("l10n_do_mis_reports.account_tag_ir2_b1_8_2").id)
        ]
        self._entry(
            self.company,
            self.misc,
            "2026-08-01",
            [(account, 30000, 0), (self.bank, 0, 30000)],
        )
        b1 = self._values(self._instance("B1", "2026-12-31"))
        self.assertAmounts(
            b1,
            {
                "b1_8_2": [30000.00],
                "b1_8_3": [None],
                "b1_8": [30000.00],
                "b1_14": [21000.00],
                "b1_x3": [0.0],
            },
        )
        pl = self._values(self._instance("PL", "2026-12-31", comparative=False))
        self.assertAmounts(pl, {"pl_g2": [30000.00]})
        with self.assertRaises(ValidationError) as err:
            account.tag_ids = [
                (4, self.env.ref("l10n_do_mis_reports.account_tag_ir2_b1_8_1").id)
            ]
        message = str(err.exception)
        self.assertIn("61020800", message)
        self.assertIn("B-1 8.1", message)
        self.assertIn("B-1 8.2", message)
        account.tag_ids = [
            (4, self.env.ref("l10n_do_mis_reports.account_tag_ir2_a1_4_1").id)
        ]
        self.assertEqual(len(account.tag_ids), 2)

    def test_10b_box_tag_moves_account_out_of_prefix_boxes(self):
        """R38: a tagged account leaves every prefix selection of its annex only."""
        account = self._account(self.company, "11050100")
        account.tag_ids = [
            (4, self.env.ref("l10n_do_mis_reports.account_tag_ir2_a1_1_7").id)
        ]
        a1 = self._values(self._instance("A1", "2026-12-31"))
        self.assertAmounts(
            a1, {"a1_1_5": [None], "a1_1_7": [136000.00], "a1_1": [1570600.00]}
        )
        bs = self._values(self._instance("BS", "2026-12-31", comparative=False))
        self.assertAmounts(bs, {"bs_a4": [136000.00]})
        # boxes 10.4 and 10.5 accept tags: -B is added
        acc_3201 = self._account(self.company, "32010100")
        acc_3201.tag_ids = [
            (4, self.env.ref("l10n_do_mis_reports.account_tag_ir2_a1_10_5").id)
        ]
        self._entry(
            self.company,
            self.misc,
            "2026-06-01",
            [("31010300", 1000, 0), (acc_3201, 0, 1000)],
        )
        a1 = self._values(self._instance("A1", "2026-12-31"))
        self.assertAmounts(
            a1,
            {
                "a1_10_2": [None],
                "a1_10_5": [38230.00],
                "a1_10_1": [999000.00],
                "a1_x2": [0.0],
            },
        )

    # ------------------------------------------------------------------
    # Closing entries, outside accounts
    # ------------------------------------------------------------------
    def _post_closing(self):
        closing = self._general_journal(self.company, "Cierre", "CIE")
        closing.l10n_do_year_end_closing = True
        self._entry(
            self.company,
            closing,
            "2026-12-31",
            [
                ("41010100", 200000, 0),
                ("41020200", 150000, 0),
                ("41030100", 0, 10000),
                ("51010100", 0, 114000),
                ("61010100", 0, 120000),
                ("61040200", 0, 40000),
                ("61070300", 0, 15000),
                ("71020200", 0, 13770),
                ("33020100", 0, 37230),
            ],
        )
        return closing

    def test_11_closing_journal(self):
        """Acceptance test 11. R13, R18, R24, R29, R34."""
        before = {
            key: self._values(self._instance(key, "2026-12-31"))
            for key in ("BS", "PL", "CF", "B1")
        }
        closing = self._post_closing()
        for key in ("BS", "PL", "CF", "B1"):
            after = self._values(self._instance(key, "2026-12-31"))
            for kpi, vals in before[key].items():
                for i, (b, a) in enumerate(zip(vals, after[kpi], strict=True)):
                    if b is None:
                        self.assertTrue(
                            a is None or round(a, 2) == 0, f"{key} {kpi} col {i}"
                        )
                    else:
                        self.assertAlmostEqual(
                            a or 0.0, b, places=2, msg=f"{key} {kpi} col {i}"
                        )
        bs = self._values(self._instance("BS", "2026-12-31"))
        self.assertAmounts(bs, {"bs_e6": [37230.00, 58400.00], "bs_chk": [0.0, 0.0]})
        a1 = self._values(self._instance("A1", "2026-12-31"))
        self.assertAmounts(a1, {"a1_10_5": [37230.00]})
        # without the flag, the closing entry empties the income statement
        closing.l10n_do_year_end_closing = False
        pl = self._values(self._instance("PL", "2026-12-31"))
        self.assertAmounts(pl, {"pl_r8": ["0e", 58400.00], "pl_i1": ["0e", 500000.00]})
        bs = self._values(self._instance("BS", "2026-12-31"))
        self.assertAmounts(bs, {"bs_e6": [37230.00, 58400.00], "bs_chk": [0.0, 0.0]})

    def test_12_transfer_to_retained_earnings(self):
        """Acceptance test 12. R18."""
        self._post_closing()
        self._entry(
            self.company,
            self.misc,
            "2027-01-02",
            [("33020100", 37230, 0), ("33010100", 0, 37230)],
        )
        bs = self._values(self._instance("BS", "2027-01-31", comparative=False))
        self.assertAmounts(
            bs,
            {
                "bs_e5": [95630.00],
                "bs_e6": [0.0],
                "bs_t5": [1095630.00],
                "bs_chk": [0.0],
            },
        )

    def test_13_outside_accounts(self):
        """Acceptance test 13. R11, R9."""
        account = self.env["account.account"].create(
            {
                "code": "99000001",
                "name": "Cuenta de prueba fuera del catálogo",
                "account_type": "asset_current",
                "company_ids": [(6, 0, self.company.ids)],
            }
        )
        self._entry(
            self.company,
            self.misc,
            "2026-06-01",
            [(account, 5000, 0), (self.bank, 0, 5000)],
        )
        bs = self._values(self._instance("BS", "2026-12-31"))
        self.assertAmounts(
            bs,
            {
                "bs_a1": [956400.00, 700000.00],
                "bs_a13": [5000.00, None],
                "bs_t1": [1710600.00, 1642000.00],
                "bs_chk": [0.0, 0.0],
            },
        )
        cf = self._values(self._instance("CF", "2026-12-31"))
        self.assertAmounts(
            cf,
            {
                "cf_x1": [-5000.00, None],
                "cf_net": [256400.00, 700000.00],
                "cf_c1": [956400.00, 700000.00],
                "cf_chk": [0.0, 0.0],
            },
        )
        pl = self._values(self._instance("PL", "2026-12-31"))
        self.assertAmounts(pl, {"pl_r8": [37230.00, 58400.00]})
        a1 = self._values(self._instance("A1", "2026-12-31"))
        self.assertAmounts(
            a1,
            {
                "a1_1_1": [956400.00],
                "a1_1": [1565600.00],
                "a1_6": [1705600.00],
                "a1_11": [1710600.00],
                "a1_x1": [5000.00],
                "a1_x2": [-5000.00],
            },
        )

    def test_14_closing_flag_general_only(self):
        """Acceptance test 14. R13: only general journals can be closing journals."""
        sale = self.env["account.journal"].create(
            {
                "name": "Ventas cierre",
                "code": "VCI",
                "type": "sale",
                "company_id": self.company.id,
            }
        )
        with self.assertRaises(ValidationError):
            sale.l10n_do_year_end_closing = True
        self.assertFalse(self.misc.l10n_do_year_end_closing)
        self.misc.l10n_do_year_end_closing = True
        self.assertTrue(self.misc.l10n_do_year_end_closing)
