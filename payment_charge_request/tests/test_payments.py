# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Sections D, E, F and H of specs/payment_charge_request.md: acceptance tests
30-38, 45-47 and 55-59."""

from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.account.models.account_move import AccountMove

from .common import ChargeCommon, text


@tagged("post_install", "-at_install")
class TestPayments(ChargeCommon):
    def _invoice_charge(self, amount=5000.0):
        invoice = self.create_invoice()
        wizard = self.wizard(invoice, self.carlos)
        wizard.amount = amount
        wizard.action_preview()
        wizard.action_create_link()
        return invoice, wizard.charge_id

    def _brisa_charge(self, policy, amount=5900.0):
        self.set_policy(policy)
        return self.create_charge(partner=self.brisa, amount=amount)

    # ------------------------------------------------------------------ D

    def test_30_invoice_charge(self):
        """R46, R48, 0.3 (test 30): a payment on an invoice charge is
        reconciled with the invoice by Community; no other invoice."""
        invoice, c1 = self._invoice_charge()
        moves_before = self.env["account.move"].search(
            [("move_type", "=", "out_invoice")]
        )
        tx = self.pay(c1)
        self.assertEqual(tx.invoice_ids, invoice)
        payment = tx.payment_id
        self.assertIn(payment.state, ("in_process", "paid"))
        self.assertEqual(payment.amount, 5000.0)
        self.assertEqual(payment.journal_id.name, "Banco Coral")
        self.assertIn(invoice, payment.reconciled_invoice_ids)
        self.assertEqual(invoice.amount_residual, 6800.0)
        self.assertEqual(invoice.payment_state, "partial")
        self.assertEqual(c1.state, "paid")
        self.assertEqual(
            self.env["account.move"].search([("move_type", "=", "out_invoice")]),
            moves_before,
        )

    # ------------------------------------------------------------------ E

    def test_31_auto_post(self):
        """R57.1, R55 (test 31): an invoice posted and reconciled."""
        charge = self._brisa_charge("auto_post")
        tx = self.pay(charge)
        invoice = charge.charge_invoice_ids
        self.assertEqual(len(invoice), 1)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.partner_id, self.brisa)
        self.assertEqual(str(invoice.invoice_date), "2027-01-04")
        line = invoice.invoice_line_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line.product_id, self.charge_product)
        self.assertEqual(
            line.product_id.with_context(lang="es_DO").name,
            "Pago anticipado de cliente",
        )
        self.assertIn("Juego de sillas (anticipo)", line.name)
        self.assertIn(charge.name, line.name)
        self.assertEqual(invoice.amount_untaxed, 5000.0)
        self.assertEqual(invoice.amount_tax, 900.0)
        self.assertEqual(invoice.amount_total, 5900.0)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertIn(invoice, tx.payment_id.reconciled_invoice_ids)
        self.assertIn(invoice, tx.invoice_ids)
        self.assertFalse(charge.is_uninvoiced)

    # Invoices of charges read as the same invoice made by hand: in the
    # customer's language, as Community writes them, else the company's.
    # The charge's own messages and tasks stay in the salesperson's.

    def test_31_invoice_in_the_customers_language(self):
        """R57.1, R49 (test 31, customer's language): Rosa works in English,
        Hotel Brisa reads Spanish, and a provider's notification with no
        language processes the payment. The invoice is made and posted in
        Hotel Brisa's language; the charge's messages and Rosa's task are in
        English."""
        self.rosa.lang = "en_US"
        charge = self._brisa_charge("auto_post")
        with self.invoice_languages() as languages:
            self.pay_unattended(charge)
        invoice = charge.charge_invoice_ids
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(languages, {"created": ["es_DO"], "posted": ["es_DO"]})
        self.assertEqual(invoice.partner_id.lang, "es_DO")
        self.assertIn(
            "Charge paid: RD$ 5,900.00 with Método P-Tarjeta.", self.bodies(charge)
        )
        self.assertIn(
            f"{charge.name} — Charge paid: RD$ 5,900.00 with Método P-Tarjeta.",
            self.bodies(self.brisa),
        )
        self.assertIn(
            f"Charge {charge.name} paid: follow up.",
            self.activity_summaries(charge, self.rosa),
        )

    def test_31_customer_without_language(self):
        """R57.1 (test 31, customer's language): a customer with no language
        gets an invoice in the company's language, not in the
        salesperson's."""
        self.rosa.lang = "en_US"
        self.company.partner_id.lang = "es_DO"
        self.brisa.lang = False
        charge = self._brisa_charge("auto_post")
        with self.invoice_languages() as languages:
            self.pay_unattended(charge)
        self.assertEqual(charge.charge_invoice_ids.state, "posted")
        self.assertEqual(languages, {"created": ["es_DO"], "posted": ["es_DO"]})

    def test_35_draft_in_the_customers_language(self):
        """R58 (test 35, customer's language): the draft is made in Hotel
        Brisa's language; the accounting contact's task (here Rosa, no one
        being named) is in Rosa's English."""
        self.rosa.lang = "en_US"
        charge = self._brisa_charge("auto_draft")
        with self.invoice_languages() as languages:
            self.pay_unattended(charge)
        self.assertEqual(charge.charge_invoice_ids.state, "draft")
        self.assertEqual(languages, {"created": ["es_DO"], "posted": []})
        self.assertIn(
            f"Review and post the invoice of charge {charge.name}.",
            self.activity_summaries(charge, self.rosa),
        )

    def test_36_create_invoice_in_the_customers_language(self):
        """R59, R63 (test 36, customer's language): Rosa's task is in her
        English; Carlos, who also works in English, clicks "Crear factura"
        and the draft is made in Hotel Brisa's Spanish."""
        self.rosa.lang = "en_US"
        self.carlos.lang = "en_US"
        charge = self._brisa_charge("manual")
        self.pay_unattended(charge)
        self.assertIn(
            f"Charge {charge.name} received without invoice: invoice it or "
            "assign it to an order.",
            self.activity_summaries(charge, self.rosa),
        )
        # As the web client calls it: in Carlos's language.
        as_carlos = charge.with_user(self.carlos).with_context(lang="en_US")
        with self.invoice_languages() as languages:
            action = as_carlos.action_create_invoice()
        invoice = self.env["account.move"].browse(action["res_id"])
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(languages, {"created": ["es_DO"], "posted": []})

    def test_32_auto_post_exact_total(self):
        """R57.1 (test 32): the total equals the payment exactly."""
        charge = self._brisa_charge("auto_post", amount=1000.0)
        self.pay(charge)
        invoice = charge.charge_invoice_ids
        self.assertEqual(invoice.amount_untaxed, 847.46)
        self.assertEqual(invoice.amount_tax, 152.54)
        self.assertEqual(invoice.amount_total, 1000.0)

    def test_33_auto_post_partial(self):
        """R57 (test 33): one invoice per payment."""
        self.set_policy("auto_post")
        charge = self.create_charge(
            amount=3000.0, allow_partial=True, min_partial_amount=1000.0
        )
        tx1 = self.pay(charge, amount=1000.0)
        tx2 = self.pay(charge, amount=2000.0)
        invoices = charge.charge_invoice_ids.sorted("id")
        self.assertEqual(invoices.mapped("amount_total"), [1000.0, 2000.0])
        self.assertEqual(tx1.payment_id.reconciled_invoice_ids, invoices[0])
        self.assertEqual(tx2.payment_id.reconciled_invoice_ids, invoices[1])

    def test_34_product_without_tax(self):
        """R60 (test 34): no tax on the product, no tax on the invoice, and a
        warning in the settings."""
        self.charge_product.taxes_id = [Command.clear()]
        settings = self.env["res.config.settings"].with_user(self.ana).create({})
        self.assertTrue(settings.charge_product_without_tax)
        arch = settings.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn(
            "Este producto no tiene impuestos: las facturas de cobros sin pedido "
            "no llevarán impuestos.",
            arch,
        )
        charge = self._brisa_charge("auto_post")
        self.pay(charge)
        invoice = charge.charge_invoice_ids
        self.assertEqual(invoice.amount_untaxed, 5900.0)
        self.assertEqual(invoice.amount_tax, 0.0)
        # No product at all: no invoice, a task (R60).
        self.set_settings(charge_product_id=False)
        charge = self.create_charge(partner=self.brisa, amount=100.0)
        self.pay(charge)
        self.assertFalse(charge.charge_invoice_ids)
        self.assertIn(
            "Falta el producto de los cobros sin pedido en Ajustes.",
            self.activity_summaries(charge, self.rosa),
        )

    def test_35_auto_draft(self):
        """R58 (test 35): a draft invoice; posting it reconciles."""
        self.set_settings(charge_accounting_user_id=self.carlos.id)
        charge = self._brisa_charge("auto_draft")
        tx = self.pay(charge)
        invoice = charge.charge_invoice_ids
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.amount_total, 5900.0)
        self.assertIn(tx.payment_id.state, ("in_process", "paid"))
        self.assertFalse(tx.payment_id.reconciled_invoice_ids)
        self.assertIn(
            f"Revise y valide la factura del cobro {charge.name}.",
            self.activity_summaries(charge, self.carlos),
        )
        invoice.with_user(self.carlos).action_post()
        self.assertIn(invoice, tx.payment_id.reconciled_invoice_ids)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))

    def test_36_manual(self):
        """R59, R63 (test 36): payment on account, then "Create invoice"."""
        charge = self._brisa_charge("manual")
        tx = self.pay(charge)
        self.assertFalse(charge.charge_invoice_ids)
        self.assertFalse(tx.payment_id.reconciled_invoice_ids)
        receivable = tx.payment_id.move_id.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )
        self.assertEqual(receivable.amount_residual, -5900.0)
        self.assertIn(
            f"Cobro {charge.name} recibido sin factura: facture o asígnelo a un "
            "pedido.",
            self.activity_summaries(charge, self.rosa),
        )
        uninvoiced = self.env["payment.charge.request"].search(
            [("is_uninvoiced", "=", True)]
        )
        self.assertIn(charge, uninvoiced)
        # Rosa may not invoice.
        views = charge.with_user(self.rosa).get_views([(False, "form")])["views"]
        self.assertNotIn("action_create_invoice", views["form"]["arch"])
        with self.assertRaises(AccessError):
            charge.with_user(self.rosa).action_create_invoice()
        action = charge.with_user(self.carlos).action_create_invoice()
        invoice = self.env["account.move"].browse(action["res_id"])
        self.assertEqual(invoice.state, "draft")
        self.assertEqual(invoice.amount_total, 5900.0)
        self.assertFalse(charge.can_create_invoice)
        invoice.action_post()
        self.assertIn(invoice, tx.payment_id.reconciled_invoice_ids)
        uninvoiced = self.env["payment.charge.request"].search(
            [("is_uninvoiced", "=", True)]
        )
        self.assertNotIn(charge, uninvoiced)

    def test_37_invoice_failure(self):
        """R62 (test 37): the invoice stays a draft and a task says why."""
        charge = self._brisa_charge("auto_post")
        original = AccountMove._post

        def failing_post(move, soft=True):
            if move.filtered(lambda m: m.move_type == "out_invoice"):
                raise UserError(move.env._("Falta el RNC"))
            return original(move, soft=soft)

        logger = "odoo.addons.payment_charge_request.models.payment_charge_request"
        with (
            patch.object(AccountMove, "_post", failing_post),
            self.assertLogs(logger, "WARNING") as logs,
        ):
            tx = self.pay(charge)
        self.assertIn("invoice not posted: Falta el RNC", logs.output[0])
        self.assertIn(tx.payment_id.state, ("in_process", "paid"))
        self.assertEqual(charge.charge_invoice_ids.state, "draft")
        self.assertEqual(charge.state, "paid")
        self.assertIn(
            f"No se pudo facturar el cobro {charge.name}: Falta el RNC",
            self.activity_summaries(charge, self.rosa),
        )

    def test_38_policy_history(self):
        """R56 (test 38): who chose the policy, and when."""
        self.move_to("2027-01-02 13:00:00")
        self.set_policy("manual")
        self.move_to("2027-01-04 14:00:00")
        self.set_policy("auto_post")
        history = self.env["payment.charge.policy.change"].search(
            [("company_id", "=", self.company.id)], order="change_date, id"
        )
        self.assertEqual(len(history), 2)
        self.assertEqual(
            [(h.old_value, h.new_value, h.user_id) for h in history],
            [(False, "manual", self.ana), ("manual", "auto_post", self.ana)],
        )
        self.assertEqual(history[0].change_date, self.utc("2027-01-02 13:00:00"))
        self.assertEqual(history[1].change_date, self.utc("2027-01-04 14:00:00"))
        settings = (
            self.env["res.config.settings"]
            .with_user(self.ana)
            .with_context(lang="es_DO")
            .create({})
        )
        self.assertEqual(
            settings.charge_policy_chosen_text, "Elegido por Ana Admin el 04/01/2027"
        )
        self.assertEqual(
            self.company.with_user(self.carlos).charge_invoice_policy, "auto_post"
        )
        self.assertTrue(history.with_user(self.carlos).read(["new_value"]))
        with self.assertRaises(AccessError):
            self.company.with_user(self.carlos).write(
                {"charge_invoice_policy": "manual"}
            )
        # The history cannot be changed, not even by an administrator.
        with self.assertRaises(AccessError):
            history.with_user(self.ana).unlink()
        with self.assertRaises(AccessError):
            history.with_user(self.ana).write({"new_value": "manual"})
        # A system administrator who is not an accounting administrator may
        # not change the policy (R55).
        manager = self.env.ref("account.group_account_manager")
        self.ana.group_ids = [Command.unlink(manager.id)]
        with self.assertRaises(AccessError):
            self.set_policy("manual")

    # ------------------------------------------------------------------ F

    def test_45_states_and_refunds(self):
        """R50, R51, R81 (test 45): paid, partly refunded, refunded."""
        charge = self.create_charge()
        tx = self.pay(charge)
        self.assertEqual(charge.state, "paid")
        refund = tx._refund(1000.0)
        self.assertEqual(refund.charge_request_id, charge)
        self.set_tx_state(refund, "done")
        self.assertEqual(charge.state, "partly_refunded")
        self.assertEqual(charge.amount_refunded, 1000.0)
        self.assertEqual(charge.amount_net, 4900.0)
        refund = tx._refund(4900.0)
        self.set_tx_state(refund, "done")
        self.assertEqual(charge.state, "refunded")
        self.assertEqual(charge.amount_net, 0.0)
        self.assertIn(
            "Reembolso de RD$ 1,000.00 registrado.",
            [text(b) for b in self.bodies(charge)],
        )

    def test_46_expiry(self):
        """R50, R73 (test 46): the job marks expired charges."""
        charge = self.create_charge(expiry_date="2027-01-06 22:00:00")
        self.seen(charge, "Mozilla/5.0 Firefox/120.0")
        charge.invalidate_recordset()
        self.assertEqual(charge.state, "opened")
        job = self.env["payment.charge.request"]
        self.move_to("2027-01-06 21:59:00")
        job._cron_expire_and_remind()
        self.assertEqual(charge.state, "opened")
        self.move_to("2027-01-06 22:01:00")
        job._cron_expire_and_remind()
        self.assertEqual(charge.state, "expired")
        self.assertIn("El cobro venció sin pago completo.", self.bodies(charge))
        self.assertIn(
            f"Cobro {charge.name} vencido sin pago.",
            self.activity_summaries(charge, self.rosa),
        )
        html = text(self.page(charge.sudo().access_key).text)
        self.assertIn(
            "Este cobro venció el 06/01/2027. Pida un nuevo enlace a Muebles Coral "
            "SRL.",
            html,
        )
        self.assertNotEqual(self.post_pay(charge, self.p_tarjeta).status_code, 200)
        charge.with_user(self.rosa).expiry_date = "2027-01-10 22:00:00"
        self.assertEqual(charge.state, "opened")
        # Running the job again posts nothing new.
        job._cron_expire_and_remind()
        self.assertEqual(
            self.bodies(charge).count("El cobro venció sin pago completo."), 1
        )

    def test_47_partial_and_expired(self):
        """R50 (test 47): a partly paid charge past its expiry stays partial,
        with the flag "Expired"."""
        charge = self.create_charge(
            amount=3000.0,
            allow_partial=True,
            min_partial_amount=1000.0,
            expiry_date="2027-01-06 22:00:00",
        )
        self.pay(charge, amount=1000.0)
        self.move_to("2027-01-07 12:00:00")
        self.env["payment.charge.request"]._cron_expire_and_remind()
        self.assertEqual(charge.state, "partial")
        self.assertTrue(charge.is_expired)
        self.assertIn(
            charge,
            self.env["payment.charge.request"].search([("is_expired", "=", True)]),
        )

    # ------------------------------------------------------------------ H

    def test_55_cancel(self):
        """R80 (test 55)."""
        charge = self.create_charge()
        self.seen(charge, "Mozilla/5.0 Firefox/120.0")
        action = charge.with_user(self.rosa).action_open_cancel()
        wizard = (
            self.env[action["res_model"]]
            .with_user(self.rosa)
            .with_context(**action["context"])
            .create({"reason": "Cliente desistió"})
        )
        wizard.action_confirm()
        self.assertEqual(charge.state, "cancelled")
        self.assertEqual(charge.cancel_user_id, self.rosa)
        self.assertEqual(charge.cancel_reason, "Cliente desistió")
        self.assertIn(
            "Cobro anulado por Rosa Ventas. Motivo: Cliente desistió",
            self.bodies(charge),
        )
        self.assertIn(
            "Este cobro fue anulado. Si tiene dudas, contacte a Muebles Coral SRL.",
            self.page(charge.sudo().access_key).text,
        )
        self.assertNotEqual(self.post_pay(charge, self.p_tarjeta).status_code, 200)
        partial = self.create_charge(
            amount=3000.0, allow_partial=True, min_partial_amount=1000.0
        )
        self.pay(partial, amount=1000.0)
        with self.assertRaisesRegex(
            UserError, "No se puede anular un cobro con pagos recibidos o en proceso."
        ):
            partial.with_user(self.rosa).action_cancel("No")

    def test_56_refunds(self):
        """R81, R82, R86 (test 56)."""
        self.set_settings(charge_accounting_user_id=self.carlos.id)
        charge = self._brisa_charge("auto_post")
        tx = self.pay(charge)
        views = charge.with_user(self.rosa).get_views([(False, "form")])["views"]
        arch = views["form"]["arch"]
        self.assertIn("action_request_refund", arch)
        self.assertNotIn('name="action_refund"', arch)
        self.assertNotIn("action_external_refund", arch)
        arch = charge.with_user(self.carlos).get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        self.assertIn('name="action_refund"', arch)
        self.assertNotIn("action_request_refund", arch)
        action = charge.with_user(self.rosa).action_request_refund()
        self.env[action["res_model"]].with_user(self.rosa).with_context(
            **action["context"]
        ).create({"amount": 1000.0, "reason": "Mesa dañada"}).action_confirm()
        self.assertIn(
            "Reembolso solicitado: RD$ 1,000.00. Motivo: Mesa dañada",
            self.activity_summaries(charge, self.carlos),
        )
        self.assertEqual(charge.amount_net, 5900.0)
        with self.assertRaises(UserError):
            self.env[action["res_model"]].with_user(self.rosa).with_context(
                **action["context"]
            ).create({"amount": 9000.0, "reason": "Demasiado"}).action_confirm()
        action = charge.with_user(self.carlos).action_refund()
        self.assertEqual(action["res_model"], "payment.refund.wizard")
        self.assertEqual(action["context"]["active_id"], tx.payment_id.id)
        wizard = (
            self.env["payment.refund.wizard"]
            .with_user(self.carlos)
            .with_context(**action["context"])
            .create({"amount_to_refund": 1000.0})
        )
        wizard.action_refund()
        refund = charge.sudo().transaction_ids.filtered(
            lambda t: t.operation == "refund"
        )
        self.assertEqual(len(refund), 1)
        self.set_tx_state(refund, "done")
        self.assertEqual(charge.state, "partly_refunded")
        self.assertIn(
            f"Reembolso en el cobro {charge.name}: revise si corresponde una nota de "
            "crédito.",
            self.activity_summaries(charge, self.carlos),
        )

    def test_57_external_refund(self):
        """R83 (test 57): a refund made outside the provider."""
        self.set_policy("manual")
        wizard = self.wizard(self.juan)
        wizard.write(
            {
                "amount": 100.0,
                "currency_id": self.usd.id,
                "description": "Anticipo cripto",
                "provider_ids": [(6, 0, self.p_cripto.ids)],
            }
        )
        wizard.action_preview()
        wizard.action_create_link()
        charge = wizard.charge_id
        self.pay(charge, self.p_cripto)
        self.assertEqual(charge.state, "paid")
        self.assertFalse(charge.with_user(self.carlos).refundable_payment_ids)
        with self.assertRaises(UserError):
            charge.with_user(self.carlos).action_refund()
        outbound = self.env["account.payment"].create(
            {
                "payment_type": "outbound",
                "partner_type": "customer",
                "partner_id": self.juan.id,
                "amount": 100.0,
                "currency_id": self.usd.id,
                "journal_id": self.bank_journal.id,
            }
        )
        outbound.action_post()
        action = charge.with_user(self.carlos).action_external_refund()
        self.env[action["res_model"]].with_user(self.carlos).with_context(
            **action["context"]
        ).create({"payment_id": outbound.id, "amount": 100.0}).action_confirm()
        self.assertEqual(charge.state, "refunded")
        self.assertEqual(charge.refund_line_ids.user_id, self.carlos)
        other = self.create_charge(
            amount=50.0,
            currency_id=self.usd.id,
            provider_ids=[Command.set(self.p_cripto.ids)],
        )
        self.pay(other, self.p_cripto)
        with self.assertRaises(ValidationError):
            self.env["payment.charge.external.refund"].with_user(self.carlos).create(
                {"charge_id": other.id, "payment_id": outbound.id, "amount": 10.0}
            ).action_confirm()
        self.assertEqual(other.state, "paid")

    def test_58_overpayment(self):
        """R84 (test 58): two payments raced."""
        charge = self.create_charge()
        t1 = self.start_payment(charge, self.p_tarjeta)
        charge.sudo().transaction_ids.invalidate_recordset()
        # T1 never reached the provider; the customer started again.
        t2 = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": self.p_tarjeta.id,
                    "payment_method_id": self.p_tarjeta.payment_method_ids.id,
                    "reference": f"{charge.name}-x",
                    "amount": 5900.0,
                    "currency_id": self.dop.id,
                    "partner_id": self.juan.id,
                    "operation": "online_redirect",
                    "charge_request_id": charge.id,
                }
            )
        )
        self.set_tx_state(t2, "done")
        self.set_tx_state(t1, "done")
        self.assertEqual(charge.amount_net, 11800.0)
        self.assertTrue(charge.is_overpaid)
        self.assertIn(
            f"Cobro {charge.name} pagado de más por RD$ 5,900.00: revise el reembolso.",
            self.activity_summaries(charge, self.rosa),
        )
        self.assertIn(
            charge,
            self.env["payment.charge.request"].search([("is_overpaid", "=", True)]),
        )

    def test_59_late_payment_and_paid_elsewhere(self):
        """R85, R87 (test 59)."""
        charge = self.create_charge()
        tx = self.start_payment(charge, self.p_tarjeta)
        charge.with_user(self.rosa).action_cancel("Ya no")
        self.assertEqual(charge.state, "cancelled")
        self.set_tx_state(tx, "done")
        self.assertEqual(charge.state, "paid")
        self.assertTrue(charge.paid_after_cancel)
        self.assertIn(
            f"Pago recibido en el cobro anulado {charge.name}.",
            self.activity_summaries(charge, self.rosa),
        )
        # The invoice paid by a manual payment.
        invoice, c3 = self._invoice_charge(amount=11800.0)
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=invoice.ids
        ).create({"journal_id": self.bank_journal.id})._create_payments()
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        self.assertEqual(c3.state, "cancelled")
        self.assertEqual(c3.cancel_reason, "Factura pagada por otra vía.")
