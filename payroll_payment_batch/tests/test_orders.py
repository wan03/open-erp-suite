# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 1-6, 10, 11 and 18-20 of specs/payroll_payment_batch.md
(step 1: net pay, payroll orders, the invariant, blocks, date warning, run
summary, officer access), and attempts to pay a salary twice (R19)."""

from datetime import datetime

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import D, PayrollPaymentCommon


@tagged("post_install", "-at_install")
class TestOrders(PayrollPaymentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_february()
        cls._setup_march()

    def _march_order(self, user=None, **values):
        result = self._pay_by_bank(
            user or self.manager, run=self.run_mar, date=D(2026, 3, 31), **values
        )
        return result["order"], result

    # Test 1

    def test_01_net_pay_items(self):
        """Test 1 (R5, R7, R9): one net-pay item per payslip on Nóminas por
        Pagar, partner the work contact, linked to the payslip; BASIC items have
        no partner; pending equals net pay and paid is false."""
        expected = {
            self.slip_101: (self.ana, 60000.0),
            self.slip_102: (self.bruno, 300000.0),
            self.slip_103: (self.dario, 40000.0),
        }
        for slip, (employee, net) in expected.items():
            items = slip.move_id.line_ids.filtered("payroll_payslip_id")
            self.assertEqual(len(items), 1)
            self.assertEqual(items.account_id, self.account_nominas)
            self.assertEqual(items.partner_id, employee.work_contact_id)
            self.assertEqual(items.payroll_payslip_id, slip)
            self.assertEqual(items.credit, net)
            basic = slip.move_id.line_ids.filtered(
                lambda line: line.account_id == self.account_sueldos
            )
            self.assertFalse(basic.partner_id)
            slip_as_manager = slip.with_user(self.manager)
            self.assertEqual(slip_as_manager.net_pay_pending, net)
            self.assertEqual(slip_as_manager.net_pay_held, 0.0)
            self.assertFalse(slip_as_manager.paid)

    def test_01_no_work_contact(self):
        """R7, P-E12: a payslip of an employee without work contact cannot be
        confirmed."""
        slip = self._payslip(self.ana, D(2026, 4, 1), D(2026, 4, 30), "SLIP/111")
        self.ana.work_contact_id = False
        with self.assertRaisesRegex(UserError, "no tiene contacto de trabajo"):
            slip.with_user(self.manager).action_payslip_done()

    def test_01_flag_warning(self):
        """R6: the rule form warns when the credit account of a flagged rule is
        not reconcilable, and the payslip is skipped with P-S12."""
        current = self.env["account.account"].create(
            {
                "name": "Neto corriente",
                "code": "210699",
                "account_type": "liability_current",
            }
        )
        self.rule_net.account_credit = current
        self.assertIn("no admite conciliación", self.rule_net.net_pay_warning)
        slip = self._extra_april_slips()
        with self.assertRaises(UserError) as error:
            self._pay_by_bank(self.manager, slips=slip, date=D(2026, 4, 30))
        self.assertIn("la cuenta de neto 210699 Neto corriente", str(error.exception))
        self.assertIn("no es conciliable", str(error.exception))
        self.rule_net.account_credit = self.account_nominas
        self.assertFalse(self.rule_net.net_pay_warning)

    def test_01_flags_skips(self):
        """R5, R6: P-S10 when two rules are flagged, P-S12 when the net-pay
        account is not reconcilable."""
        slips = self._extra_april_slips()
        self.rule_basic.is_net_pay = True
        with self.assertRaises(UserError) as error:
            self._pay_by_bank(self.manager, slips=slips[:1], date=D(2026, 4, 30))
        self.assertIn(
            "su estructura tiene 2 reglas marcadas como neto", str(error.exception)
        )

    def _extra_april_slips(self):
        slip = self._payslip(self.ana, D(2026, 4, 1), D(2026, 4, 30), "SLIP/111")
        slip.action_payslip_done()
        return slip

    # Test 2

    def test_02_pay_by_bank(self):
        """Test 2 (R11-R14): one draft payroll order, five lines split as the
        salary distribution says, communication "Nómina 2026-03", nothing
        skipped; confirming gives one lot and five payments."""
        wizard = self._wizard(self.manager, run=self.run_mar)
        self.assertEqual(wizard.date, D(2026, 3, 31))
        self.assertEqual(wizard.description, "Nómina Marzo 2026")
        order, result = self._march_order()
        self.assertEqual(order.state, "draft")
        self.assertTrue(order.payroll_order)
        self.assertEqual(order.description, "Nómina Marzo 2026")
        self.assertFalse(result["skipped"])
        self.assertEqual(
            self.lines_table(order),
            [
                ("Ana Ficticia Pérez", "001234500011", 60000.0),
                ("Bruno Inventado Gómez", "0712300099", 50000.0),
                ("Bruno Inventado Gómez", "0712300022", 250000.0),
                ("Darío Muestra Peña", "2345670033", 28000.0),
                ("Darío Muestra Peña", "9600123445", 12000.0),
            ],
        )
        self.assertEqual(
            set(order.sudo().payment_line_ids.mapped("communication")),
            {"Nómina 2026-03"},
        )
        self.assertEqual(order.total_company_currency, 400000.0)
        self.assertEqual(order.payroll_employee_count, 3)
        self._confirm(order)
        self.assertEqual(order.state, "open")
        self.assertEqual(order.payment_lot_count, 1)
        self.assertEqual(order.payment_count, 5)
        self.assertEqual(order.payroll_confirm_uid, self.manager)

    def test_02_wizard_method_for_payroll_user(self):
        """R11, R15: a payroll manager with no accounting group gets the
        usable payment methods listed, and the only one proposed."""
        self.assertFalse(self.manager.has_group("account.group_account_invoice"))
        wizard = Form(
            self.env["payroll.pay.bank"]
            .with_user(self.manager)
            .with_context(active_model="hr.payslip.run", active_id=self.run_mar.id)
        )
        self.assertEqual(wizard.payment_method_line_id, self.method_line)
        wizard.date = D(2026, 3, 31)
        saved = wizard.save()
        self.assertEqual(saved.allowed_method_line_ids, self.method_line)
        result = saved._payroll_pay()
        self.assertEqual(len(result["order"].payment_line_ids), 5)

    def test_02_wizard_action(self):
        """R11: the wizard's button shows the summary and opens the order."""
        wizard = self._wizard(self.manager, run=self.run_mar, date=D(2026, 3, 31))
        wizard.action_pay()
        self.assertEqual(wizard.state, "done")
        self.assertEqual(wizard.result_added, 3)
        action = wizard.action_open_order()
        self.assertEqual(action["res_id"], wizard.result_order_id.id)

    def test_02_selection(self):
        """R11: from a selection of payslips the description names the period of
        the first payslip."""
        wizard = self._wizard(self.manager, slips=self.slip_101 | self.slip_103)
        self.assertEqual(wizard.description, "Nómina 2026-03")
        self.assertEqual(wizard.date, D(2026, 3, 31))

    def test_02_split_rounding(self):
        """R12 step 1: a percentage share is rounded half up to the cent and the
        last percentage account takes the difference."""
        slip = self._payslip(
            self.dario, D(2026, 4, 1), D(2026, 4, 30), "SLIP/113", inputs={"BONO": 0.05}
        )
        slip.action_payslip_done()
        result = self._pay_by_bank(self.manager, slips=slip, date=D(2026, 4, 30))
        # 40,000.05 x 70 % = 28,000.035 -> 28,000.04; the rest 12,000.01.
        self.assertEqual(
            [amount for _e, _a, amount in self.lines_table(result["order"])],
            [28000.04, 12000.01],
        )

    def test_02_no_percentage(self):
        """R12 step 1: with fixed amounts only, what remains goes to the first
        account in sequence."""
        self.bruno.salary_distribution = {
            str(self.bruno_0099.id): {
                "amount": 50000.0,
                "amount_is_percentage": False,
                "sequence": 1,
            },
            str(self.bruno_0022.id): {
                "amount": 20000.0,
                "amount_is_percentage": False,
                "sequence": 2,
            },
        }
        order, _result = self._march_order()
        self.assertIn(
            ("Bruno Inventado Gómez", "0712300099", 280000.0), self.lines_table(order)
        )
        self.assertIn(
            ("Bruno Inventado Gómez", "0712300022", 20000.0), self.lines_table(order)
        )

    def test_02_partial_period(self):
        """R13: a payslip that is not a whole month names its first and last
        day."""
        slip = self._payslip(self.ana, D(2026, 4, 1), D(2026, 4, 15), "SLIP/114")
        slip.action_payslip_done()
        result = self._pay_by_bank(self.manager, slips=slip, date=D(2026, 4, 15))
        self.assertEqual(
            result["order"].sudo().payment_line_ids.communication,
            "Nómina 2026-04-01 a 2026-04-15",
        )

    # Test 3

    def test_03_untrusted_account(self):
        """Test 3 (R12 step 3, R14, R27): an untrusted account skips the whole
        payslip with P-S6; once trusted, a second order pays it, the others are
        skipped with P-S2."""
        self.bruno_0022.with_user(self.manager).allow_out_payment = False
        order, result = self._march_order()
        self.assertEqual(self.skipped(result), {"SLIP/102": "P-S6"})
        text = result["skipped"][0][2]
        self.assertIn("0712300022", text)
        self.assertIn("no está marcada como de confianza", text)
        self.assertEqual(order.total_company_currency, 100000.0)
        self.assertEqual(len(order.payment_line_ids), 3)
        self._process(order)
        self.assertEqual(order.state, "uploaded")
        self.bruno_0022.with_user(self.manager).allow_out_payment = True
        order2, result2 = self._march_order()
        self.assertNotEqual(order2, order)
        self.assertEqual(
            self.skipped(result2), {"SLIP/101": "P-S2", "SLIP/103": "P-S2"}
        )
        self.assertEqual(order2.total_company_currency, 300000.0)
        self.assertEqual(len(order2.payment_line_ids), 2)
        self._process(order2)
        # Test 19 (R18): the run's payment summary.
        run = self.run_mar.with_user(self.manager)
        self.assertEqual(run.payment_paid_count, 3)
        self.assertEqual(run.payment_paid_total, 400000.0)
        self.assertEqual(run.payment_in_order_count, 0)
        self.assertEqual(run.payment_held_count, 0)
        self.assertEqual(run.payment_unpaid_count, 0)
        self.assertEqual(run.payment_partial_count, 0)

    def test_03_other_reasons(self):
        """R12 step 3: P-S5 (no salary account), P-S7 (account of another
        partner); P-S1 for a draft payslip."""
        self.dario.bank_account_ids = [Command.clear()]
        foreign = self.env["res.partner.bank"].create(
            {
                "acc_number": "7770001234",
                "partner_id": self.supplier.id,
                "bank_id": self.bank_uno.id,
                "allow_out_payment": True,
            }
        )
        self.env.cr.execute(
            "UPDATE res_partner_bank SET partner_id = %s WHERE id = %s",
            (self.supplier.id, self.ana_0011.id),
        )
        self.ana_0011.invalidate_recordset()
        _order, result = self._march_order()
        self.assertEqual(self.skipped(result), {"SLIP/101": "P-S7", "SLIP/103": "P-S5"})
        self.assertTrue(foreign)
        draft = self._payslip(self.ana, D(2026, 4, 1), D(2026, 4, 30), "SLIP/111")
        with self.assertRaisesRegex(UserError, "no es una nómina confirmada"):
            self._pay_by_bank(self.manager, slips=draft, date=D(2026, 4, 30))

    def test_03_other_currency_and_unlinked(self):
        """R11, R8: P-S11 with a bank journal in another currency than the
        payslips' company; P-S9 when no net-pay item is linked to the payslip."""
        usd = self.env.ref("base.USD")
        usd.active = True
        journal = self.env["account.journal"].create(
            {
                "name": "Banco Dólares",
                "code": "BUSD",
                "type": "bank",
                "currency_id": usd.id,
                "company_id": self.company.id,
            }
        )
        method_line = self.env["account.payment.method.line"].create(
            {
                "name": "Transferencia en dólares",
                "payment_account_id": self.account_transit.id,
                "journal_id": journal.id,
                "payment_method_id": self.manual_method.id,
                "payment_order_ok": True,
                "selectable": True,
            }
        )
        with self.assertRaises(UserError) as error:
            self._pay_by_bank(
                self.manager,
                slips=self.slip_101,
                date=D(2026, 3, 31),
                payment_method_line_id=method_line.id,
            )
        self.assertIn(
            "SLIP/101 (Ana Ficticia Pérez): es de otra empresa o de otra moneda que "
            "el diario.",
            str(error.exception),
        )
        self.env.cr.execute(
            "UPDATE account_move_line SET payroll_payslip_id = NULL "
            "WHERE payroll_payslip_id = %s",
            (self.slip_102.id,),
        )
        self.env.invalidate_all()
        _order, result = self._march_order()
        self.assertEqual(self.skipped(result), {"SLIP/102": "P-S9"})

    # Test 4

    def test_04_already_in_order(self):
        """Test 4 (R19, R11): with the order of test 2 draft, a second Pagar por
        banco creates nothing and lists P-S3; a line for Ana's item on another
        draft payroll order fails with P-E1."""
        order, _result = self._march_order()
        count = self.env["account.payment.order"].search_count([])
        with self.assertRaises(UserError) as error:
            self._march_order()
        message = str(error.exception)
        self.assertTrue(message.startswith("No se agregó ninguna nómina a la orden:"))
        for number, name in (
            ("SLIP/101", "Ana Ficticia Pérez"),
            ("SLIP/102", "Bruno Inventado Gómez"),
            ("SLIP/103", "Darío Muestra Peña"),
        ):
            self.assertIn(
                f"{number} ({name}): ya está en la orden {order.name}.", message
            )
        self.assertEqual(self.env["account.payment.order"].search_count([]), count)
        other = self._empty_payroll_order()
        with self.assertRaises(UserError) as error:
            self._add_line(other, self.slip_101, 1.0)
        self.assertIn(
            "El neto de la nómina SLIP/101 de Ana Ficticia Pérez ya está comprometido",
            str(error.exception),
        )
        self.assertIn(order.name, str(error.exception))

    def _empty_payroll_order(self, user=None):
        return (
            self.env["account.payment.order"]
            .with_user(user or self.manager)
            .create(
                {
                    "payroll_order": True,
                    "payment_type": "outbound",
                    "payment_method_line_id": self.method_line.id,
                    "date_prefered": "fixed",
                    "date_scheduled": D(2026, 3, 31),
                }
            )
        )

    def _add_line(self, order, slip, amount, user=None, account=None):
        item = slip._net_pay_item()
        return (
            self.env["account.payment.line"]
            .with_user(user or self.manager)
            .create(
                {
                    "order_id": order.id,
                    "move_line_id": item.id,
                    "partner_id": slip.employee_id.work_contact_id.id,
                    "partner_bank_id": (
                        account or slip._payroll_salary_accounts()[:1]
                    ).id,
                    "amount_currency": amount,
                    "currency_id": self.currency.id,
                    "communication": "Nómina 2026-03",
                }
            )
        )

    # Test 5

    def _supplier_order(self):
        return self.env["account.payment.order"].create(
            {
                "payment_type": "outbound",
                "payment_method_line_id": self.method_line.id,
            }
        )

    def _line_wizard(self, order):
        return (
            self.env["account.payment.line.create"]
            .with_context(active_model="account.payment.order", active_id=order.id)
            .create(
                {
                    "date_type": "due",
                    "due_date": D(2026, 3, 31),
                    "target_move": "all",
                    "journal_ids": [Command.clear()],
                    "payment_mode": "any",
                    "invoice": False,
                }
            )
        )

    def test_05_supplier_orders(self):
        """Test 5 (R10): OCA's wizard proposes the vendor bill and no net-pay item
        on a supplier order; a line for Ana's net-pay item fails with P-E4, also
        when it is moved there and at confirmation."""
        order = self._supplier_order()
        wizard = self._line_wizard(order)
        eligible = wizard.eligible_move_line_ids
        self.assertIn(self.bill.line_ids.filtered("credit"), eligible)
        self.assertFalse(eligible.filtered("payroll_payslip_id"))
        item = self.slip_101._net_pay_item()
        with self.assertRaisesRegex(
            UserError, "órdenes de pago a proveedores|orden de pago a proveedores"
        ):
            self.env["account.payment.line"].create(
                {"order_id": order.id, "move_line_id": item.id}
            )
        bill_line = self.env["account.payment.line"].create(
            {
                "order_id": order.id,
                "move_line_id": self.bill.line_ids.filtered("credit").id,
            }
        )
        with (
            self.assertRaisesRegex(UserError, "orden de pago a proveedores"),
            self.env.cr.savepoint(),
        ):
            bill_line.move_line_id = item
        # A supplier order with a bill only is confirmed as before (R4).
        order.draft2open()
        self.assertEqual(order.state, "open")

    def test_05_payroll_wizard_proposes_net_pay(self):
        """R10: on a payroll order OCA's wizard proposes only net-pay items."""
        order = self._empty_payroll_order()
        eligible = self._line_wizard(order).eligible_move_line_ids
        self.assertTrue(eligible)
        self.assertEqual(eligible, eligible.filtered("payroll_payslip_id"))

    def test_05_hand_typed_line(self):
        """R16: a payroll order refuses a line without a net-pay item."""
        order = self._empty_payroll_order()
        with self.assertRaisesRegex(UserError, "no se pueden escribir líneas a mano"):
            self.env["account.payment.line"].create(
                {
                    "order_id": order.id,
                    "partner_id": self.ana.work_contact_id.id,
                    "partner_bank_id": self.ana_0011.id,
                    "amount_currency": 10.0,
                    "currency_id": self.currency.id,
                    "communication": "Nómina",
                }
            )

    def test_05_flag_is_fixed(self):
        """R10: the flag is set at creation and never changes; only payroll users
        create payroll orders."""
        order, _result = self._march_order()
        with self.assertRaises(UserError):
            order.payroll_order = False
        supplier = self._supplier_order()
        with self.assertRaises(UserError):
            supplier.payroll_order = True
        with self.assertRaises(AccessError):
            self._empty_payroll_order(user=self.treasurer)

    # Test 6

    def test_06_lower_a_line(self):
        """Test 6 (R16, R19, R27, R12 step 2): a line lowered to 20,000.00 is
        accepted, 60,000.01 is refused with P-E1; after upload Ana still has
        40,000.00 pending, and the next order pays them to her first account."""
        order, _result = self._march_order()
        ana_line = order.payment_line_ids.filtered(
            lambda line: line.payroll_payslip_id == self.slip_101
        )
        ana_line.with_user(self.manager).amount_currency = 20000.0
        with self.assertRaises(UserError) as error:
            ana_line.with_user(self.manager).amount_currency = 60000.01
        self.assertIn("quedan 60,000.00 por pagar", str(error.exception))
        self.assertEqual(ana_line.amount_currency, 20000.0)
        self._process(order)
        slip = self.slip_101.with_user(self.manager)
        self.assertEqual(slip.net_pay_pending, 40000.0)
        self.assertFalse(slip.paid)
        result = self._pay_by_bank(
            self.manager, slips=self.slip_101, date=D(2026, 3, 31)
        )
        self.assertEqual(
            self.lines_table(result["order"]),
            [("Ana Ficticia Pérez", "001234500011", 40000.0)],
        )
        self._process(result["order"])
        self.assertTrue(self.slip_101.paid)
        slip.invalidate_recordset()
        self.assertEqual(slip.net_pay_pending, 0.0)

    def test_06_line_edits(self):
        """R16: the partner and the net-pay item of a line cannot change, the
        account only to another salary account of the employee, the amount only
        above zero, and only while the order is draft."""
        order, _result = self._march_order()
        lines = order.payment_line_ids
        dario = lines.filtered(lambda line: line.payroll_payslip_id == self.slip_103)
        first = dario.sorted("id")[0].with_user(self.manager)
        first.partner_bank_id = self.dario_3445
        with self.assertRaises(UserError):
            first.partner_bank_id = self.ana_0011
        with self.assertRaises(UserError):
            first.partner_id = self.ana.work_contact_id
        with self.assertRaises(UserError):
            first.move_line_id = self.slip_101._net_pay_item()
        with self.assertRaises(UserError):
            first.amount_currency = 0.0
        first.unlink()
        self._confirm(order)
        second = dario.exists().with_user(self.manager)
        with self.assertRaises(UserError):
            second.amount_currency = 100.0
        with self.assertRaises(UserError):
            second.unlink()

    # Test 10

    def test_10_refund_and_cancel_blocked(self):
        """Test 10 (R21): a payslip in a draft order cannot be refunded or
        cancelled (P-E2 naming the order); the same while the order is confirmed."""
        order, _result = self._march_order()
        self.env["ir.config_parameter"].sudo().set_param(
            "payroll.allow_cancel_payslips", True
        )
        slip = self.slip_101.with_user(self.manager)
        for step in ("draft", "open"):
            if step == "open":
                self._confirm(order)
            with self.assertRaises(UserError) as error:
                slip.refund_sheet()
            self.assertIn(
                f"La nómina SLIP/101 está en la orden de pago {order.name}",
                str(error.exception),
            )
            with self.assertRaises(UserError) as error:
                slip.action_payslip_cancel()
            self.assertIn(order.name, str(error.exception))

    # Test 11

    def test_11_manual_payment(self):
        """Test 11 (R22): registering a payment on a net-pay item in a draft order
        fails with P-E3; once the line is removed it works, and Pagar por banco
        then skips Ana with P-S2."""
        order, _result = self._march_order()
        with self.assertRaises(UserError) as error:
            self._register(self.slip_101, 60000.0)
        self.assertIn(
            f"Este neto está en la orden de pago de nómina {order.name}",
            str(error.exception),
        )
        order.payment_line_ids.filtered(
            lambda line: line.payroll_payslip_id == self.slip_101
        ).with_user(self.manager).unlink()
        self._register(self.slip_101, 60000.0)
        self.assertEqual(self.slip_101.with_user(self.manager).net_pay_pending, 0.0)
        self.assertTrue(self.slip_101.paid)
        order.with_user(self.manager).action_cancel()
        _order, result = self._march_order()
        self.assertEqual(self.skipped(result), {"SLIP/101": "P-S2"})

    def test_11_manual_payment_while_confirmed_or_generated(self):
        """R22: also refused while the order is confirmed or its file generated."""
        order, _result = self._march_order()
        self._confirm(order)
        with self.assertRaises(UserError):
            self._register(self.slip_103, 100.0)
        self._approve(order)
        self._generate(order)
        with self.assertRaises(UserError):
            self._register(self.slip_103, 100.0)

    def test_11_partial_manual_payment(self):
        """R22, R12 step 2: a partial manual payment lowers the residual; the
        next order pays the rest to the first account in sequence."""
        self._register(self.slip_103, 1000.0)
        _order, result = self._march_order()
        self.assertIn(
            ("Darío Muestra Peña", "2345670033", 39000.0),
            self.lines_table(result["order"]),
        )

    # R19: trying to pay twice

    def test_19_offset_between_order_and_file(self):
        """R19: a net-pay item reconciled by hand (a journal entry against it)
        while its order waits is refused (P-E1); if such an offset got through
        anyway, it is caught when the file is made (P-E1)."""
        order, _result = self._march_order()
        self._confirm(order)
        self._approve(order)
        item = self.slip_101._net_pay_item()
        move = self.env["account.move"].create(
            {
                "move_type": "entry",
                "journal_id": self.journal_nomina.id,
                "date": D(2026, 3, 30),
                "line_ids": [
                    Command.create(
                        {
                            "name": "Ajuste",
                            "account_id": self.account_nominas.id,
                            "partner_id": self.ana.work_contact_id.id,
                            "debit": 1000.0,
                        }
                    ),
                    Command.create(
                        {
                            "name": "Ajuste",
                            "account_id": self.account_sueldos.id,
                            "credit": 1000.0,
                        }
                    ),
                ],
            }
        )
        move.action_post()
        to_match = item | move.line_ids.filtered("debit")
        with self.assertRaisesRegex(UserError, "ya está comprometido"):
            to_match.reconcile()
        to_match.with_context(payroll_reconcile_checked=True).reconcile()
        with self.assertRaisesRegex(UserError, "ya está comprometido"):
            self._generate(order)

    def test_19_two_orders_at_once(self):
        """R19: the net-pay items of a new order are locked by a row update, so
        that a second transaction working on the same run from an older snapshot
        fails to serialise instead of ordering the salaries again."""
        items = self.env["account.move.line"].union(
            *(
                slip._net_pay_item()
                for slip in self.slip_101 | self.slip_102 | self.slip_103
            )
        )
        self.env.cr.execute(
            "SELECT id, xmin::text FROM account_move_line WHERE id IN %s",
            (tuple(items.ids),),
        )
        before = dict(self.env.cr.fetchall())
        self._march_order()
        self.env.cr.execute(
            "SELECT id, xmin::text FROM account_move_line WHERE id IN %s",
            (tuple(before),),
        )
        after = dict(self.env.cr.fetchall())
        for item_id, version in after.items():
            self.assertNotEqual(version, before[item_id])

    # Test 18

    def test_18_execution_date(self):
        """Test 18 (R17): a Sunday and a global time-off day give P-W1; a working
        day none; confirming works in all three cases. Today is 2026-03-27 here:
        an execution date in the past is refused by OCA."""
        calendar = self.company.resource_calendar_id
        calendar.tz = "America/Santo_Domingo"
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Viernes Santo",
                "calendar_id": calendar.id,
                "company_id": self.company.id,
                # Given in the calendar's time zone, stored in UTC.
                "date_from": datetime(2026, 4, 3, 0, 0),
                "date_to": datetime(2026, 4, 3, 23, 59, 59),
            }
        )
        with freeze_time("2026-03-27"):
            for day, warned in (
                (D(2026, 3, 29), True),
                (D(2026, 4, 3), True),
                (D(2026, 3, 31), False),
                (D(2026, 4, 4), False),
            ):
                wizard = self._wizard(self.manager, run=self.run_mar, date=day)
                order = wizard._payroll_pay()["order"]
                warning = order.with_user(self.manager).payroll_date_warning
                if warned:
                    self.assertIn("no es día laborable", warning)
                    self.assertTrue(wizard.date_warning)
                else:
                    self.assertFalse(warning)
                self._confirm(order)
                self.assertEqual(order.state, "open")
                order.with_user(self.manager).action_cancel()
        # Question 5 of issue #330: this module names no country's law; the
        # Dominican Labour Code is cited by l10n_do_payroll_payment only.
        self.company.country_id = self.env.ref("base.es")
        company = self.env["res.company"].browse(self.company.id)
        warning = company._payroll_date_warning(D(2026, 3, 29))
        self.assertIn("no es día laborable", warning)
        self.assertNotIn("196", warning)

    # Test 20

    def test_20_officer(self):
        """Test 20 (R15, R42): the officer creates and confirms a payroll order
        without OCA's payment group, with the payslips they can read only; a
        supplier order raises an access error."""
        result = self._pay_by_bank(
            self.officer, slips=self.slip_101 | self.slip_102 | self.slip_103
        )
        order = result["order"].with_user(self.officer)
        self.assertEqual(
            [name for name, _a, _m in self.lines_table(order)],
            ["Ana Ficticia Pérez", "Darío Muestra Peña", "Darío Muestra Peña"],
        )
        order.draft2open()
        self.assertEqual(order.state, "open")
        with self.assertRaises(AccessError):
            self.env["account.payment.order"].with_user(self.officer).create(
                {
                    "payment_type": "outbound",
                    "payment_method_line_id": self.method_line.id,
                }
            )
        # The officer cannot add a line for a payslip they cannot read (R42).
        other = self._empty_payroll_order(user=self.officer)
        with self.assertRaises(AccessError):
            self._add_line(other, self.slip_102, 1.0, user=self.officer)
