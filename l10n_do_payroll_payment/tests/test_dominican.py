# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 21-23 and 28 of specs/payroll_payment_batch.md (R45-R47,
R51), the execution-date warning with the holidays of l10n_do_payroll (R52) and
the net-pay items of a pay run posted as one entry (R8)."""

from datetime import datetime

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import DB1_NOTE, MODULE, D, DoPaymentCase


@tagged("post_install", "-at_install")
class TestDominican(DoPaymentCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slip_ana = cls._confirmed(cls.ana)
        cls.slip_dario = cls._confirmed(cls.dario)

    # Test 21

    def test_21_net_pay_rule(self):
        """Test 21 (R45): after install DO_NETO is the net-pay rule; DO_SFS,
        DO_AFP and DO_ISR are not, nor any other rule l10n_do_payroll ships."""
        rules = self.env["ir.model.data"].search(
            [("module", "=", "l10n_do_payroll"), ("model", "=", "hr.salary.rule")]
        )
        flagged = (
            self.env["hr.salary.rule"]
            .browse(rules.mapped("res_id"))
            .filtered("is_net_pay")
            .mapped("code")
        )
        self.assertEqual(flagged, ["DO_NETO"])
        for xmlid in ("rule_do_sfs", "rule_do_afp", "rule_do_isr"):
            self.assertFalse(self.env.ref(f"l10n_do_payroll.{xmlid}").is_net_pay)
        # R5, R7: each payslip has its net-pay item, with the work contact.
        item = self.slip_ana._net_pay_item()
        self.assertEqual(item.account_id.code, "21010600")
        self.assertEqual(item.credit, 52967.35)
        self.assertEqual(item.partner_id, self.ana.work_contact_id)
        self.assertEqual(self.slip_dario._net_pay_item().credit, 37193.35)

    # Test 22

    def test_22_no_db1_answer(self):
        """Test 22 (R46): with no answer to DB1, Pagar por banco stops with
        l10n_do_payroll's D-E4 naming DB1, and no order is created."""
        self.env.cr.execute(
            "DELETE FROM l10n_do_payroll_decision_answer WHERE id = %s",
            (self.db1.id,),
        )
        self.env.invalidate_all()
        Order = self.env["account.payment.order"]
        before = Order.search_count([("payroll_order", "=", True)])
        with self.assertRaises(UserError) as error:
            self.pay(self.slip_ana | self.slip_dario)
        message = str(error.exception)
        self.assertIn("DB1", message)
        self.assertIn(
            "¿Cómo consta que el salario puede pagarse por transferencia bancaria?",
            message,
        )
        self.assertIn("necesita una decisión", message)
        self.assertEqual(Order.search_count([("payroll_order", "=", True)]), before)

    def test_46_answer_from_execution_date(self):
        """R46: the answer in force on the execution date counts: an answer from
        2026-04-01 does not cover an order executed on 2026-03-31."""
        self.env.cr.execute(
            "DELETE FROM l10n_do_payroll_decision_answer WHERE id = %s",
            (self.db1.id,),
        )
        self.env.invalidate_all()
        self._answer_db1("convenio_colectivo", D(2026, 4, 1), note=DB1_NOTE)
        with self.assertRaisesRegex(UserError, "DB1"):
            self.pay(self.slip_ana)
        result = self.pay(self.slip_ana, date=D(2026, 4, 1))
        self.assertTrue(result["order"])

    def test_46_db1_options(self):
        """R46: DB1 has the two options of the spec, nothing pre-selected, and
        the collective agreement needs its reference in the notes."""
        decision = self.env.ref(f"{MODULE}.decision_db1")
        self.assertEqual(decision.code, "DB1")
        self.assertEqual(
            decision.option_ids.mapped("code"),
            ["aceptacion_individual", "convenio_colectivo"],
        )
        self.assertEqual(
            decision.question,
            "¿Cómo consta que el salario puede pagarse por transferencia bancaria?",
        )
        with self.assertRaises(ValidationError):
            self._answer_db1("convenio_colectivo", D(2026, 2, 1))
        with self.assertRaises(ValidationError):
            self._answer_db1("convenio_colectivo", D(2026, 2, 1), note="   ")
        self.assertTrue(self._answer_db1("aceptacion_individual", D(2026, 2, 1)))

    # Test 23

    def test_23_individual_acceptance(self):
        """Test 23 (R46, R47): DB1 answered aceptacion_individual; Ana accepted
        on 2025-01-02, Darío has no date: the order has Ana only and Darío is
        skipped with DO-S1."""
        self._answer_db1("aceptacion_individual", D(2026, 1, 1))
        self.ana.with_user(self.manager).l10n_do_transfer_accepted_date = D(2025, 1, 2)
        result = self.pay(self.slip_ana | self.slip_dario)
        self.assertEqual(
            self.lines_table(result["order"]),
            [("Ana Ficticia Pérez", "001234500011", 52967.35)],
        )
        self.assertEqual(self.skipped(result), {"Darío Muestra Peña": "DO-S1"})
        self.assertIn(
            "(Darío Muestra Peña): no consta que el empleado aceptara cobrar por "
            "transferencia (decisión DB1).",
            self.skipped_text(result),
        )

    def test_47_accepted_after_execution_date(self):
        """R47: an acceptance dated after the execution date does not count."""
        self._answer_db1("aceptacion_individual", D(2026, 1, 1))
        self.ana.l10n_do_transfer_accepted_date = D(2026, 4, 1)
        with self.assertRaises(UserError) as error:
            self.pay(self.slip_ana)
        self.assertIn("DB1", str(error.exception))
        self.ana.l10n_do_transfer_accepted_date = D(2026, 3, 31)
        self.assertTrue(self.pay(self.slip_ana)["order"])

    def test_47_acceptance_is_not_duplicated(self):
        """R47: duplicating an employee does not copy the acceptance."""
        self.ana.write(
            {
                "l10n_do_transfer_accepted_date": D(2025, 1, 2),
                "l10n_do_transfer_document": b"UERGIGZpY3RpY2lv",
                "l10n_do_transfer_document_name": "aceptacion.pdf",
            }
        )
        copied = [name for name in self.ana.copy_data()[0] if "transfer" in name]
        self.assertFalse(copied)

    def test_47_payroll_users_only(self):
        """R47: the acceptance date and document are read and written by payroll
        users only."""
        officer_ana = self.ana.with_user(self.officer)
        officer_ana.l10n_do_transfer_accepted_date = D(2025, 1, 2)
        self.assertEqual(officer_ana.l10n_do_transfer_accepted_date, D(2025, 1, 2))
        officer_ana.l10n_do_transfer_document = b"UERGIGZpY3RpY2lv"
        officer_ana.l10n_do_transfer_document_name = "aceptacion.pdf"
        hr_ana = self.ana.with_user(self.hr_user)
        with self.assertRaises(AccessError):
            hr_ana.read(["l10n_do_transfer_accepted_date"])
        with self.assertRaises(AccessError):
            hr_ana.read(["l10n_do_transfer_document"])
        with self.assertRaises(AccessError):
            hr_ana.write({"l10n_do_transfer_accepted_date": D(2025, 1, 3)})

    # Test 28

    def test_28_no_dominican_account_type(self):
        """Test 28 (R51): Ana's account without a Dominican account type: Pagar
        por banco skips her with DO-S2; Darío's line is created."""
        self.ana_account.l10n_do_account_type = False
        result = self.pay(self.slip_ana | self.slip_dario)
        self.assertEqual(
            self.lines_table(result["order"]),
            [("Darío Muestra Peña", "0712300044", 37193.35)],
        )
        self.assertEqual(self.skipped(result), {"Ana Ficticia Pérez": "DO-S2"})
        self.assertIn(
            "(Ana Ficticia Pérez): la cuenta 001234500011 no tiene tipo de cuenta "
            "dominicano (ahorro o corriente).",
            self.skipped_text(result),
        )
        # The order can be confirmed: the Banesco check has nothing to refuse.
        self.confirm(result["order"])
        self.assertEqual(result["order"].state, "open")

    # R52 and question 5 of issue #330

    def _company(self):
        """The company, read in the test's language."""
        return self.env["res.company"].browse(self.company.id)

    def test_52_holidays_of_the_company_calendar(self):
        """R52, R17: the holidays l10n_do_payroll loads into the company's
        schedule give warning P-W1, which names the Labour Code for a
        Dominican company; a working day gives none; confirming works."""
        self.env.user.tz = "America/Santo_Domingo"
        calendar = self.company.resource_calendar_id
        calendar.tz = "America/Santo_Domingo"
        self.assertFalse(
            self._company()._payroll_date_warning(D(2026, 4, 3)),
            "no holiday is loaded yet",
        )
        self.env["l10n_do.payroll.holiday.load"].create(
            {"year": 2026, "calendar_ids": [(6, 0, calendar.ids)]}
        ).action_load()
        leaves = self.env["resource.calendar.leaves"].search(
            [
                ("calendar_id", "=", calendar.id),
                ("resource_id", "=", False),
                ("date_from", "<", datetime(2026, 4, 4)),
                ("date_to", ">", datetime(2026, 4, 3)),
            ]
        )
        self.assertTrue(leaves, "Good Friday 2026 is a public holiday")
        warning = self._company()._payroll_date_warning(D(2026, 4, 3))
        self.assertIn("no es día laborable", warning)
        self.assertIn("Código de Trabajo (art. 196)", warning)
        self.assertIn("art. 196", self._company()._payroll_date_warning(D(2026, 3, 29)))
        self.assertFalse(self._company()._payroll_date_warning(D(2026, 3, 31)))
        order = self.pay(self.slip_ana | self.slip_dario, date=D(2026, 4, 3))["order"]
        self.assertIn("art. 196", order.with_user(self.manager).payroll_date_warning)
        self.confirm(order)
        self.assertEqual(order.state, "open")

    def test_q5_other_country(self):
        """Question 5 of issue #330: the Labour Code sentence is Dominican; a
        company of another country gets the warning without it."""
        # base_vat, when installed, checks the tax ID against the new country
        company = self.company.with_context(no_vat_validation=True)
        company.country_id = self.env.ref("base.es")
        warning = self._company()._payroll_date_warning(D(2026, 3, 29))
        self.assertTrue(warning)
        self.assertNotIn("196", warning)

    # R8 with l10n_do_payroll's one entry per pay run

    def test_08_one_entry_per_run(self):
        """R8 (l10n_do_payroll R86): with one entry per pay run, each payslip
        still has one net-pay item linked to it, and the run is paid by bank."""
        self.company.l10n_do_payroll_posting = "run"
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Abril 2026",
                "date_start": D(2026, 4, 1),
                "date_end": D(2026, 4, 30),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        slips = self.env["hr.payslip"]
        for employee in (self.ana, self.dario):
            slip = self.payslip(employee, 2026, 4)
            slip.payslip_run_id = run
            slips |= slip
        for slip in slips:
            slip.action_payslip_done()
        run.close_payslip_run()
        move = slips.move_id
        self.assertEqual(len(move), 1, "one entry for the run")
        for slip in slips:
            item = slip._net_pay_item()
            self.assertEqual(item.move_id, move)
            self.assertEqual(item.partner_id, slip.employee_id.work_contact_id)
            self.assertEqual(
                item.credit, slip.line_ids.filtered(lambda x: x.code == "DO_NETO").total
            )
        result = self.pay(slips, date=D(2026, 4, 30))
        self.assertFalse(result["skipped"])
        self.assertEqual(len(result["order"].sudo().payment_line_ids), 2)
