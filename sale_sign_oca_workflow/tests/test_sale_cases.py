# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Quotations on real records (I6): changed after sending, signed twice, signed
after the deadline, and both signed and paid (R116, R119, R121-R127)."""

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import freeze_time, tagged

from odoo.addons.sign_oca_workflow.tests.common import SEND_AT

from .common import SaleSignCommon

CHANGED = "El documento de origen cambió después de enviarse a firmar."


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestSaleCases(SaleSignCommon):
    # Changed after sending ---------------------------------------------------------
    def test_r123_line_changed_directly(self):
        """R119, R123: a line changed, added or removed outside the order form
        cancels the waiting request, as a change from the form does."""
        so1 = self.make_so1()
        first = self.send_order(so1)
        so1.order_line.with_user(self.u3).write({"price_unit": 9000.0})
        self.assertEqual(first.state, "3_cancel")
        self.assertEqual(first.cancel_reason, CHANGED)
        second = self.send_order(so1)
        self.env["sale.order.line"].with_user(self.u3).create(
            {
                "order_id": so1.id,
                "product_id": self.service.id,
                "product_uom_qty": 1,
                "price_unit": 500.0,
                "tax_ids": [Command.clear()],
            }
        )
        self.assertEqual(second.state, "3_cancel")
        third = self.send_order(so1)
        so1.order_line[-1:].with_user(self.u3).unlink()
        self.assertEqual(third.state, "3_cancel")

    def test_r123_other_changes_keep_the_request(self):
        """R123 (#311): a change to something the signer did not agree to (the
        salesperson, the tags) keeps the request waiting."""
        so1 = self.make_so1()
        request = self.send_order(so1)
        tag = self.env["crm.tag"].create({"name": "Etiqueta de prueba"})
        so1.with_user(self.u3).write(
            {"user_id": self.u1.id, "tag_ids": [Command.link(tag.id)]}
        )
        self.assertEqual(so1.user_id, self.u1)
        self.assertEqual(request.state, "0_sent")
        for field in ("partner_id", "note", "validity_date"):
            self.assertIn(field, so1._sign_workflow_watched_fields())
        self.assertNotIn("user_id", so1._sign_workflow_watched_fields())

    def test_r123_agreed_header_fields_cancel(self):
        """R119, R123 (#311): the customer's reference, the order date, the
        invoicing and delivery addresses and the fiscal position are part of what
        the signer agreed to: changing any of them cancels the waiting request."""
        Partner = self.env["res.partner"]
        invoicing = Partner.create(
            {
                "name": "Facturación Ficticia",
                "type": "invoice",
                "parent_id": self.p1.id,
                "email": "facturacion@example.com",
            }
        )
        delivery = Partner.create(
            {
                "name": "Almacén Ficticio",
                "type": "delivery",
                "parent_id": self.p1.id,
                "street": "Calle Inventada 1",
            }
        )
        position = self.env["account.fiscal.position"].create(
            {"name": "Posición fiscal de prueba", "company_id": self.company.id}
        )
        changes = {
            "client_order_ref": "OC-PRUEBA-1",
            "date_order": "2027-03-02 10:00:00",
            "partner_invoice_id": invoicing.id,
            "partner_shipping_id": delivery.id,
            "fiscal_position_id": position.id,
        }
        so1 = self.make_so1()
        for field, value in changes.items():
            with self.subTest(field=field):
                self.assertIn(field, so1._sign_workflow_watched_fields())
                request = self.send_order(so1)
                so1.with_user(self.u3).write({field: value})
                self.assertEqual(request.state, "3_cancel")
                self.assertEqual(request.cancel_reason, CHANGED)

    def test_r123_watched_header_field(self):
        """R123: changing the payment terms of the quotation cancels."""
        so1 = self.make_so1()
        request = self.send_order(so1)
        terms = self.env["account.payment.term"].create({"name": "Plazo de prueba"})
        so1.with_user(self.u3).write({"payment_term_id": terms.id})
        self.assertEqual(request.state, "3_cancel")

    # Signed twice ------------------------------------------------------------------
    def test_r116_one_request_at_a_time(self):
        """R116, R122: while a request waits, no second one can be sent for the
        quotation, by the button or by any other path; a confirmed order is not
        sent to sign."""
        so1 = self.make_so1()
        request = self.send_order(so1)
        with self.assertRaisesRegex(UserError, request.workflow_ref):
            so1.with_user(self.u3).action_sign_workflow_send()
        other = self.make_q2(record_ref=f"sale.order,{so1.id}")
        with self.assertRaises(UserError):
            self.send(other)
        self.assertEqual(other.state, "1_draft")
        request.with_user(self.u3).cancel(reason="Prueba")
        so1.action_confirm()
        with self.assertRaises(UserError):
            so1.with_user(self.u3).action_sign_workflow_send()

    def test_r126_signing_twice_on_one_request(self):
        """R51, R126, R127: the customer cannot sign the same request twice; the
        order is updated and confirmed once."""
        so1 = self.make_so1()
        request = self.send_order(so1)
        self.sign_request(request)
        p1 = self.signer(request, self.p1)
        with self.assertRaises(ValidationError):
            self.acting(p1).action_sign(self.items_for(p1))
        self.assertEqual(so1.state, "sale")
        self.assertEqual(len(self.signed_notes(so1)), 1)
        self.assertEqual(len(self.events(request, "source_updated")), 1)
        self.assertEqual(len(self.events(request, "signed")), 1)

    def test_r126_two_requests_signed(self):
        """R126, R127, R128: with confirmation off, a quotation signed, then sent
        and signed again, keeps the latest signature; each completion leaves its
        note, and neither confirms."""
        self.company.sign_workflow_sale_confirm = False
        so1 = self.make_so1()
        first = self.send_order(so1)
        self.sign_request(first)
        self.assertEqual(so1.state, "sent")
        self.assertEqual(self.source_data(first)["not_confirmed_because"], "setting")
        first_time = so1.signed_on
        self.assertTrue(so1.sign_workflow_can_send)
        with freeze_time("2027-03-02 14:00:00"):
            second = self.send_order(so1)
            self.sign_request(second)
        self.assertEqual(second.state, "2_signed")
        self.assertGreater(so1.signed_on, first_time)
        self.assertEqual(so1.signed_on, self.signer(second, self.p1).signed_on)
        self.assertEqual(so1.state, "sent")
        self.assertEqual(len(self.signed_notes(so1)), 2)
        so1.invalidate_recordset()
        self.assertEqual(so1.sign_workflow_request_count, 2)
        self.assertTrue(so1.sign_workflow_status.startswith(second.workflow_ref))

    # Deadline ----------------------------------------------------------------------
    def test_r21_signed_after_the_deadline(self):
        """R21, R22, R124: after the request's deadline the customer cannot sign;
        the order keeps no signature, the job closes the request, and the portal
        asks for Community's signature again."""
        so1 = self.make_so1()
        so1.require_signature = True
        request = self.send_order(so1, expiry_date="2027-03-10")
        p1 = self.signer(request, self.p1)
        self.prepare_signer(p1)
        with freeze_time("2027-03-11 04:00:00"):
            with self.assertRaises(ValidationError):
                self.acting(p1).action_sign(self.items_for(p1))
            self.assertFalse(so1.signature)
            self.assertFalse(so1.signed_by)
            self.assertEqual(so1.state, "sent")
            with self.mock_mail_gateway():
                self.env["sign.oca.request"]._cron_sign_workflow()
            self.assertEqual(request.state, "5_expired")
            self.assertTrue(so1._has_to_be_signed())
            self.assertFalse(self.events(request, "source_updated"))
            self.assertTrue(so1.sign_workflow_can_send)

    # Signed and paid ---------------------------------------------------------------
    def pay(self, order):
        """A payment of the whole order, done, as Community's checkout leaves it,
        then Community's confirmation by amount."""
        company = order.company_id
        if not self.env["account.journal"].search_count(
            [("type", "=", "bank"), ("company_id", "=", company.id)], limit=1
        ):
            # OCA's account_payment_base_oca refuses a provider without a bank
            # journal in its company.
            self.env["account.journal"].create(
                {"name": "Banco de prueba", "type": "bank", "code": "BPRB"}
            )
        method = self.env.ref("payment.payment_method_unknown")
        provider = self.env["payment.provider"].create(
            {
                "name": "Proveedor de prueba",
                "code": "none",
                "state": "test",
                "payment_method_ids": [Command.set(method.ids)],
            }
        )
        method.active = True
        transaction = self.env["payment.transaction"].create(
            {
                "provider_id": provider.id,
                "payment_method_id": method.id,
                "amount": order.amount_total,
                "currency_id": order.currency_id.id,
                "partner_id": order.partner_id.id,
                "reference": f"PRUEBA-{order.name}",
                "operation": "online_redirect",
                "sale_order_ids": [Command.set(order.ids)],
                "state": "done",
            }
        )
        with self.mock_mail_gateway():
            transaction._check_amount_and_confirm_order()
        return transaction

    def test_r127_signed_then_paid(self):
        """R127: a quotation that must be paid first is signed but not confirmed;
        the payment then confirms it, as Community does."""
        so1 = self.make_so1()
        so1.write({"require_payment": True, "prepayment_percent": 1.0})
        request = self.send_order(so1)
        self.sign_request(request)
        self.assertEqual(so1.signed_by, "Cliente Ficticio SRL")
        self.assertEqual(so1.state, "sent")
        data = self.source_data(request)
        self.assertEqual(data["not_confirmed_because"], "payment")
        self.pay(so1)
        self.assertEqual(so1.state, "sale")
        self.assertEqual(so1.signed_by, "Cliente Ficticio SRL")

    def test_r127_paid_then_signed(self):
        """R124, R126, R127: the customer pays while the request waits; Community
        confirms the order. Signing then completes: the order keeps its
        confirmation and gets the signature, without a second confirmation or an
        error."""
        so1 = self.make_so1()
        so1.write({"require_payment": True, "prepayment_percent": 1.0})
        request = self.send_order(so1)
        self.pay(so1)
        self.assertEqual(so1.state, "sale")
        self.assertEqual(request.state, "0_sent")
        self.sign_request(request)
        self.assertEqual(request.state, "2_signed")
        self.assertEqual(so1.state, "sale")
        self.assertEqual(so1.signed_by, "Cliente Ficticio SRL")
        self.assertTrue(so1.signature)
        data = self.source_data(request)
        self.assertEqual(
            data,
            {
                "model": "sale.order",
                "confirmed": False,
                "not_confirmed_because": "state",
            },
        )
        self.assertFalse(
            request.activity_ids.filtered(
                lambda a: (a.summary or "").startswith("No se pudo actualizar")
            )
        )
