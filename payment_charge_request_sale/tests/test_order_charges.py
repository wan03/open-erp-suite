# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Step 2 of specs/payment_charge_request.md (section J, R95): charges from
quotations and orders. Acceptance tests 5, 39, 40, 41, 52 (order part) and 92,
and requirements R1.3, R3, R5.2, R7.1, R8, R46, R57.2, R57.3, R58, R59, R61,
R64, R74, R87 for orders."""

from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from odoo.addons.account.models.account_move import AccountMove
from odoo.addons.payment_charge_request.tests.common import text

from .common import SaleChargeCommon


@tagged("post_install", "-at_install")
class TestOrderWizard(SaleChargeCommon):
    def test_05_quotation_defaults(self):
        """R1.3, R3, R5.2, R8 (test 5): the wizard on a quotation that
        requires a 50 % prepayment."""
        self.set_policy("manual")
        order = self.create_order()
        self.assertEqual(order.amount_total, 23600.0)
        self.assertTrue(order.with_user(self.rosa).can_charge)
        wizard = self.wizard(order)
        self.assertEqual(wizard.amount, 11800.0)
        self.assertEqual(wizard.description, f"Cotización {order.name}")
        self.assertEqual(wizard.partner_id, order.partner_invoice_id)
        self.assertEqual(wizard.partner_id, self.brisa)
        self.assertEqual(wizard.currency_id, self.dop)
        self.assertEqual(wizard.company_id, self.company)
        self.assertTrue(wizard.partner_readonly)
        self.assertTrue(wizard.currency_readonly)
        self.assertEqual(wizard.max_amount, 23600.0)
        self.assertFalse(wizard.blocking_message)
        self.assertIn("Este pago confirmará la cotización.", text(wizard.info_html))
        wizard.amount = 5000.0
        self.assertIn(
            "Este pago no alcanza el anticipo requerido; la cotización no se "
            "confirmará.",
            text(wizard.info_html),
        )
        self.assertNotIn("Este pago confirmará la cotización.", text(wizard.info_html))
        # The preview shows the document's number (R42.2, R9).
        wizard.action_preview()
        self.assertIn(f"Cotización {order.name}", text(wizard.preview_html))

    def test_05_expired_quotation(self):
        """R7.1 (test 5): an expired quotation blocks the wizard."""
        self.set_policy("manual")
        order = self.create_order(validity="2027-01-03")
        wizard = self.wizard(order)
        self.assertIn("La cotización está vencida.", wizard.blocking_message)
        with self.assertRaises(UserError):
            wizard.action_preview()

    def test_05_confirmed_order(self):
        """R3, R5.2: a confirmed order is charged as "Pedido", for its
        balance; the information lines of R8 are for quotations only."""
        self.set_policy("manual")
        order = self.create_order()
        order.action_confirm()
        wizard = self.wizard(order)
        self.assertEqual(wizard.description, f"Pedido {order.name}")
        self.assertEqual(wizard.amount, 23600.0)
        self.assertNotIn("cotización", text(wizard.info_html or ""))

    def test_05_quotation_without_payment(self):
        """R5.2: a quotation that does not require payment proposes its
        balance."""
        self.set_policy("manual")
        order = self.create_order(require_payment=False)
        wizard = self.wizard(order)
        self.assertEqual(wizard.amount, 23600.0)
        self.assertNotIn("anticipo", text(wizard.info_html or ""))

    def test_05_maximum(self):
        """R5.2: maximum = total - amount paid - what open charges reserve."""
        self.set_policy("manual")
        order = self.create_order()
        self.order_charge(order)  # 11,800.00 reserved
        wizard = self.wizard(order)
        self.assertEqual(wizard.max_amount, 11800.0)
        wizard.amount = 11800.01
        self.assertEqual(
            text(wizard.blocking_message),
            f"El monto supera el saldo pendiente de {order.name} (RD$ 11,800.00).",
        )
        wizard.amount = 11800.0
        self.assertFalse(wizard.blocking_message)
        wizard.action_preview()
        wizard.action_create_link()
        # Everything is reserved now; the button stays (R1.3 looks at the
        # amount paid only), and the wizard says why it cannot go on.
        self.assertTrue(order.with_user(self.rosa).can_charge)
        wizard = self.wizard(order)
        self.assertEqual(
            text(wizard.blocking_message),
            f"No queda saldo por cobrar en {order.name}.",
        )

    def test_01_button_visibility(self):
        """R1.3: "Cobrar" on quotations and orders with a balance only."""
        self.set_policy("manual")
        order = self.create_order()
        self.assertTrue(order.can_charge)
        order.action_confirm()
        self.assertTrue(order.can_charge)
        cancelled = self.create_order()
        cancelled._action_cancel()
        self.assertFalse(cancelled.can_charge)
        with self.assertRaises(UserError):
            self.wizard(cancelled)
        paid = self.create_order(require_payment=False)
        charge = self.order_charge(paid)
        self.pay(charge)
        self.assertEqual(paid.amount_paid, 23600.0)
        self.assertFalse(paid.can_charge)
        arch = self.env["sale.order"].get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        self.assertIn('name="action_open_charge_wizard"', arch)
        self.assertIn("not can_charge", arch)

    def test_04_open_charges_info(self):
        """R8: another open charge of the same order is announced."""
        self.set_policy("manual")
        order = self.create_order()
        self.order_charge(order, amount=1000.0)
        wizard = self.wizard(order)
        self.assertIn(
            "Ya hay 1 cobro(s) abiertos para este cliente.", text(wizard.info_html)
        )


@tagged("post_install", "-at_install")
class TestOrderPayments(SaleChargeCommon):
    def test_46_transaction_linked_to_order(self):
        """R46, R10: the transaction of an order charge is linked to the
        order; the order's chatter gets the note of the charge."""
        self.set_policy("manual")
        order = self.create_order()
        charge = self.order_charge(order)
        self.assertEqual(charge.sale_order_id, order)
        self.assertEqual(charge.source_model, "sale.order")
        self.assertIn(
            f"Cobro {charge.name} creado por RD$ 11,800.00.", self.bodies(order)
        )
        tx = self.start_payment(charge, self.p_tarjeta)
        self.assertEqual(tx.sale_order_ids, order)
        self.assertEqual(tx.charge_request_id, charge)
        self.assertTrue(tx.reference.startswith(charge.name))
        self.assertEqual(tx.amount, 11800.0)
        self.assertEqual(tx.partner_id, self.brisa)
        # The page names the quotation (R42.2).
        html = self.page(charge.sudo().access_key).text
        self.assertIn(f"Cotización {order.name}", text(html))

    def test_39_auto_post_downpayment(self):
        """R57.2, R61 (test 39): automatic invoicing off, policy
        `auto_post`. Paying 11,800.00 confirms the quotation; a posted down
        payment invoice of 11,800.00 is reconciled with the payment. Paying
        the rest makes the final invoice, which deducts the down payment
        exactly once."""
        self.set_policy("auto_post")
        order = self.create_order()
        charge = self.order_charge(order)
        tx = self.pay(charge)
        self.assertEqual(order.state, "sale")
        invoices = self.order_invoices(order)
        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices.state, "posted")
        self.assertEqual(invoices.amount_total, 11800.0)
        self.assertEqual(invoices.amount_untaxed, 10000.0)
        self.assertEqual(invoices.amount_tax, 1800.0)
        self.assertIn(invoices.payment_state, ("paid", "in_payment"))
        self.assertIn(invoices, tx.payment_id.reconciled_invoice_ids)
        self.assertEqual(tx.invoice_ids, invoices)
        self.assertIn(invoices, charge.charge_invoice_ids)
        self.assertEqual(charge.state, "paid")
        # The rest, by a second charge: the final invoice.
        rest = self.order_charge(order)
        self.assertEqual(rest.amount, 11800.0)
        tx2 = self.pay(rest)
        invoices = self.order_invoices(order)
        self.assertEqual(len(invoices), 2)
        final = invoices - tx.invoice_ids
        self.assertEqual(final.state, "posted")
        self.assertEqual(final.amount_total, 11800.0)
        self.assertEqual(len(self.deduction_lines(final)), 1)
        self.assertEqual(self.deduction_lines(final).price_subtotal, -10000.0)
        self.assertIn(final.payment_state, ("paid", "in_payment"))
        self.assertIn(final, tx2.payment_id.reconciled_invoice_ids)
        self.assertEqual(sum(invoices.mapped("amount_total")), 23600.0)
        self.assertEqual(order.invoice_status, "invoiced")

    def test_39_manual(self):
        """R59, R61 (test 39): automatic invoicing off, policy `manual`: the
        order is confirmed, nothing is invoiced, the payment counts in the
        order's amount paid, and no task is made (the order shows what is to
        invoice). An invoice made later from the order is the whole order,
        with nothing to deduct, and Community reconciles the payment with
        it."""
        self.set_policy("manual")
        order = self.create_order()
        charge = self.order_charge(order)
        tx = self.pay(charge)
        self.assertEqual(order.state, "sale")
        self.assertFalse(self.order_invoices(order))
        self.assertFalse(charge.charge_invoice_ids)
        self.assertEqual(order.amount_paid, 11800.0)
        self.assertFalse(
            [
                s
                for s in self.activity_summaries(charge, self.rosa)
                if "sin factura" in s
            ]
        )
        self.assertFalse(charge.is_uninvoiced)
        self.assertFalse(charge.can_create_invoice)
        invoice = order._create_invoices(final=True)
        self.assertEqual(invoice.amount_total, 23600.0)
        self.assertFalse(self.deduction_lines(invoice))
        invoice.action_post()
        # Community reconciles an order's invoice with the payments of the
        # order's transactions when it is posted.
        self.assertIn(invoice, tx.payment_id.reconciled_invoice_ids)
        self.assertEqual(invoice.amount_residual, 11800.0)

    def test_39_automatic_invoicing_on(self):
        """R61 (test 39): with Community's automatic invoicing on, Community
        makes and posts the invoices, whatever the policy; the module adds
        none, and the final invoice deducts the down payment exactly once."""
        self.set_auto_invoice(True)
        for policy in ("manual", "auto_post", "auto_draft"):
            with self.subTest(policy=policy):
                self.set_policy(policy)
                order = self.create_order()
                charge = self.order_charge(order)
                tx = self.pay(charge)
                self.assertEqual(order.state, "sale")
                invoices = self.order_invoices(order)
                self.assertEqual(len(invoices), 1)
                self.assertEqual(invoices.state, "posted")
                self.assertEqual(invoices.amount_total, 11800.0)
                self.assertEqual(tx.invoice_ids, invoices)
                rest = self.order_charge(order)
                tx2 = self.pay(rest)
                invoices = self.order_invoices(order)
                self.assertEqual(len(invoices), 2)
                final = tx2.invoice_ids
                self.assertEqual(final.amount_total, 11800.0)
                self.assertEqual(len(self.deduction_lines(final)), 1)
                self.assertEqual(sum(invoices.mapped("amount_total")), 23600.0)

    def test_61_settings_warning(self):
        """R61: the settings warn while automatic invoicing is on and the
        policy is not `auto_post`."""
        self.set_policy("manual")
        settings = self.env["res.config.settings"].with_user(self.ana).create({})
        settings.automatic_invoice = True
        self.assertTrue(settings.charge_auto_invoice_warning)
        settings.charge_invoice_policy = "auto_post"
        self.assertFalse(settings.charge_auto_invoice_warning)
        settings.charge_invoice_policy = "manual"
        settings.automatic_invoice = False
        self.assertFalse(settings.charge_auto_invoice_warning)
        arch = (
            self.env["res.config.settings"]
            .with_context(lang="es_DO")
            .get_views([(False, "form")])["views"]["form"]["arch"]
        )
        self.assertIn(
            "La facturación automática de Ventas está activa: los pagos de pedidos "
            "se facturan y validan al recibirse, sea cual sea esta opción.",
            arch,
        )

    def test_58_auto_draft(self):
        """R58: policy `auto_draft`: a draft down payment invoice, a task for
        the accounting contact; posting it reconciles the payment. The final
        invoice deducts it once."""
        self.set_settings(charge_accounting_user_id=self.carlos.id)
        self.set_policy("auto_draft")
        order = self.create_order()
        charge = self.order_charge(order)
        tx = self.pay(charge)
        self.assertEqual(order.state, "sale")
        invoice = self.order_invoices(order)
        self.assertEqual(len(invoice), 1)
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.amount_total, 11800.0)
        self.assertIn(invoice, charge.charge_invoice_ids)
        self.assertFalse(tx.payment_id.reconciled_invoice_ids)
        self.assertIn(
            f"Revise y valide la factura del cobro {charge.name}.",
            self.activity_summaries(charge, self.carlos),
        )
        invoice.action_post()
        self.assertIn(invoice, tx.payment_id.reconciled_invoice_ids)
        final = order._create_invoices(final=True)
        self.assertEqual(final.amount_total, 11800.0)
        self.assertEqual(len(self.deduction_lines(final)), 1)

    def test_40_below_prepayment(self):
        """R57.3 (test 40): policy `auto_post`, 5,000.00 paid on the
        quotation: not confirmed, no invoice, a task for the salesperson."""
        self.set_policy("auto_post")
        order = self.create_order()
        charge = self.order_charge(order, amount=5000.0)
        self.pay(charge)
        self.assertIn(order.state, ("draft", "sent"))
        self.assertFalse(self.order_invoices(order))
        self.assertFalse(charge.charge_invoice_ids)
        self.assertEqual(order.amount_paid, 5000.0)
        self.assertIn(
            "Pago recibido en una cotización sin confirmar: confirme el pedido y "
            "facture el anticipo.",
            self.activity_summaries(charge, self.rosa),
        )
        # Policy `manual`: no task (R59, order charges).
        self.set_policy("manual")
        other = self.create_order()
        charge = self.order_charge(other, amount=5000.0)
        self.pay(charge)
        self.assertFalse(
            [
                s
                for s in self.activity_summaries(charge, self.rosa)
                if "sin confirmar" in s or "sin factura" in s
            ]
        )

    def test_57_order_already_invoiced(self):
        """R57.2 (our reading): an order already fully invoiced gets no
        second invoice; the payment is reconciled with its open invoice."""
        self.set_policy("auto_post")
        order = self.create_order(require_payment=False)
        order.action_confirm()
        invoice = order._create_invoices(final=True)
        invoice.action_post()
        charge = self.order_charge(order, amount=5000.0)
        tx = self.pay(charge)
        self.assertEqual(self.order_invoices(order), invoice)
        self.assertIn(invoice, tx.payment_id.reconciled_invoice_ids)
        self.assertEqual(invoice.amount_residual, 18600.0)

    def test_62_order_invoice_failure(self):
        """R62 for orders: when the down payment invoice cannot be posted,
        the payment stays, the invoice stays a draft and the accounting
        contact is told."""
        self.set_policy("auto_post")
        order = self.create_order()
        charge = self.order_charge(order)
        original = AccountMove._post

        def failing_post(move, soft=True):
            if move.filtered(lambda m: m.move_type == "out_invoice"):
                raise ValueError("Falta el RNC")
            return original(move, soft=soft)

        logger = "odoo.addons.payment_charge_request_sale"
        with (
            patch.object(AccountMove, "_post", failing_post),
            self.assertLogs(logger, "WARNING"),
        ):
            tx = self.pay(charge)
        self.assertTrue(tx.payment_id)
        self.assertEqual(charge.state, "paid")
        invoice = self.order_invoices(order)
        self.assertEqual(invoice.state, "draft")
        self.assertIn(
            f"No se pudo facturar el cobro {charge.name}: Falta el RNC",
            self.activity_summaries(charge, self.rosa),
        )

    def test_52_no_receipt_for_orders(self):
        """R74 (test 52): this module sends no receipt for order charges."""
        self.set_policy("manual")
        order = self.create_order()
        charge = self.order_charge(order)
        with self.mock_mail_gateway():
            self.pay(charge)
        # The receipt's subject is "<company>: pago recibido <reference>".
        receipts = self._new_mails.filtered(
            lambda m: f"pago recibido {charge.name}" in (m.subject or "")
        )
        self.assertFalse(receipts)
        # R71: the payment's note reaches the order.
        self.assertTrue(
            [b for b in self.bodies(order) if f"{charge.name} — Cobro pagado:" in b]
        )

    def test_102_templates_on_order_charge(self):
        """R102 (#242): the request, reminder and receipt templates render on
        an order charge whose optional fields are empty: no expiry, a
        customer without email or language, nothing paid yet."""
        self.lucia.write({"lang": False, "email": False})
        order = self.create_order(partner=self.lucia, validity=False)
        charge = self.order_charge(order, amount=1000.0, expiry_date=False)
        self.assertFalse(charge.expiry_date)
        self.assertEqual(charge.sale_order_id, order)
        for xmlid in (
            "mail_template_charge_request",
            "mail_template_charge_reminder",
            "mail_template_charge_receipt",
        ):
            template = self.env.ref(f"payment_charge_request.{xmlid}")
            for field in ("subject", "body_html", "partner_to", "lang"):
                with self.subTest(template=xmlid, field=field):
                    rendered = template._render_field(field, charge.ids)
                    self.assertIn(charge.id, rendered)
            body = text(template._render_field("body_html", charge.ids)[charge.id])
            self.assertIn(charge.name, body)

    def test_87_order_paid_elsewhere(self):
        """R87 for orders: an open order charge with nothing paid is
        cancelled when the order's amount paid reaches its total by other
        means."""
        self.set_policy("manual")
        order = self.create_order(require_payment=False)
        charge = self.order_charge(order, amount=1000.0)
        partly = self.order_charge(order, amount=500.0)
        self.pay(partly)
        tx = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": self.p_tarjeta.id,
                    "payment_method_id": self.p_tarjeta.payment_method_ids[:1].id,
                    "amount": 23100.0,
                    "currency_id": self.dop.id,
                    "partner_id": self.brisa.id,
                    "reference": "S-OTRA-VIA",
                    "sale_order_ids": [Command.set(order.ids)],
                }
            )
        )
        self.set_tx_state(tx, "done")
        self.assertEqual(order.amount_paid, 23600.0)
        self.assertEqual(charge.state, "cancelled")
        self.assertEqual(charge.cancel_reason, "Factura pagada por otra vía.")
        self.assertEqual(partly.state, "paid")


