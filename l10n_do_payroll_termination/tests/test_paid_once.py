# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Nobody is paid twice at the end (R9, R27, R29, R56, R62, R71, R80, R82 of
specs/l10n_do_payroll_statutory_pay.md): salary already paid, vacation days
paid before, a Christmas salary already paid, also with a settlement made,
cancelled or reversed and made again; and the amounts come from the reason a
person chose, whatever else changes."""

from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .settlement import TERMINATION, DoSettlementCase

T = D(2026, 9, 30)
E1 = {
    "DO_SAL": 60000.00,
    "DO_PREAV": 70499.37,
    "DO_CES": 322282.84,
    "DO_NAV": 45000.00,
    "DO_VAC_NOD": 22660.51,
    "DO_NETO": 507530.72,
}


@tagged("post_install", "-at_install")
class TestPaidOnce(DoSettlementCase):
    def reverse(self, slip):
        slip.with_user(self.manager).with_context(
            l10n_do_reversal_reason="Liquidación de prueba corregida"
        ).refund_sheet()
        self.assertTrue(slip.l10n_do_reversed)

    # Salary ---------------------------------------------------------------------------

    def test_salary_of_a_confirmed_regular_payslip(self):
        """R9, R80: September's regular payslip is confirmed: the settlement
        pays no salary again, and still counts it in the average daily wage
        and the Christmas salary."""
        self.history_for(self.ana, T)
        self.payslip(self.ana, 2026, 9).action_payslip_done()
        settlement = self.terminate(self.ana, T, "desahucio_empleador")
        self.assertAmounts(
            settlement,
            {
                "DO_SAL": None,
                "DO_PREAV": 70499.37,
                "DO_CES": 322282.84,
                "DO_NAV": 45000.00,
            },
        )

    def test_salary_paid_with_the_vacation(self):
        """R9, R56: the vacation pay paid in advance the salary of 1-19 July;
        a settlement on 31 July pays the month's salary less that, nothing
        twice, also once cancelled and made again."""
        leave = self.vacation(self.tomas, D(2026, 7, 20), D(2026, 8, 5))
        self.pay(leave, pay_date=D(2026, 7, 17)).action_payslip_done()
        self.history_for(self.tomas, D(2026, 7, 31))
        settlement = self.terminate(
            self.tomas, D(2026, 7, 31), "mutuo_consentimiento"
        )
        expected = {"DO_SAL": 34800.00, "DO_SAL_ADEL": -34800.00}
        self.assertAmounts(settlement, expected)
        record = settlement.l10n_do_termination_id
        settlement.action_payslip_cancel()
        self.assertEqual(record.state, "confirmada")
        self.assertFalse(record.settlement_id)
        record.with_user(self.officer).action_create_settlement()
        self.assertNotEqual(record.settlement_id, settlement)
        self.assertAmounts(record.settlement_id, expected)

    # Vacation -------------------------------------------------------------------------

    def rosa_history(self):
        self.history(self.rosa, (2025, 10), (2026, 6), 60000.0)
        self.history(self.rosa, (2026, 7), (2026, 8), 66000.0)
        self.allocate(self.rosa, 14, D(2026, 3, 1))

    def test_vacation_paid_before(self):
        """R62: five of Rosa's 14 days taken and paid in August: the payout is
        9 + 7 = 16 days, 44,313.89."""
        self.rosa_history()
        leave = self.vacation(self.rosa, D(2026, 8, 3), D(2026, 8, 7))
        self.pay(leave, pay_date=D(2026, 7, 31)).action_payslip_done()
        settlement = self.terminate(self.rosa, T, "desahucio_empleador")
        self.assertEqual(settlement.l10n_do_term_details["DO_VAC_NOD"]["days"], 16)
        self.assertAmounts(settlement, {"DO_VAC_NOD": 44313.89})

    def test_vacation_paid_after_the_end(self):
        """R62: a vacation after T paid before the termination is not paid
        again; one approved and not paid is paid out."""
        self.rosa_history()
        leave = self.vacation(self.rosa, D(2026, 10, 5), D(2026, 10, 9))
        record = self.record(self.rosa, T, "mutuo_consentimiento")
        record.with_user(self.officer).action_confirm()
        settlement = record.settlement_id
        self.assertEqual(settlement.l10n_do_term_details["DO_VAC_NOD"]["days"], 21)
        self.assertAmounts(settlement, {"DO_VAC_NOD": 58161.98})
        settlement.action_payslip_cancel()
        self.pay(leave, pay_date=D(2026, 9, 25)).action_payslip_done()
        record.with_user(self.officer).action_create_settlement()
        self.assertEqual(
            record.settlement_id.l10n_do_term_details["DO_VAC_NOD"]["days"], 16
        )

    # Christmas ------------------------------------------------------------------------

    def christmas(self, employee, pay_date):
        slip = self.env["hr.payslip"]._l10n_do_christmas_new(
            employee, 2026, pay_date, journal=self.journal
        )
        slip.compute_sheet()
        return slip

    def test_christmas_already_paid(self):
        """R27, R29: a Christmas salary of the year already paid is not paid
        again by the settlement (T-I3); once that payslip is reversed, the
        settlement pays it."""
        self.history_for(self.ana, T)
        paid = self.christmas(self.ana, D(2026, 9, 25))
        self.assertAmounts(paid, {"DO_NAV": 60000.00})
        paid.action_payslip_done()
        settlement = self.terminate(self.ana, T, "desahucio_empleador")
        self.assertAmounts(settlement, {"DO_NAV": None, "DO_PREAV": 70499.37})
        self.recompute(settlement.with_context(lang="es_DO"))
        self.assertEqual(
            self.messages(settlement, "T-I3"),
            [
                "Salario de Navidad de 2026 ya pagado: 60,000.00; adeudado hasta "
                "la fecha de terminación: 45,000.00."
            ],
        )
        self.reverse(paid)
        self.assertAmounts(self.recompute(settlement), {"DO_NAV": 45000.00})
        self.settle(settlement)

    def test_christmas_paid_by_the_settlement(self):
        """R27, R29: after the settlement paid the Christmas salary, a Christmas
        payslip of the year is refused (N-E1); once the settlement is
        reversed, it is accepted."""
        self.history_for(self.ana, T)
        settlement = self.settle(self.terminate(self.ana, T, "desahucio_empleador"))
        self.history(self.ana, (2026, 9), (2026, 11), 60000.0)
        december = self.christmas(self.ana, D(2026, 12, 18))
        self.assertIn(
            settlement._l10n_do_label(), " ".join(self.messages(december, "N-E1"))
        )
        with self.assertRaises(UserError):
            december.action_payslip_done()
        self.reverse(settlement)
        december.compute_sheet()
        december.action_payslip_done()

    def test_christmas_confirmed_with_the_settlement(self):
        """R27, R29: a Christmas payslip and the settlement confirmed together
        would both pay the Christmas salary: refused; confirmed alone, the
        Christmas payslip leaves nothing for the settlement."""
        self.history_for(self.ana, T)
        settlement = self.terminate(self.ana, T, "desahucio_empleador")
        self.assertAmounts(settlement, {"DO_NAV": 45000.00})
        christmas = self.christmas(self.ana, D(2026, 9, 25))
        self.assertAmounts(christmas, {"DO_NAV": 60000.00})
        with self.assertRaises(UserError):
            (settlement | christmas).with_context(
                without_compute_sheet=True
            ).action_payslip_done()
        self.assertEqual((settlement | christmas).mapped("state"), ["verify"] * 2)
        christmas.action_payslip_done()
        self.assertAmounts(self.recompute(settlement), {"DO_NAV": None})

    def test_christmas_confirmed_between(self):
        """R29: a Christmas payslip confirmed after the settlement was
        computed. Paid in another month, the settlement confirmed without
        computing it again is refused rather than paying it twice; paid in
        the settlement's month, confirming computes the settlement again
        (issue #344), and it pays no Christmas salary."""
        self.history_for(self.ana, T)
        settlement = self.terminate(self.ana, T, "desahucio_empleador")
        self.assertAmounts(settlement, {"DO_NAV": 45000.00})
        august = self.christmas(self.ana, D(2026, 8, 25))
        august.action_payslip_done()
        with self.assertRaises(UserError):
            settlement.with_context(without_compute_sheet=True).action_payslip_done()
        self.reverse(august)
        self.recompute(settlement)
        self.assertAmounts(settlement, {"DO_NAV": 45000.00})
        self.christmas(self.ana, D(2026, 9, 25)).action_payslip_done()
        settlement.with_context(without_compute_sheet=True).action_payslip_done()
        self.assertEqual(settlement.state, "done")
        self.assertAmounts(settlement, {"DO_NAV": None})

    # Made, cancelled, reversed and made again -----------------------------------------

    def test_made_reversed_and_made_again(self):
        """R71, R80, R82: a reversed settlement gives the record back, with the
        version's end and the TSS exit taken back; made again, it pays the
        same; only one settlement of the record is in force."""
        self.history_for(self.ana, T)
        first = self.settle(self.terminate(self.ana, T, "desahucio_empleador"))
        record = first.l10n_do_termination_id
        version = self.ana.l10n_do_version_on(T)
        self.assertEqual(version.contract_date_end, T)
        with self.assertRaises(UserError):
            record.with_user(self.officer).action_create_settlement()
        self.reverse(first)
        self.assertEqual(record.state, "confirmada")
        self.assertFalse(record.settlement_id)
        self.assertFalse(version.contract_date_end)
        self.assertFalse(record.tss_change_ids)
        record.with_user(self.officer).action_create_settlement()
        second = record.settlement_id
        self.assertNotEqual(first, second)
        self.assertAmounts(second, E1)
        self.settle(second)
        self.assertEqual(record.state, "liquidada")
        self.assertEqual(version.contract_date_end, T)
        self.assertEqual(len(record.tss_change_ids), 1)

    def test_another_reason_needs_a_new_record(self):
        """R71: after the settlement is reversed, another reason is a new
        record; the old one then cannot make a settlement again."""
        self.history_for(self.ana, T)
        first = self.settle(self.terminate(self.ana, T, "desahucio_empleador"))
        old = first.l10n_do_termination_id
        with self.assertRaises(UserError):
            self.record(self.ana, T, "mutuo_consentimiento")
        self.reverse(first)
        new = self.record(self.ana, T, "mutuo_consentimiento")
        new.with_user(self.officer).action_confirm()
        self.assertAmounts(
            new.settlement_id,
            {"DO_PREAV": None, "DO_CES": None, "DO_NAV": 45000.00},
        )
        with self.assertRaises(UserError):
            old.with_user(self.officer).action_create_settlement()

    def test_one_settlement_in_force(self):
        """H3 D-C8: a second settlement of the same end cannot be confirmed."""
        self.history_for(self.ana, T)
        first = self.settle(self.terminate(self.ana, T, "desahucio_empleador"))
        record = first.l10n_do_termination_id
        values = dict(record._l10n_do_settlement_values())
        second = self.env["hr.payslip"].create(values)
        second.compute_sheet()
        self.assertTrue(self.messages(second, "D-C8"))
        with self.assertRaises(UserError):
            second.action_payslip_done()

    # The reason, and only the reason --------------------------------------------------

    def test_what_each_reason_pays(self):
        """R72: Ana, T 2026-09-30, no notice given: each reason pays its own
        items, and always the base (salary, Christmas salary, vacation)."""
        self.history_for(self.ana, T)
        self.use("D25", "no_descontar")
        judgment = {"resolution_reference": "Sentencia de prueba 7"}
        cases = (
            ("desahucio_empleador", {}, {"DO_PREAV": 70499.37, "DO_CES": 322282.84}),
            ("desahucio_trabajador", {}, {}),
            ("despido", {}, {}),
            (
                "despido_injustificado",
                judgment,
                {"DO_PREAV": 70499.37, "DO_CES": 322282.84},
            ),
            ("dimision", {}, {}),
            (
                "dimision_justificada",
                judgment,
                {"DO_PREAV": 70499.37, "DO_CES": 322282.84},
            ),
            ("mutuo_consentimiento", {}, {}),
            ("fin_contrato", {}, {}),
            # 5 × 15 + 10 = 85 days (8 months beyond the years).
            ("art82", {"art82_ordinal": "1"}, {"DO_ASIST": 214015.95}),
            ("fuerza_mayor", {}, {}),
            ("jubilacion", {"contributory_pension": "no"}, {}),
        )
        for reason, extra, paid in cases:
            with self.subTest(reason=reason):
                record = self.record(self.ana, T, reason, **extra)
                record.with_user(self.officer).action_confirm()
                settlement = record.settlement_id
                expected = {
                    "DO_SAL": 60000.00,
                    "DO_NAV": 45000.00,
                    "DO_VAC_NOD": 22660.51,
                    "DO_PREAV": None,
                    "DO_CES": None,
                    "DO_ASIST": None,
                    "DO_ATRASO": None,
                }
                expected.update(paid)
                self.assertAmounts(settlement, expected)
                # Reversed, so that the next reason is a new record.
                self.settle(settlement)
                self.reverse(settlement)

    def test_nothing_else_changes_what_the_reason_pays(self):
        """R71, R72: the other fields of the record (Ministry date, document
        references, notice given after confirming is impossible) and its
        attachments leave the amounts as they are."""
        self.history_for(self.ana, T)
        settlement = self.terminate(self.ana, T, "desahucio_empleador")
        record = settlement.l10n_do_termination_id
        before = self.amounts(settlement)
        form = Form(record)
        form.date_ministry = D(2026, 10, 1)
        form.document_reference = "Carta de prueba"
        form.resolution_reference = "Referencia de prueba"
        form.save()
        self.env["ir.attachment"].create(
            {
                "name": "carta.txt",
                "raw": b"Carta de prueba",
                "res_model": TERMINATION,
                "res_id": record.id,
            }
        )
        self.assertEqual(record.reason, "desahucio_empleador")
        self.assertEqual(self.amounts(self.recompute(settlement)), before)
        with self.assertRaises(UserError):
            record.write({"date_communicated": D(2026, 9, 1)})
