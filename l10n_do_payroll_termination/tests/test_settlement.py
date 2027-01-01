# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step T2 of specs/l10n_do_payroll_statutory_pay.md: the settlement (R73-R80,
R82) with acceptance tests E1, E3-E11, E13, E14 and A3. Money is compared to
the cent."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .settlement import DoSettlementCase

T = D(2026, 9, 30)
# E1: Ana, desahucio_empleador communicated and effective 2026-09-30.
E1 = {
    "DO_SAL": 60000.00,
    "DO_PREAV": 70499.37,
    "DO_CES": 322282.84,
    "DO_NAV": 45000.00,
    "DO_VAC_NOD": 22660.51,
    "DO_SFS": 2512.88,
    "DO_AFP": 2372.36,
    "DO_ISR": 8026.76,
    "DO_NETO": 507530.72,
}


@tagged("post_install", "-at_install")
class TestSettlement(DoSettlementCase):
    def ana_settlement(self, **extra):
        self.history_for(self.ana, T)
        return self.terminate(self.ana, T, "desahucio_empleador", **extra)

    def test_e1_ana(self):
        """E1 (R62, R71, R72, R80, R82; survey Example H): Ana's settlement,
        its exempt income, the end of her version and the TSS exit."""
        settlement = self.ana_settlement()
        record = settlement.l10n_do_termination_id
        self.assertEqual(record.settlement_id, settlement)
        self.assertEqual(settlement.state, "verify")
        self.assertEqual(
            (settlement.date_from, settlement.date_to), (D(2026, 9, 1), T)
        )
        self.assertEqual(settlement.struct_id.name, "Liquidación RD")
        self.assertAmounts(settlement, E1)
        self.assertEqual(settlement.l10n_do_term_adw, "2,517.834662")
        self.assertEqual(
            (
                settlement.l10n_do_term_service_years,
                settlement.l10n_do_term_service_months,
                settlement.l10n_do_term_service_days,
            ),
            (5, 8, 27),
        )
        self.assertEqual(
            settlement.l10n_do_exempt_income, {"01": 45000.00, "02": 392782.21}
        )
        details = settlement.l10n_do_term_details
        self.assertEqual(details["DO_PREAV"]["days"], 28)
        self.assertEqual(details["DO_CES"]["days"], 128)
        self.assertEqual(details["DO_VAC_NOD"]["days"], 9)
        # R80: the lines in the order of the settlement.
        order = [
            code
            for code in settlement.line_ids.sorted("sequence").mapped("code")
            if code in E1 and code.startswith("DO_") and code not in ("DO_NETO",)
        ]
        self.assertEqual(
            order[:6],
            ["DO_SAL", "DO_PREAV", "DO_CES", "DO_NAV", "DO_VAC_NOD", "DO_SFS"],
        )
        self.assertFalse(self.env["l10n_do.payroll.tss.change"].search_count([]))
        self.settle(settlement)
        self.assertEqual(record.state, "liquidada")
        version = self.ana.l10n_do_version_on(T)
        self.assertEqual(version.contract_date_end, T)
        change = record.tss_change_ids
        self.assertEqual((change.code, change.date), ("SA", T))

    def test_e1_variants(self):
        """E1 with D7 ``no``, D13 ``en_diciembre`` and D20
        ``escala_180_primer_anio``."""
        settlement = self.ana_settlement()
        cases = (
            (
                "D7",
                "no",
                {
                    "DO_SFS": 1824.00,
                    "DO_AFP": 1722.00,
                    "DO_ISR": 8361.57,
                    "DO_NETO": 508535.15,
                },
            ),
            ("D13", "en_diciembre", {"DO_NAV": None, "DO_NETO": 462530.72}),
            (
                "D20",
                "escala_180_primer_anio",
                {
                    "DO_VAC_NOD": None,
                    "DO_SFS": 1824.00,
                    "DO_AFP": 1722.00,
                    "DO_ISR": 3486.65,
                    "DO_NETO": 490749.56,
                },
            ),
        )
        defaults = {"D7": "si", "D13": "con_liquidacion", "D20": "escala_180_siempre"}
        for code, option, expected in cases:
            with self.subTest(code=code, option=option):
                self.use(code, option)
                self.assertAmounts(self.recompute(settlement), expected)
                self.use(code, defaults[code])

    def test_e14_agreed_extra(self):
        """E14 (R11, R72): Ana's E1 with 50,000.00 of agreed extra pay: taxable,
        ISR 20,526.76 with either D6 option; exempt income unchanged."""
        settlement = self.ana_settlement()
        settlement.input_line_ids.create(
            {
                "payslip_id": settlement.id,
                "code": "DO_TERM_EXTRA",
                "name": "Acuerdo de prueba",
                "contract_id": settlement.contract_id.id,
                "amount": 50000.0,
            }
        )
        for option in ("anualizar_todo", "marginal"):
            with self.subTest(option=option):
                self.use("D6", option)
                self.recompute(settlement)
                self.assertAmounts(
                    settlement,
                    {
                        "DO_TERM_EXTRA": 50000.00,
                        "DO_ISR": 20526.76,
                        "DO_NETO": 545030.72,
                    },
                )
                self.assertEqual(
                    settlement.l10n_do_exempt_income,
                    {"01": 45000.00, "02": 392782.21},
                )

    def test_a3_missing_month(self):
        """A3 (R2): without the history of March 2026, confirming Ana's
        termination stops with S-E1 naming 03/2026; with 0.00 for March it
        computes."""
        self.history_for(self.ana, T, skip={(2026, 3)})
        record = self.record(self.ana, T, "desahucio_empleador")
        with self.assertRaises(UserError) as error:
            record.with_user(self.officer).with_context(
                lang="es_DO"
            ).action_confirm()
        self.assertIn("03/2026", str(error.exception))
        self.assertIn("Falta el salario ordinario", str(error.exception))
        self.assertEqual(record.state, "borrador")
        self.history(self.ana, (2026, 3), (2026, 3), 0.0)
        record.with_user(self.officer).action_confirm()
        self.assertEqual(record.state, "confirmada")
        self.assertTrue(record.settlement_id.line_ids)

    def test_e3_luis(self):
        """E3 (R73, R74; less than three months): no notice, severance or
        vacation line."""
        self.history(self.luis, (2026, 7), (2026, 7), 22500.0)
        self.history(self.luis, (2026, 8), (2026, 8), 45000.0)
        settlement = self.terminate(self.luis, T, "desahucio_empleador")
        self.assertAmounts(
            settlement,
            {
                "DO_PREAV": None,
                "DO_CES": None,
                "DO_VAC_NOD": None,
                "DO_SAL": 45000.00,
                "DO_NAV": 9375.00,
                "DO_SFS": 1368.00,
                "DO_AFP": 1291.50,
                "DO_ISR": 1148.33,
                "DO_NETO": 50567.17,
            },
        )

    def test_b11_luis_in_december(self):
        """B11 (R27, D13): with ``en_diciembre`` Luis's settlement has no
        Christmas line."""
        self.use("D13", "en_diciembre")
        self.history(self.luis, (2026, 7), (2026, 7), 22500.0)
        self.history(self.luis, (2026, 8), (2026, 8), 45000.0)
        settlement = self.terminate(self.luis, T, "desahucio_empleador")
        self.assertAmounts(settlement, {"DO_NAV": None, "DO_SAL": 45000.00})

    def test_e4_rosa(self):
        """E4 (R4, R73, R74; raise in the year): 20 notice days given, her 14
        days of 2026 untaken."""
        self.history(self.rosa, (2025, 10), (2026, 6), 60000.0)
        self.history(self.rosa, (2026, 7), (2026, 8), 66000.0)
        self.allocate(self.rosa, 14, D(2026, 3, 1))
        settlement = self.terminate(
            self.rosa, T, "desahucio_empleador", communicated=D(2026, 9, 10)
        )
        self.assertEqual(settlement.l10n_do_term_adw, "2,580.780529")
        self.assertAmounts(
            settlement,
            {
                "DO_SAL": 66000.00,
                "DO_PREAV": 20646.24,
                "DO_CES": 141942.93,
                "DO_NAV": 46500.00,
                "DO_VAC_NOD": 58161.98,
                "DO_SFS": 3774.52,
                "DO_AFP": 3563.45,
                "DO_ISR": 17788.94,
                "DO_NETO": 308124.24,
            },
        )
        details = settlement.l10n_do_term_details
        self.assertEqual(
            (details["DO_PREAV"]["days"], details["DO_CES"]["days"]), (8, 55)
        )
        self.assertEqual(details["DO_VAC_NOD"]["days"], 21)

    def test_e5_tomas(self):
        """E5 (R4, D22; unpaid leave in May)."""
        self.history(self.tomas, (2025, 10), (2026, 8), 60000.0, skip={(2026, 5)})
        self.history(self.tomas, (2026, 5), (2026, 5), 0.0)
        self.leave(self.tomas, "leave_type_unpaid", D(2026, 5, 1), D(2026, 5, 31))
        settlement = self.terminate(self.tomas, T, "desahucio_empleador")
        self.assertMoney(settlement.l10n_do_term_ordinary, 660000.00)
        cases = (
            ("meses_calendario", 12, "2,308.015107", 64624.42, 78472.51),
            ("meses_con_salario", 11, "2,517.834662", 70499.37, 85606.38),
        )
        for option, months, average, notice, severance in cases:
            with self.subTest(option=option):
                self.use("D22", option)
                self.recompute(settlement)
                self.assertEqual(settlement.l10n_do_term_months, months)
                self.assertEqual(settlement.l10n_do_term_adw, average)
                self.assertAmounts(
                    settlement,
                    {
                        "DO_PREAV": notice,
                        "DO_CES": severance,
                        "DO_NAV": 40000.00,
                        "DO_VAC_NOD": 22660.51,
                    },
                )

    def test_e6_enrique(self):
        """E6 (R8, R80, D1; the middle of a fortnight), with each D1 option; a
        draft regular payslip of 1-15 March is refused (T-E6)."""
        self.answer("D10", "proporcional", D(2025, 1, 1))
        self.history(self.enrique, (2025, 3), (2026, 2), 60000.0)
        settlement = self.terminate(self.enrique, D(2026, 3, 10), "desahucio_empleador")
        self.assertEqual(
            (settlement.date_from, settlement.date_to),
            (D(2026, 3, 1), D(2026, 3, 10)),
        )
        cases = (
            (
                "horas",
                {
                    "DO_SAL": 20454.55,
                    "DO_PREAV": 70607.05,
                    "DO_CES": 85737.13,
                    "DO_NAV": 11704.55,
                    "DO_VAC_NOD": 25178.35,
                    "DO_SFS": 1387.24,
                    "DO_AFP": 1309.66,
                    "DO_ISR": 1237.65,
                    "DO_NETO": 209747.08,
                },
            ),
            (
                "dias_2383",
                {
                    "DO_SAL": 18883.76,
                    "DO_PREAV": 70453.24,
                    "DO_CES": 85550.37,
                    "DO_NAV": 11573.65,
                    "DO_ISR": 1015.96,
                    "DO_NETO": 208019.34,
                },
            ),
            (
                "dias_calendario",
                {
                    "DO_SAL": 20000.00,
                    "DO_PREAV": 70562.54,
                    "DO_CES": 85683.09,
                    "DO_NAV": 11666.67,
                    "DO_ISR": 1173.50,
                    "DO_NETO": 209247.11,
                },
            ),
        )
        for option, expected in cases:
            with self.subTest(option=option):
                self.use("D1", option)
                self.assertAmounts(self.recompute(settlement), expected)
        self.use("D1", "horas")
        self.recompute(settlement)
        self.assertEqual(settlement.l10n_do_term_adw, "2,521.680344")
        regular = self.fortnight(
            self.enrique, D(2026, 3, 1), D(2026, 3, 15), compute=False
        )
        with self.assertRaises(UserError) as error:
            regular.with_context(lang="es_DO").compute_sheet()
        self.assertEqual(
            str(error.exception),
            "Enrique Quincena Díaz tiene una nómina regular del 01/03/2026 al "
            "15/03/2026 sin confirmar; la liquidación la reemplaza.",
        )
        # The settlement made after the regular payslip: T-E6 stops its
        # confirmation.
        self.recompute(settlement.with_context(lang="es_DO"))
        self.assertEqual(self.messages(settlement, "T-E6"), [str(error.exception)])
        with self.assertRaises(UserError):
            self.settle(settlement)
        regular.unlink()
        self.recompute(settlement)
        self.settle(settlement)

    def test_e7_sofia(self):
        """E7 (R7, R74, D21; exact limits): exactly 6 months."""
        self.history_for(self.sofia, D(2026, 6, 30))
        settlement = self.terminate(self.sofia, D(2026, 6, 30), "desahucio_empleador")
        common = {
            "DO_PREAV": 11749.90,
            "DO_NAV": 20000.00,
            "DO_VAC_NOD": 10071.34,
            "DO_SFS": 1522.17,
            "DO_AFP": 1437.05,
            "DO_ISR": 1864.07,
        }
        cases = (
            ("mayor", {"DO_CES": 21821.23, "DO_NETO": 98819.18}),
            ("menor", {"DO_CES": 10071.34, "DO_NETO": 87069.29}),
        )
        for option, expected in cases:
            with self.subTest(option=option):
                self.use("D21", option)
                self.assertAmounts(self.recompute(settlement), dict(common, **expected))

    def test_e8_marta(self):
        """E8 (R75, D23): art. 82 ordinal 5 with the approval reference."""
        self.history_for(self.marta, T)
        settlement = self.terminate(
            self.marta,
            T,
            "art82",
            art82_ordinal="5",
            resolution_reference="Resolución de prueba 001",
        )
        self.assertAmounts(
            settlement,
            {
                "DO_PREAV": None,
                "DO_CES": None,
                "DO_ASIST": 83927.82,
                "DO_NAV": 37500.00,
                "DO_VAC_NOD": 14687.37,
                "DO_SFS": 1966.50,
                "DO_AFP": 1856.53,
                "DO_ISR": 24780.98,
                "DO_NETO": 157511.18,
            },
        )
        self.use("D6", "marginal")
        self.assertAmounts(
            self.recompute(settlement), {"DO_ISR": 21154.28, "DO_NETO": 161137.88}
        )
        self.use("D23", "solo_anios_completos")
        self.assertAmounts(self.recompute(settlement), {"DO_ASIST": 62945.87})
        self.assertEqual(settlement.l10n_do_term_details["DO_ASIST"]["days"], 30)

    def test_e9_ramon(self):
        """E9 (R77, D23): art. 82 ordinal 2, with Lucía as payee."""
        self.history_for(self.ramon, D(2026, 5, 31))
        lucia = self.env["res.partner"].create({"name": "Lucía Vidal Ejemplo"})
        record = self.record(
            self.ramon, D(2026, 5, 31), "art82", art82_ordinal="2"
        )
        with self.assertRaises(UserError):
            record.with_user(self.officer).action_confirm()
        record.payee_ids.create(
            {
                "termination_id": record.id,
                "partner_id": lucia.id,
                "identification": "99900000219",
                "basis": "designado",
                "share": 100.0,
            }
        )
        record.with_user(self.officer).action_confirm()
        settlement = record.settlement_id
        self.assertAmounts(settlement, {"DO_ASIST": 81829.63, "DO_NAV": 12500.00})
        self.use("D23", "solo_anios_completos")
        self.assertAmounts(self.recompute(settlement), {"DO_ASIST": 75535.04})

    def test_e10_pablo(self):
        """E10 (R72, D20): a dismissal pays the base only."""
        self.history_for(self.pablo, D(2026, 4, 15))
        settlement = self.terminate(
            self.pablo, D(2026, 4, 15), "despido", date_ministry=D(2026, 4, 16)
        )
        self.assertAmounts(
            settlement,
            {
                "DO_PREAV": None,
                "DO_CES": None,
                "DO_SAL": 17500.00,
                "DO_NAV": 10208.33,
                "DO_VAC_NOD": 17624.84,
                "DO_SFS": 1067.80,
                "DO_AFP": 1008.08,
                "DO_ISR": 0.00,
                "DO_NETO": 43257.29,
            },
        )
        self.use("D20", "escala_180_primer_anio")
        self.assertAmounts(
            self.recompute(settlement),
            {
                "DO_VAC_NOD": None,
                "DO_SFS": 532.00,
                "DO_AFP": 502.25,
                "DO_NETO": 26674.08,
            },
        )

    def test_e11_irene(self):
        """E11 (R78, D25): the worker's notice not given, deducted or not."""
        self.history_for(self.irene, D(2026, 8, 14))
        record = self.record(self.irene, D(2026, 8, 14), "desahucio_trabajador")
        with self.assertRaises(UserError) as error:
            record.with_user(self.officer).with_context(
                lang="es_DO"
            ).action_confirm()
        self.assertIn(
            "Cuando el trabajador no dio el preaviso, ¿se descuenta de la "
            "liquidación?",
            str(error.exception),
        )
        self.use("D25", "no_descontar")
        record.with_user(self.officer).action_confirm()
        settlement = record.settlement_id.with_context(lang="es_DO")
        base = {
            "DO_SAL": 18723.40,
            "DO_NAV": 24893.62,
            "DO_VAC_NOD": 13428.45,
            "DO_SFS": 977.42,
            "DO_AFP": 922.76,
            "DO_ISR": 0.00,
        }
        self.recompute(settlement)
        self.assertEqual(settlement.l10n_do_term_adw, "1,680.860553")
        self.assertAmounts(
            settlement, dict(base, DO_PREAV_TRAB=None, DO_NETO=55145.29)
        )
        self.assertEqual(
            self.messages(settlement, "T-I1"),
            [
                "Preaviso no dado por el trabajador: 47,064.10 (CT art. 79). "
                "Descontado: 0.00. Sin descontar: 47,064.10."
            ],
        )
        self.use("D25", "descontar")
        self.recompute(settlement)
        self.assertAmounts(
            settlement, dict(base, DO_PREAV_TRAB=30251.67, DO_NETO=24893.62)
        )
        self.assertEqual(
            self.messages(settlement, "T-I1"),
            [
                "Preaviso no dado por el trabajador: 47,064.10 (CT art. 79). "
                "Descontado: 30,251.67. Sin descontar: 16,812.43."
            ],
        )

    def test_e13_hugo(self):
        """E13 (R74, D24): service from 1990: stops naming D24;
        ``quince_dias`` 826 days; ``monto_manual`` the amount typed."""
        self.history_for(self.hugo, T)
        record = self.record(self.hugo, T, "desahucio_empleador")
        with self.assertRaises(UserError) as error:
            record.with_user(self.officer).with_context(
                lang="es_DO"
            ).action_confirm()
        self.assertIn("29 de mayo de 1992", str(error.exception))
        self.use("D24", "quince_dias")
        record.with_user(self.officer).action_confirm()
        settlement = record.settlement_id
        self.assertAmounts(settlement, {"DO_CES": 1733109.53})
        self.assertEqual(settlement.l10n_do_term_details["DO_CES"]["days"], 826)
        self.use("D24", "monto_manual")
        with self.assertRaises(UserError):
            self.recompute(settlement)
        settlement.input_line_ids.create(
            {
                "payslip_id": settlement.id,
                "code": "DO_CES",
                "name": "Monto acordado con la asesora de prueba",
                "contract_id": settlement.contract_id.id,
                "amount": 1500000.0,
            }
        )
        self.assertAmounts(self.recompute(settlement), {"DO_CES": 1500000.00})