@tagged("post_install", "-at_install")
class TestAssignOrder(SaleChargeCommon):
    def _paid_charge(self, partner=None, amount=5900.0):
        self.set_policy("manual")
        charge = self.create_charge(partner=partner or self.brisa, amount=amount)
        tx = self.pay(charge)
        return charge, tx

    def test_41_assign(self):
        """R64 (test 41): a paid charge without order is assigned to a
        quotation of the same customer: it counts in the order's amount
        paid, both get a note, nothing is invoiced or confirmed."""
        charge, tx = self._paid_charge()
        order = self.create_order()
        juan_order = self.create_order(partner=self.juan)
        other_order = self.create_order()
        self.assertTrue(charge.with_user(self.rosa).can_assign_order)
        wizard = (
            self.env["payment.charge.assign.order"]
            .with_user(self.rosa)
            .create({"charge_id": charge.id})
        )
        self.assertIn(order, wizard.allowed_order_ids)
        self.assertNotIn(juan_order, wizard.allowed_order_ids)
        self.assertIn(other_order, wizard.allowed_order_ids)
        wizard.sale_order_id = order
        wizard.action_assign()
        self.assertEqual(charge.sale_order_id, order)
        self.assertIn(order, tx.sale_order_ids)
        self.assertEqual(order.amount_paid, 5900.0)
        self.assertIn(order.state, ("draft", "sent"))
        self.assertFalse(self.order_invoices(order))
        self.assertFalse(charge.charge_invoice_ids)
        self.assertTrue(
            [b for b in self.bodies(order) if charge.name in b and order.name in b]
        )
        self.assertTrue(
            [b for b in self.bodies(charge) if order.name in b],
        )
        self.assertFalse(charge.can_assign_order)
        # Now an order charge: no "Crear factura", not "Cobrados sin factura".
        self.assertFalse(charge.can_create_invoice)
        self.assertFalse(charge.is_uninvoiced)

    def test_41_assign_refused(self):
        """R64: another customer's, company's or currency's order, an
        invoiced charge, or an unpaid one, is refused."""
        charge, _tx = self._paid_charge()
        juan_order = self.create_order(partner=self.juan)
        wizard = (
            self.env["payment.charge.assign.order"]
            .with_user(self.rosa)
            .create({"charge_id": charge.id, "sale_order_id": juan_order.id})
        )
        with self.assertRaises(UserError):
            wizard.action_assign()
        unpaid = self.create_charge(partner=self.brisa, amount=100.0)
        self.assertFalse(unpaid.can_assign_order)
        with self.assertRaises(UserError):
            unpaid.with_user(self.rosa).action_open_assign_order()
        invoiced, _tx = self._paid_charge(amount=1000.0)
        invoiced.with_user(self.carlos).action_create_invoice()
        self.assertFalse(invoiced.can_assign_order)
        # Luis cannot write Rosa's charge.
        with self.assertRaises(AccessError):
            charge.with_user(self.luis).action_open_assign_order()


