# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 15 and 16 of specs/payroll_payment_batch.md (step 3: approval
and changed bank accounts), and attempts to get a changed account paid without a
fresh approval."""

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import D, PayrollPaymentCommon

AMOUNTS = ("60,000", "300,000", "250,000", "50,000", "40,000", "28,000", "12,000")


@tagged("post_install", "-at_install")
class TestApproval(PayrollPaymentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_february()
        cls._setup_march()

    def rows(self, order, user=None):
        """The changed-account list as ``user`` reads it."""
        changes = order.with_user(user or self.approver).payroll_change_ids
        return [
            (
                change.employee_name,
                change.kind,
                change.bank_name,
                change.account_masked,
                change.previous_account or False,
            )
            for change in changes
        ]

    def _new_ana_account(self):
        """Test 15: on 2026-03-20 Recursos Humanos creates 001234500099 and makes
        it Ana's only salary account; on 2026-03-21 the manager trusts it."""
        with freeze_time("2026-03-20 14:00:00"):
            account = (
                self.env["res.partner.bank"]
                .with_user(self.hr_user)
                .create(
                    {
                        "acc_number": "001234500099",
                        "partner_id": self.ana.work_contact_id.id,
                        "bank_id": self.bank_uno.id,
                    }
                )
            )
            self.ana.with_user(self.hr_user).bank_account_ids = [
                Command.set(account.ids)
            ]
        with freeze_time("2026-03-21 14:00:00"):
            account.with_user(self.manager).allow_out_payment = True
        return account

    def _officer_order(self):
        order = self._pay_by_bank(
            self.officer, slips=self.run_mar.slip_ids, date=D(2026, 3, 31)
        )["order"]
        self._confirm(order, self.officer)
        return order

    # Test 15

    def test_15_changed_account(self):
        account = self._new_ana_account()
        order = self._officer_order()
        self.assertEqual(
            self.lines_table(order),
            [
                ("Ana Ficticia Pérez", "001234500099", 60000.0),
                ("Darío Muestra Peña", "2345670033", 28000.0),
                ("Darío Muestra Peña", "9600123445", 12000.0),
            ],
        )
        self.assertEqual(order.payroll_approval_state, "to_approve")
        self.assertEqual(
            self.rows(order),
            [
                (
                    "Ana Ficticia Pérez",
                    "other",
                    "Banco Uno",
                    "••••0099",
                    "••••0011 (Banco Uno)",
                ),
                ("Darío Muestra Peña", "first", "Banco Tres", "••••0033", False),
                ("Darío Muestra Peña", "first", "Banco Cuatro", "••••3445", False),
            ],
        )
        ana = order.with_user(self.approver).payroll_change_ids[0]
        self.assertEqual(ana.edited, "creada por Recursos Humanos el 20/03/2026")
        self.assertEqual(ana.trusted, "confiada por Gerente de nómina el 21/03/2026")
        kinds = dict(
            ana._fields["kind"]._description_selection(ana.with_user(self.approver).env)
        )
        self.assertEqual(
            kinds,
            {
                "first": "Primera vez",
                "other": "Cuenta distinta",
                "modified": "Cuenta modificada",
            },
        )
        # No amounts in the list.
        Change = self.env["payroll.order.account.change"]
        self.assertFalse(
            [
                name
                for name, field in Change._fields.items()
                if field.type in ("float", "monetary", "integer")
                and name not in ("id", "sequence")
            ]
        )
        # The officer confirmed it and is no approver.
        with self.assertRaises(UserError) as error:
            order.with_user(self.officer)._payroll_approve(reviewed=True)
        self.assertIn("persona distinta de quien la confirmó", str(error.exception))
        # Aprobadora without the tick, then with it.
        with self.assertRaises(UserError) as error:
            order.with_user(self.approver)._payroll_approve(reviewed=False)
        self.assertIn("Revisé los cambios de cuenta bancaria", str(error.exception))
        order.with_user(self.approver)._payroll_approve(reviewed=True)
        self.assertEqual(order.payroll_approval_state, "approved")
        self.assertEqual(order.payroll_approve_uid, self.approver)
        self.assertTrue(order.payroll_approve_date)
        self.assertEqual(order.payroll_approve_change_count, 3)
        self.assertTrue(order.payroll_approve_reviewed)
        self.assertEqual(len(order.payroll_approve_fingerprint), 64)
        # The manager changes the holder name of Ana's new account.
        with freeze_time("2026-03-30 14:00:00"):
            account.with_user(self.manager).allow_out_payment = False
            account.with_user(self.manager).acc_holder_name = "Ana F. Pérez"
            account.with_user(self.manager).allow_out_payment = True
        self.assertEqual(order.payroll_approval_state, "to_approve")
        messages = order.message_ids.filtered(lambda m: "anuló" in (m.body or ""))
        self.assertEqual(len(messages), 1)
        with self.assertRaises(UserError) as error:
            self._generate(order)
        self.assertIn("La orden no está aprobada", str(error.exception))
        self.assertEqual(
            self.rows(order)[0],
            (
                "Ana Ficticia Pérez",
                "other",
                "Banco Uno",
                "••••0099",
                "••••0011 (Banco Uno)",
            ),
        )
        self.assertEqual(
            order.with_user(self.approver).payroll_change_ids[0].edited,
            "modificada por Gerente de nómina el 30/03/2026",
        )
        self._approve(order)
        self._generate(order)
        self.assertEqual(order.state, "generated")

    def test_15_approver_distinct_setting(self):
        """R30: with the setting off, the person who confirmed may approve."""
        both = self._user(
            "gerente_aprobador",
            "Gerente y aprobador",
            "base.group_user,payroll.group_payroll_manager,"
            "payroll_payment_batch.group_payroll_payment_approver",
        )
        order = self._pay_by_bank(both, run=self.run_mar, date=D(2026, 3, 31))["order"]
        self._confirm(order, both)
        with self.assertRaises(UserError):
            order.with_user(both)._payroll_approve(reviewed=True)
        self.company.payroll_approver_distinct = False
        order.with_user(both)._payroll_approve(reviewed=True)
        self.assertEqual(order.payroll_approval_state, "approved")

    def test_15_only_approvers(self):
        """R29: a payroll manager who is not an approver cannot approve."""
        order = self._pay_by_bank(
            self.officer, slips=self.slip_101, date=D(2026, 3, 31)
        )["order"]
        self._confirm(order, self.officer)
        with self.assertRaises(UserError):
            order.with_user(self.manager)._payroll_approve(reviewed=True)
        with self.assertRaises(UserError):
            order.with_user(self.manager)._payroll_reject("No")

    def test_15_reject(self):
        """R31: rejecting needs a reason; the order goes back to draft without
        payments or lots; the reason is kept; confirming asks for a new
        approval."""
        order = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))[
            "order"
        ]
        self._confirm(order)
        with self.assertRaises(UserError):
            order.with_user(self.approver)._payroll_reject("")
        order.with_user(self.approver)._payroll_reject("Falta revisar a Bruno")
        self.assertEqual(order.state, "draft")
        self.assertEqual(order.payroll_approval_state, "rejected")
        self.assertEqual(order.payroll_reject_reason, "Falta revisar a Bruno")
        self.assertEqual(order.payroll_reject_uid, self.approver)
        self.assertFalse(order.sudo().payment_ids)
        self.assertFalse(order.sudo().payment_lot_ids)
        self._confirm(order)
        self.assertEqual(order.payroll_approval_state, "to_approve")
        with self.assertRaises(UserError):
            self._generate(order)

    def test_15_approval_wizard(self):
        """R33, R34: the approval dialog lists the changes and asks for the
        tick only when the list is not empty."""
        self._new_ana_account()
        order = self._officer_order()
        action = order.with_user(self.approver).action_payroll_open_approval()
        wizard = (
            self.env["payroll.order.approve"]
            .with_user(self.approver)
            .with_context(**action["context"])
            .create({})
        )
        self.assertEqual(len(wizard.change_ids), 3)
        self.assertTrue(wizard.needs_review)
        with self.assertRaises(UserError):
            wizard.action_approve()
        wizard.reviewed = True
        wizard.action_approve()
        self.assertEqual(order.payroll_approval_state, "approved")

    def test_15_no_changes_no_tick(self):
        """R34: with no listed change, approving needs no tick."""
        order = self._pay_by_bank(
            self.manager, slips=self.slip_102, date=D(2026, 3, 31)
        )["order"]
        self._confirm(order)
        self.assertFalse(order.with_user(self.approver).payroll_change_ids)
        order.with_user(self.approver)._payroll_approve(reviewed=False)
        self.assertEqual(order.payroll_approval_state, "approved")
        self.assertEqual(order.payroll_approve_change_count, 0)

    # Test 16

    def test_16_modified_account(self):
        account = self.ana.bank_account_ids
        account.with_user(self.manager).allow_out_payment = False
        account.with_user(self.manager).acc_number = "001234500012"
        account.with_user(self.manager).allow_out_payment = True
        order = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))[
            "order"
        ]
        self._confirm(order)
        self.assertEqual(
            self.rows(order),
            [
                (
                    "Ana Ficticia Pérez",
                    "modified",
                    "Banco Uno",
                    "••••0012",
                    "••••0011 (Banco Uno)",
                ),
                ("Darío Muestra Peña", "first", "Banco Tres", "••••0033", False),
                ("Darío Muestra Peña", "first", "Banco Cuatro", "••••3445", False),
            ],
        )

    def test_16_snapshot_at_upload(self):
        """R36: each line of an uploaded order keeps its account as it was."""
        line = self.order_feb.sudo().payment_line_ids.filtered(
            lambda line: line.partner_id == self.ana.work_contact_id
        )
        self.assertEqual(line.payroll_snapshot_number, "001234500011")
        self.assertEqual(line.payroll_snapshot_bank_id, self.bank_uno)
        self.assertEqual(
            line.payroll_snapshot_holder, self.ana.bank_account_ids.acc_holder_name
        )

    def test_16_rejected_payment_not_last_paid(self):
        """R32: a payment the bank rejected does not make its account the last
        paid one."""
        order = self._pay_by_bank(
            self.manager, slips=self.slip_103, date=D(2026, 3, 31)
        )["order"]
        self._process(order)
        for payment in order.sudo().payment_ids:
            payment.with_user(self.officer).action_payroll_reject("Cuenta cerrada")
        order2 = self._pay_by_bank(
            self.manager, slips=self.slip_103, date=D(2026, 3, 31)
        )["order"]
        self._confirm(order2)
        self.assertEqual([row[1] for row in self.rows(order2)], ["first", "first"])

    # Attempts to get a changed account paid without a fresh approval

    def test_35_number_changed_after_approval(self):
        """R35: an account number edited after the approval voids it; the file
        cannot be generated until a new approval."""
        order = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))[
            "order"
        ]
        self._confirm(order)
        self._approve(order)
        account = self.dario.bank_account_ids.filtered(
            lambda account: account.acc_number == "9600123445"
        )
        account.with_user(self.manager).allow_out_payment = False
        account.with_user(self.manager).acc_number = "9600123446"
        account.with_user(self.manager).allow_out_payment = True
        self.assertEqual(order.payroll_approval_state, "to_approve")
        with self.assertRaises(UserError):
            self._generate(order)
        for message in order.message_ids:
            for amount in AMOUNTS:
                self.assertNotIn(amount, message.body or "")

    def test_35_changed_after_file(self):
        """R35, R39: an account changed after the file was generated voids the
        approval, and the order cannot be marked uploaded until approved
        again."""
        order = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))[
            "order"
        ]
        self._confirm(order)
        self._approve(order)
        self._generate(order)
        account = self.ana.bank_account_ids
        account.with_user(self.manager).allow_out_payment = False
        account.with_user(self.manager).bank_id = self.bank_dos
        account.with_user(self.manager).allow_out_payment = True
        self.assertEqual(order.payroll_approval_state, "to_approve")
        with self.assertRaises(UserError):
            self._upload(order)
        self._approve(order)
        self._upload(order)
        self.assertEqual(order.state, "uploaded")

    def test_35_corrected_before_approval(self):
        """R19, R21: a payslip of an order waiting for approval cannot be
        corrected; the approval then goes through unchanged."""
        order = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))[
            "order"
        ]
        self._confirm(order)
        with self.assertRaises(UserError):
            self.slip_101.refund_sheet()
        self._approve(order)
        self.assertEqual(order.payroll_approval_state, "approved")
        self._generate(order)

    def test_35_approver_cannot_generate(self):
        """R39: nobody without a payroll group generates a payroll order's
        file, the approver included."""
        order = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))[
            "order"
        ]
        self._confirm(order)
        self._approve(order)
        with self.assertRaises(AccessError):
            order.with_user(self.approver).open2generated()
        with self.assertRaises(AccessError):
            order.with_user(self.approver).action_payroll_generate()
