# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 17 of specs/payroll_payment_batch.md (step 4: who sees what),
checked row by row of R37 through direct calls as each role: reads, searches,
counts, groupings, exports, the report, the chatter and the attachments; and
R38, R41, R43, R44."""

from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import Form, tagged

from .common import MODULE, D, PayrollPaymentCommon

AMOUNTS = ("60,000", "300,000", "250,000", "50,000", "40,000", "28,000", "12,000")
FILE = b"ARCHIVO DE PRUEBA"
# The summary of R37, as field names.
SUMMARY = [
    "name",
    "description",
    "company_id",
    "journal_id",
    "company_partner_bank_id",
    "payment_method_line_id",
    "date_scheduled",
    "state",
    "payroll_approval_state",
    "payroll_approve_uid",
    "payroll_approve_date",
    "payroll_confirm_uid",
    "payroll_confirm_date",
    "date_generated",
    "payroll_generate_uid",
    "date_uploaded",
    "payroll_employee_count",
    "payment_count",
    "payroll_total_display",
]


@tagged("post_install", "-at_install")
class TestAccess(PayrollPaymentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_february()
        cls._setup_march()
        cls.order = cls._pay_by_bank(cls.manager, run=cls.run_mar, date=D(2026, 3, 31))[
            "order"
        ]
        cls._confirm(cls.order)
        cls._approve(cls.order)
        cls.Order = cls.env["account.payment.order"]

    def _generate_with_file(self):
        """The manager generates the file; the test method makes a real file."""
        with patch.object(
            type(self.Order),
            "generate_payment_file",
            lambda order: (FILE, "txt"),
        ):
            self._generate(self.order)
        return self.order.payment_file_id

    def _forbidden(self, function):
        with self.assertRaises(AccessError):
            function()

    # R37: payment handler (Tesorera: OCA's payment group only)

    def test_17_handler_summary(self):
        order = self.order.with_user(self.treasurer)
        values = order.read(SUMMARY)[0]
        self.assertEqual(values["journal_id"][1].split(" (")[0], "Banco Nómina")
        self.assertEqual(values["date_scheduled"], D(2026, 3, 31))
        self.assertEqual(values["payroll_employee_count"], 3)
        self.assertEqual(values["payment_count"], 5)
        self.assertEqual(values["payroll_approval_state"], "approved")
        self.assertEqual(
            values["payroll_total_display"], "Oculto (menos de 5 empleados)"
        )
        self._forbidden(lambda: order.read(["total_company_currency"]))
        self.company.payroll_total_threshold = 3
        order.invalidate_recordset()
        self.assertIn("400,000.00", order.payroll_total_display)
        self.assertEqual(
            order.read(["total_company_currency"])[0]["total_company_currency"],
            400000.0,
        )

    def test_17_handler_no_detail(self):
        order = self.order.with_user(self.treasurer)
        line_ids = self.order.sudo().payment_line_ids.ids
        payment_ids = self.order.sudo().payment_ids.ids
        lot_ids = self.order.sudo().payment_lot_ids.ids
        for name in (
            "payment_line_ids",
            "payment_ids",
            "payment_lot_ids",
            "payroll_change_ids",
            "payroll_file_ids",
            "payroll_hold_ids",
            "untrusted_bank_account_ids",
        ):
            self._forbidden(lambda name=name: order.read([name]))
        Line = self.env["account.payment.line"].with_user(self.treasurer)
        Payment = self.env["account.payment"].with_user(self.treasurer)
        Lot = self.env["account.payment.lot"].with_user(self.treasurer)
        self._forbidden(lambda: Line.browse(line_ids).read(["amount_currency"]))
        self._forbidden(lambda: Payment.browse(payment_ids).read(["amount"]))
        self._forbidden(lambda: Lot.browse(lot_ids).read(["name"]))
        self.assertFalse(Line.search([("order_id", "=", self.order.id)]))
        self.assertFalse(Payment.search([("payment_order_id", "=", self.order.id)]))
        self.assertEqual(Payment.search_count([("id", "in", payment_ids)]), 0)
        self.assertFalse(Lot.search([("order_id", "=", self.order.id)]))
        self.assertFalse(
            Payment._read_group(
                [("id", "in", payment_ids)], ["partner_id"], ["amount:sum"]
            )
        )
        # Searches, groupings and exports through what the summary leaves out.
        Order = self.Order.with_user(self.treasurer)
        contact = self.ana.work_contact_id
        self.assertEqual(Order.search([("id", "=", self.order.id)]), self.order)
        self.assertFalse(
            Order.search(
                [("id", "=", self.order.id), ("total_company_currency", ">", 0)]
            )
        )
        self.assertFalse(
            Order.search(
                [
                    ("id", "=", self.order.id),
                    ("payment_line_ids.partner_id", "=", contact.id),
                ]
            )
        )
        self.assertFalse(
            Order.search_count(
                [
                    ("id", "=", self.order.id),
                    ("payment_line_ids.amount_currency", "=", 60000.0),
                ]
            )
        )
        self.assertFalse(
            Order._read_group(
                [("id", "=", self.order.id)], [], ["total_company_currency:sum"]
            )[0][0]
        )
        self.assertEqual(
            Order._read_group([("id", "=", self.order.id)], [], ["__count"])[0][0], 1
        )
        self.treasurer.group_ids += self.env.ref("base.group_allow_export")
        self._forbidden(
            lambda: order.export_data(["name", "payment_line_ids/amount_currency"])
        )
        self._forbidden(lambda: order.export_data(["total_company_currency"]))
        self.assertEqual(
            order.export_data(["name", "payroll_employee_count"])["datas"],
            [[self.order.name, 3]],
        )
        # The printed payment order.
        self._forbidden(
            lambda: (
                self.env["ir.actions.report"]
                .with_user(self.treasurer)
                ._render_qweb_html(
                    "account_payment_batch_oca.action_print_payment_order",
                    self.order.ids,
                )
            )
        )

    def test_17_handler_file_and_upload(self):
        order = self.order.with_user(self.treasurer)
        self._forbidden(order.open2generated)
        self._forbidden(order.action_payroll_generate)
        attachment = self._generate_with_file()
        self.assertEqual(attachment.sudo().raw, FILE)
        for name in ("payment_file_id", "payment_file_datas", "payment_file_name"):
            self._forbidden(lambda name=name: order.read([name]))
        Attachment = self.env["ir.attachment"].with_user(self.treasurer)
        self._forbidden(lambda: Attachment.browse(attachment.id).read(["datas"]))
        self.assertFalse(Attachment.search([("id", "=", attachment.id)]))
        self.assertFalse(
            Attachment.search(
                [
                    ("res_model", "=", "account.payment.order"),
                    ("res_id", "=", self.order.id),
                ]
            )
        )
        # The officer and the manager download it.
        for user in (self.officer, self.manager):
            self.assertEqual(
                self.order.with_user(user).payment_file_id.raw,
                FILE,
            )
        # R39, R41: Tesorera marks it uploaded from the summary, without any
        # accounting group.
        self.assertFalse(self.treasurer.has_group("account.group_account_invoice"))
        order.generated2uploaded()
        self.assertEqual(self.order.state, "uploaded")
        states = set(self.order.sudo().payment_ids.mapped("state"))
        self.assertTrue(states <= {"in_process", "paid"})
        self.assertEqual(self.slip_101._net_pay_item().amount_residual, 0.0)

    def test_41_handler_menu(self):
        """R41: Pagos de nómina lists the orders for Tesorera and Aprobadora."""
        menus = self.env["ir.ui.menu"]
        orders_menu = self.env.ref(f"{MODULE}.menu_payroll_payment_orders")
        for user in (self.treasurer, self.approver):
            visible = menus.with_user(user)._visible_menu_ids()
            self.assertIn(orders_menu.id, visible)
            found = self.Order.with_user(user).search_read(
                [("payroll_order", "=", True)],
                ["name", "payroll_total_display", "payroll_employee_count"],
            )
            self.assertIn(self.order.name, [row["name"] for row in found])
        self.assertNotIn(
            orders_menu.id, menus.with_user(self.accountant)._visible_menu_ids()
        )

    def test_41_handler_form(self):
        """R41: the payroll order form opens for Tesorera and Aprobadora."""
        view = self.env.ref(f"{MODULE}.payroll_payment_order_view_form")
        for user in (self.treasurer, self.approver):
            form = Form(self.order.with_user(user), view=view)
            self.assertEqual(form.payroll_employee_count, 3)

    # R37: approver (no payroll group)

    def test_17_approver(self):
        order = self.order.with_user(self.approver)
        values = order.read(SUMMARY + ["payroll_change_ids"])[0]
        self.assertEqual(values["payroll_employee_count"], 3)
        self.assertEqual(
            values["payroll_total_display"], "Oculto (menos de 5 empleados)"
        )
        self.assertEqual(len(order.payroll_change_ids), 2)
        self.assertEqual(
            set(order.payroll_change_ids.mapped("employee_name")),
            {"Darío Muestra Peña"},
        )
        attachment = self._generate_with_file()
        for name in (
            "payment_line_ids",
            "payment_ids",
            "payment_lot_ids",
            "payment_file_id",
            "payment_file_datas",
            "payroll_file",
            "payroll_file_ids",
        ):
            self._forbidden(lambda name=name: order.read([name]))
        self._forbidden(
            lambda: (
                self.env["ir.attachment"]
                .with_user(self.approver)
                .browse(attachment.id)
                .read(["datas"])
            )
        )
        self._forbidden(lambda: order.open2generated())
        self._forbidden(lambda: order.generated2uploaded())
        line_ids = self.order.sudo().payment_line_ids.ids
        self._forbidden(
            lambda: (
                self.env["account.payment.line"]
                .with_user(self.approver)
                .browse(line_ids)
                .read(["amount_currency"])
            )
        )
        self._forbidden(
            lambda: (
                self.env["account.payment"]
                .with_user(self.approver)
                .search([("payment_order_id", "=", self.order.id)])
            )
        )
        self._forbidden(lambda: self.slip_101.with_user(self.approver).read(["number"]))

    # R37: accountant (no payroll group, no payment group)

    def test_17_accountant(self):
        self._process_approved()
        Order = self.Order.with_user(self.accountant)
        self.assertFalse(Order.search([("payroll_order", "=", True)]))
        self.assertEqual(Order.search_count([("id", "=", self.order.id)]), 0)
        self._forbidden(lambda: Order.browse(self.order.id).read(["name"]))
        Payment = self.env["account.payment"].with_user(self.accountant)
        payment = self.order.sudo().payment_ids.filtered(
            lambda pay: pay.partner_id == self.ana.work_contact_id
        )
        self.assertFalse(Payment.search([("payment_order_id", "=", self.order.id)]))
        self.assertFalse(Payment.search([("id", "=", payment.id)]))
        self._forbidden(lambda: Payment.browse(payment.id).read(["amount"]))
        # R40: the journal entry of Ana's payment opens and shows 60,000.00.
        move = payment.move_id.with_user(self.accountant)
        Form(move)
        self.assertEqual(move.amount_total, 60000.0)
        self.assertIn(
            60000.0, move.line_ids.mapped("debit") + move.line_ids.mapped("credit")
        )
        line_ids = self.order.sudo().payment_line_ids.ids
        self._forbidden(
            lambda: (
                self.env["account.payment.line"]
                .with_user(self.accountant)
                .browse(line_ids)
                .read(["amount_currency"])
            )
        )

    def _process_approved(self):
        self._generate(self.order)
        self._upload(self.order)

    # R37, R42: payroll officer

    def test_17_officer(self):
        order = self.order.with_user(self.officer)
        self.assertEqual(order.payroll_employee_count, 3)
        self.assertEqual(order.total_company_currency, 400000.0)
        lines = self.order.sudo().payment_line_ids
        Line = self.env["account.payment.line"].with_user(self.officer)
        for slip in (self.slip_101, self.slip_103):
            ids = lines.filtered(
                lambda line, slip=slip: line.payroll_payslip_id == slip
            ).ids
            self.assertTrue(Line.browse(ids).read(["amount_currency"]))
        bruno = lines.filtered(lambda line: line.payroll_payslip_id == self.slip_102)
        self._forbidden(lambda: Line.browse(bruno.ids).read(["amount_currency"]))
        self.assertEqual(
            set(order.payment_line_ids.payroll_payslip_id.mapped("number")),
            {"SLIP/101", "SLIP/103"},
        )

    # R43: no payment notification, no amount in the chatter

    def test_43_no_notification(self):
        self.method_line.mail_notif = True
        self.ana.work_contact_id.email = "ana@example.com"
        self._process_approved()
        self.assertFalse(
            self.env["mail.mail"].search(
                [
                    ("model", "=", "account.payment.order"),
                    ("res_id", "=", self.order.id),
                ]
            )
        )
        self.assertFalse(
            self.env["mail.message"].search(
                [
                    ("model", "=", "account.payment.order"),
                    ("res_id", "=", self.order.id),
                    ("message_type", "=", "email"),
                ]
            )
        )

    def test_43_chatter_without_amounts(self):
        """Every step that posts in the chatter, as the roles do it."""
        cancel = self.order.with_context(tracking_disable=False)
        cancel.with_user(self.manager).action_payroll_cancel()
        self.assertEqual(cancel.state, "cancel")
        cancel.with_user(self.manager).cancel2draft()
        self._confirm(cancel)
        cancel.with_user(self.approver)._payroll_reject("Revisar")
        self._confirm(cancel)
        self._approve(cancel)
        self._generate(cancel)
        cancel.with_user(self.manager)._payroll_cancel("unknown", "Sin respuesta")
        hold = cancel.payroll_hold_ids[:1]
        hold.with_user(self.manager).action_confirm_paid("Visto en el banco")
        cancel.payroll_hold_ids[1:2].with_user(self.manager).action_release("No")
        messages = self.env["mail.message"].search(
            [("model", "=", "account.payment.order"), ("res_id", "=", cancel.id)]
        )
        self.assertTrue(messages)
        for message in messages:
            text = (message.body or "") + " ".join(
                message.sudo().tracking_value_ids.mapped(
                    lambda value: (
                        f"{value.old_value_char} {value.new_value_char} "
                        f"{value.old_value_float} {value.new_value_float}"
                    )
                )
            )
            for amount in AMOUNTS:
                self.assertNotIn(amount, text)

    # R44: payments of payroll orders are hidden without a payroll group

    def test_44_payments_hidden(self):
        self._process_approved()
        payments = self.order.sudo().payment_ids
        invoice_user = self._user(
            "facturacion",
            "Facturación",
            "base.group_user,account.group_account_invoice",
        )
        auditor = self._user(
            "auditor", "Auditor", "base.group_user,account.group_account_readonly"
        )
        admin = self._user(
            "contable_jefe",
            "Jefe contable",
            "base.group_user,account.group_account_manager",
        )
        for user in (self.accountant, invoice_user, auditor, admin, self.treasurer):
            Payment = self.env["account.payment"].with_user(user)
            self.assertFalse(Payment.search([("id", "in", payments.ids)]), user.name)
            self.assertEqual(
                Payment.search_count([("id", "in", payments.ids)]), 0, user.name
            )
        self.assertEqual(
            self.env["account.payment"]
            .with_user(self.manager)
            .search_count([("id", "in", payments.ids)]),
            5,
        )

    def test_44_hold_payment_hidden(self):
        self._generate(self.order)
        self.order.with_user(self.manager)._payroll_cancel("unknown", "")
        hold = self.order.payroll_hold_ids[:1]
        hold.with_user(self.manager).action_confirm_paid("Visto en el banco")
        Payment = self.env["account.payment"]
        self.assertFalse(
            Payment.with_user(self.accountant).search([("id", "=", hold.payment_id.id)])
        )
        self.assertTrue(
            Payment.with_user(self.manager).search([("id", "=", hold.payment_id.id)])
        )

    # R38, R40: settings

    def test_38_settings(self):
        self.assertEqual(self.company.payroll_total_threshold, 5)
        arch = self.env["res.config.settings"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        self.assertIn('name="payroll_total_threshold"', arch)
        self.assertEqual(
            self.env["res.config.settings"]
            ._fields["payroll_total_threshold"]
            ._description_string(self.env),
            "Mínimo de empleados para mostrar el total",
        )
        self.assertIn("Quien tenga acceso a la contabilidad ve el neto", arch)

    def test_37_supplier_orders_untouched(self):
        """Tesorera keeps full access to supplier orders."""
        supplier = (
            self.env["account.payment.order"]
            .with_user(self.treasurer)
            .create(
                {
                    "payment_type": "outbound",
                    "payment_method_line_id": self.method_line.id,
                }
            )
        )
        self.assertEqual(
            supplier.read(["total_company_currency"])[0]["total_company_currency"], 0.0
        )
        self.assertEqual(supplier.payment_line_ids.ids, [])
        self.assertIn(
            supplier,
            self.env["account.payment.order"]
            .with_user(self.treasurer)
            .search([("total_company_currency", "=", 0), ("id", "=", supplier.id)]),
        )

    def test_17_chatter_as_roles(self):
        """R37, R43: the chatter of a payroll order, read as each role that
        reaches the order, holds no amount; the accountant reads none of it."""
        self._process_approved()
        self.order.message_post(body="Nota interna de prueba")
        for user in (self.treasurer, self.approver, self.officer, self.manager):
            bodies = self.order.with_user(user).message_ids.mapped("body")
            self.assertTrue(bodies, user.name)
            for body in bodies:
                for amount in AMOUNTS:
                    self.assertNotIn(amount, body or "", user.name)
        Message = self.env["mail.message"].with_user(self.accountant)
        self.assertFalse(
            Message.search(
                [
                    ("model", "=", "account.payment.order"),
                    ("res_id", "=", self.order.id),
                ]
            )
        )
        message = self.order.message_ids[:1]
        self._forbidden(lambda: Message.browse(message.id).read(["body"]))