@tagged("post_install", "-at_install")
class TestOrderSmartButtonAndCompanies(SaleChargeCommon):
    def test_95_smart_button(self):
        """R95: the order shows its charges: count and net."""
        self.set_policy("manual")
        order = self.create_order()
        first = self.order_charge(order, amount=1000.0)
        self.order_charge(order, amount=2000.0)
        self.pay(first)
        order.invalidate_recordset()
        self.assertEqual(order.charge_request_count, 2)
        self.assertEqual(order.charge_amount_net, 1000.0)
        action = order.action_view_charge_requests()
        self.assertEqual(
            self.env["payment.charge.request"].search(action["domain"]),
            order.charge_request_ids,
        )
        arch = self.env["sale.order"].get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        self.assertIn('name="action_view_charge_requests"', arch)

    def test_53_menu(self):
        """R53: a "Cobros" menu under Sales > Orders."""
        menu = self.env.ref("payment_charge_request_sale.menu_payment_charge_sale")
        self.assertEqual(menu.parent_id, self.env.ref("sale.sale_order_menu"))
        self.assertEqual(
            menu.action,
            self.env.ref("payment_charge_request.action_payment_charge_request"),
        )
        self.assertEqual(menu.with_context(lang="es_DO").name, "Cobros")

    def test_92_company_b(self):
        """R100c, R42 (test 92): Ana, in company B, charges B's quotation
        for Coral Client Inc (USD 1,000.00): company B's sequence and
        branding, P-B only; Rosa cannot read it."""
        b = self.company_b
        self.company_b.with_user(self.ana).write({"charge_invoice_policy": "manual"})
        pricelist = (
            self.env["product.pricelist"]
            .sudo()
            .create({"name": "USD B", "currency_id": self.usd.id, "company_id": b.id})
        )
        order = self.create_order(
            pricelist=pricelist,
            partner=self.client_inc,
            quantity=1,
            price=1000.0,
            taxes=self.env["account.tax"],
            company=b,
            user=self.ana,
            require_payment=False,
        )
        self.assertEqual(order.currency_id, self.usd)
        ana = self.ana.with_context(allowed_company_ids=[b.id, self.company.id])
        action = (
            order.with_user(ana)
            .with_context(allowed_company_ids=[b.id, self.company.id])
            .action_open_charge_wizard()
        )
        wizard = (
            self.env["payment.charge.request.wizard"]
            .with_user(self.ana)
            .with_context(allowed_company_ids=[b.id, self.company.id])
            .browse(action["res_id"])
        )
        self.assertEqual(wizard.company_id, b)
        self.assertEqual(wizard.amount, 1000.0)
        self.assertEqual(wizard.currency_id, self.usd)
        wizard.action_preview()
        wizard.action_create_link()
        charge = wizard.charge_id
        self.assertEqual(charge.name, "COB/2027/00001")
        self.assertEqual(charge.company_id, b)
        html = self.page(charge.sudo().access_key).text
        self.assertIn("Coral Export LLC", html)
        self.assertIn(f'data-provider-id="{self.p_b.id}"', html)
        self.assertNotIn(f'data-provider-id="{self.p_tarjeta.id}"', html)
        with self.assertRaises(AccessError):
            charge.with_user(self.rosa).read(["name"])
