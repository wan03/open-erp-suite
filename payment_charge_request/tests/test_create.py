# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Section A of specs/payment_charge_request.md: acceptance tests 1-4 and 7."""

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from .common import ChargeCommon, text


@tagged("post_install", "-at_install")
class TestCreate(ChargeCommon):
    def test_01_charge_from_contact(self):
        """R1, R2, R3, R10 (test 1): Rosa charges Juan Pérez from his contact."""
        self.set_policy("manual")
        wizard = self.wizard(self.juan)
        self.assertEqual(wizard.partner_id, self.juan)
        self.assertEqual(wizard.currency_id, self.dop)
        self.assertFalse(wizard.description)
        self.assertFalse(wizard.amount)
        # 2027-01-11 10:00 Santo Domingo is 14:00 UTC.
        self.assertEqual(wizard.expiry_date, self.utc("2027-01-11 14:00:00"))
        self.assertFalse(wizard.partner_readonly)
        wizard.write({"amount": 5900.0, "description": "Juego de sillas (anticipo)"})
        wizard.action_preview()
        self.assertEqual(wizard.step, "preview")
        self.assertIn("RD$ 5,900.00", text(wizard.preview_html))
        self.assertIn("Juego de sillas (anticipo)", text(wizard.preview_html))
        self.assertIn("P-Tarjeta", wizard.method_names)
        wizard.action_create_link()
        self.assertEqual(wizard.step, "share")
        charge = wizard.charge_id
        self.assertEqual(charge.name, "COB/2027/00001")
        self.assertEqual(charge.state, "issued")
        self.assertEqual(charge.amount, 5900.0)
        self.assertEqual(charge.currency_id, self.dop)
        self.assertEqual(charge.user_id, self.rosa)
        self.assertEqual(charge.tz, "America/Santo_Domingo")
        self.assertEqual(len(charge.sudo().access_key), 43)
        self.assertTrue(
            charge.public_url.endswith("/cobro/" + charge.sudo().access_key)
        )
        self.assertTrue(charge.public_url.startswith("http"))
        self.assertIn(
            "Cobro COB/2027/00001 creado por RD$ 5,900.00.", self.bodies(self.juan)
        )
        self.assertIn(self.rosa.partner_id, charge.message_partner_ids)
        self.assertNotIn(self.juan, charge.message_partner_ids)

    def test_02_policy_required(self):
        """R7.4, R56 (test 2): with no charge invoice policy, a charge without
        invoice is blocked; an invoice charge is not."""
        self.assertFalse(self.company.charge_invoice_policy)
        wizard = self.wizard(self.juan)
        wizard.write({"amount": 5900.0, "description": "Juego de sillas (anticipo)"})
        message = (
            "Antes de cobrar sin factura, un administrador de contabilidad debe "
            "elegir en Ajustes cómo se facturan los cobros."
        )
        self.assertIn(message, wizard.blocking_message)
        with self.assertRaisesRegex(UserError, message):
            wizard.action_create_link()
        self.assertFalse(self.env["payment.charge.request"].search([]))
        invoice = self.create_invoice()
        wizard = self.wizard(invoice, self.carlos)
        wizard.amount = 5000.0
        wizard.action_preview()
        wizard.action_create_link()
        self.assertTrue(wizard.charge_id)

    def test_03_methods_and_currency(self):
        """R7.3, R41 (test 3): no compatible method blocks the wizard."""
        self.set_policy("manual")
        wizard = self.wizard(self.juan)
        wizard.write(
            {
                "amount": 50.0,
                "currency_id": self.usd.id,
                "description": "Anticipo en dólares",
                "provider_ids": [(6, 0, self.p_cripto.ids)],
            }
        )
        self.assertFalse(wizard.blocking_message)
        wizard.action_preview()
        wizard.action_create_link()
        self.assertEqual(wizard.charge_id.currency_id, self.usd)
        wizard = self.wizard(self.juan)
        wizard.write(
            {
                "amount": 50.0,
                "description": "Anticipo",
                "provider_ids": [(6, 0, self.p_cripto.ids)],
            }
        )
        message = (
            "Ningún método de pago acepta este cobro (moneda DOP, cliente de "
            "República Dominicana). Revise los métodos de pago de la compañía."
        )
        self.assertEqual(wizard.blocking_message, message)
        with self.assertRaisesRegex(UserError, "Ningún método de pago acepta"):
            wizard.action_preview()

    def test_04_charge_from_invoice(self):
        """R1.2, R3, R5.1 (test 4): defaults and maximum from an invoice."""
        invoice = self.create_invoice()
        self.assertEqual(invoice.amount_total, 11800.0)
        self.assertEqual(invoice.name, "INV/2027/00001")
        self.assertTrue(invoice.can_charge)
        wizard = self.wizard(invoice, self.carlos)
        self.assertEqual(wizard.partner_id, self.juan)
        self.assertTrue(wizard.partner_readonly)
        self.assertTrue(wizard.currency_readonly)
        self.assertEqual(wizard.currency_id, self.dop)
        self.assertEqual(wizard.amount, 11800.0)
        self.assertEqual(wizard.description, "Factura INV/2027/00001")
        wizard.amount = 5000.0
        wizard.action_preview()
        wizard.action_create_link()
        c1 = wizard.charge_id
        self.assertEqual(c1.invoice_id, invoice)
        self.assertIn(invoice, c1.charge_invoice_ids)
        wizard = self.wizard(invoice, self.carlos)
        self.assertEqual(wizard.amount, 6800.0)
        wizard.amount = 7000.0
        message = "El monto supera el saldo pendiente de INV/2027/00001 (RD$ 6,800.00)."
        self.assertEqual(text(wizard.blocking_message), message)
        with self.assertRaises(UserError):
            wizard.action_preview()
        # A balance of 0: nothing left to charge.
        wizard.amount = 6800.0
        wizard.action_preview()
        wizard.action_create_link()
        wizard = self.wizard(invoice, self.carlos)
        self.assertEqual(
            text(wizard.blocking_message),
            "No queda saldo por cobrar en INV/2027/00001.",
        )

    def test_04b_button_visibility(self):
        """R1: the button never appears on vendor bills, drafts or credit notes."""
        draft = self.create_invoice(post=False)
        self.assertFalse(draft.can_charge)
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.juan.id,
                "invoice_date": "2027-01-04",
                "invoice_line_ids": [
                    (0, 0, {"name": "Madera", "quantity": 1, "price_unit": 100.0})
                ],
            }
        )
        bill.action_post()
        self.assertFalse(bill.can_charge)
        with self.assertRaises(UserError):
            self.wizard(bill, self.carlos)
        # Users who may not create charges get no button and no wizard.
        stranger = self.env["res.users"].create(
            {
                "name": "Empleado sin ventas",
                "login": "empleado",
                "group_ids": [(6, 0, self.env.ref("base.group_user").ids)],
                "company_id": self.company.id,
                "company_ids": [(6, 0, self.company.ids)],
            }
        )
        with self.assertRaises(AccessError):
            self.wizard(self.juan, stranger)
        arch = (
            self.env["res.partner"]
            .with_user(stranger)
            .get_views([(False, "form")])["views"]["form"]["arch"]
        )
        self.assertNotIn("action_open_charge_wizard", arch)
        arch = (
            self.env["res.partner"]
            .with_user(self.rosa)
            .get_views([(False, "form")])["views"]["form"]["arch"]
        )
        self.assertIn("action_open_charge_wizard", arch)

    def test_05_other_checks(self):
        """R7.2, R7.5, R7.6: other company's contact, past expiry, minimum
        above the amount."""
        self.set_policy("manual")
        other = self.env["res.partner"].create(
            {"name": "Contacto de B", "company_id": self.company_b.id}
        )
        wizard = self.wizard(self.juan)
        wizard.write(
            {
                "amount": 100.0,
                "description": "Prueba",
                "partner_id": other.id,
            }
        )
        self.assertIn(
            "Este contacto pertenece a otra compañía.", wizard.blocking_message
        )
        wizard.partner_id = self.juan
        wizard.expiry_date = "2027-01-03 10:00:00"
        self.assertIn("La fecha de vencimiento ya pasó.", wizard.blocking_message)
        wizard.expiry_date = False
        wizard.write({"allow_partial": True, "min_partial_amount": 200.0})
        self.assertIn(
            "El pago mínimo no puede superar el monto.", wizard.blocking_message
        )
        with self.assertRaises(UserError):
            wizard.action_preview()
        wizard.min_partial_amount = 50.0
        self.assertFalse(wizard.blocking_message)

    def test_06_information_lines(self):
        """R8: other open charges of the customer, and test-mode methods."""
        self.create_charge()
        wizard = self.wizard(self.juan)
        wizard.write({"amount": 100.0, "description": "Otro"})
        self.assertIn(
            "Ya hay 1 cobro(s) abiertos para este cliente.", text(wizard.info_html)
        )
        self.assertNotIn("modo de prueba", text(wizard.info_html))
        self.p_prueba.is_published = True
        wizard.invalidate_recordset()
        self.assertIn(
            "Hay métodos de pago en modo de prueba: no cobran dinero real.",
            text(wizard.info_html),
        )
        self.assertIn(
            "Modo de prueba: este pago no es real.", text(wizard.preview_html)
        )

    def test_07_fixed_fields(self):
        """R11 (test 7): only expiry, salesperson and reminders change."""
        invoice = self.create_invoice()
        wizard = self.wizard(invoice, self.carlos)
        wizard.amount = 5000.0
        wizard.action_preview()
        wizard.action_create_link()
        charge = wizard.charge_id.with_user(self.carlos)
        charge.write({"expiry_date": "2027-01-20 14:00:00", "no_reminders": True})
        self.assertTrue(charge.no_reminders)
        with self.assertRaises(UserError):
            charge.write({"amount": 1.0})
        with self.assertRaises(UserError):
            charge.write({"description": "Otra cosa"})

    def test_08_expiry_change(self):
        """R26: a past expiry is refused; a new one makes an expired charge
        payable again and is noted."""
        charge = self.create_charge()
        with self.assertRaisesRegex(
            ValidationError, "La fecha de vencimiento ya pasó."
        ):
            charge.with_user(self.rosa).expiry_date = "2027-01-03 14:00:00"
        self.move_to("2027-01-12 15:00:00")
        charge.env.add_to_compute(charge._fields["state"], charge)
        charge._recompute_recordset(["state"])
        self.assertEqual(charge.state, "expired")
        charge.with_user(self.rosa).expiry_date = "2027-01-20 14:00:00"
        self.assertEqual(charge.state, "issued")
        self.assertTrue(
            any(
                "Vencimiento cambiado de 11/01/2027 10:00 a 20/01/2027 10:00." in b
                for b in self.bodies(charge)
            )
        )

    def test_09_reference_sequence_per_company(self):
        """R10, R100c: references follow one sequence per company and year."""
        first = self.create_charge()
        second = self.create_charge(amount=100.0)
        self.assertEqual(first.name, "COB/2027/00001")
        self.assertEqual(second.name, "COB/2027/00002")
        other = self.env["payment.charge.request"].create(
            {
                "company_id": self.company_b.id,
                "partner_id": self.client_inc.id,
                "description": "Export",
                "amount": 1000.0,
                "currency_id": self.usd.id,
            }
        )
        self.assertEqual(other.name, "COB/2027/00001")
        self.assertNotEqual(other.access_key, first.access_key)
