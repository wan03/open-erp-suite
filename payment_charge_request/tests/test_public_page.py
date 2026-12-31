# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Section C of specs/payment_charge_request.md: acceptance tests 20-26 and 93
(page language), plus the attacks the issue asks to try on the routes."""

import json

from odoo.tests import tagged

from .common import ChargeCommon, text


@tagged("post_install", "-at_install")
class TestPublicPage(ChargeCommon):
    def test_20_page(self):
        """R31, R34, R42 (test 20): what a visitor sees."""
        charge = self.create_charge()
        response = self.page(charge.sudo().access_key)
        self.assertEqual(response.status_code, 200)
        html = text(response.text)
        for expected in (
            "Muebles Coral SRL",
            "ventas@coral.test",
            "COB/2027/00001",
            "Juego de sillas (anticipo)",
            "RD$ 5,900.00",
            "Vence el 11/01/2027 a las 10:00 (hora de America/Santo_Domingo)",
        ):
            self.assertIn(expected, html)
        self.assertIn(f'data-provider-id="{self.p_tarjeta.id}"', html)
        self.assertIn(f'data-provider-id="{self.p_transfer.id}"', html)
        self.assertNotIn(f'data-provider-id="{self.p_cripto.id}"', html)
        self.assertNotIn(f'data-provider-id="{self.p_prueba.id}"', html)
        self.assertNotIn(f'data-provider-id="{self.p_b.id}"', html)
        self.assertNotIn("Modo de prueba: este pago no es real.", html)
        for secret in ("Juan", "Pérez", "juan@cliente.test", "555 0102"):
            self.assertNotIn(secret, html)
        self.assertNotIn(f'data-partner-id="{self.juan.id}"', html)
        self.assertNotIn(f"partner_id={self.juan.id}", html)
        self.p_prueba.is_published = True
        html = text(self.page(charge.sudo().access_key).text)
        self.assertIn(f'data-provider-id="{self.p_prueba.id}"', html)
        self.assertIn("Modo de prueba: este pago no es real.", html)
        # A signed-in user sees the same page (R31).
        self.authenticate("luis.ventas", "luis.ventas")
        # (Community's routing may first send them to their language's URL.)
        response = self.url_open(f"/cobro/{charge.sudo().access_key}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Juego de sillas (anticipo)", response.text)

    def test_21_unknown_keys(self):
        """R32 (test 21): unknown and replaced keys give the same 404."""
        charge = self.create_charge()
        first = self.page("A" * 43)
        second = self.page("x")
        self.assertEqual(first.status_code, 404)
        self.assertEqual(second.status_code, 404)
        self.assertEqual(first.text, second.text)
        self.assertIn("Este enlace no es válido.", first.text)
        old = charge.sudo().access_key
        charge.with_user(self.rosa).action_regenerate_key()
        replaced = self.page(old)
        self.assertEqual(replaced.status_code, 404)
        self.assertEqual(replaced.text, first.text)
        self.assertEqual(self.page(charge.sudo().access_key).status_code, 200)
        # Other routes of an unknown key answer 404 too, and count nothing.
        self.assertEqual(self.seen(charge.with_context()).status_code, 204)
        response = self.url_open(f"/cobro/{old}/visto", data=b"", method="POST")
        self.assertEqual(response.status_code, 404)
        response = self.url_open(
            f"/cobro/{old}/pagar",
            data=json.dumps({"params": {}}),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 404)

    def test_22_headers(self):
        """R33 (test 22): no caching, no referrer, no indexing."""
        charge = self.create_charge()
        for response in (
            self.page(charge.sudo().access_key),
            self.page("x"),
            self.seen(charge),
        ):
            self.assertEqual(
                response.headers.get("Cache-Control"), "no-store", response.url
            )
            self.assertEqual(response.headers.get("Referrer-Policy"), "no-referrer")
            self.assertEqual(
                response.headers.get("X-Robots-Tag"), "noindex, nofollow"
            )
        html = self.page(charge.sudo().access_key).text
        self.assertIn('<meta name="robots" content="noindex, nofollow"', html)
        response = self.post_pay(charge, self.p_tarjeta, amount=1.0)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    def test_23_start_payment(self):
        """R45, R46 (test 23): the amount, currency, customer and company come
        from the charge; anything else is refused."""
        charge = self.create_charge()
        response = self.post_pay(charge, self.p_tarjeta, amount=1.0)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(charge.sudo().transaction_ids)
        response = self.post_pay(charge, self.p_tarjeta)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("result", response.json())
        tx = charge.sudo().transaction_ids
        self.assertEqual(len(tx), 1)
        self.assertEqual(tx.amount, 5900.0)
        self.assertEqual(tx.currency_id, self.dop)
        self.assertEqual(tx.partner_id, self.juan)
        self.assertEqual(tx.company_id, self.company)
        self.assertTrue(tx.reference.startswith("COB/2027/00001"))
        self.assertEqual(tx.charge_request_id, charge)
        self.assertFalse(tx.tokenize)
        self.assertEqual(tx.landing_route, f"/cobro/{charge.sudo().access_key}")
        self.assertFalse(tx.invoice_ids)
        # Another company's provider.
        response = self.post_pay(charge, self.p_b)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(charge.sudo().transaction_ids), 1)

    def test_23b_attacks(self):
        """R45, R100d: values a client should not choose."""
        charge = self.create_charge()
        other = self.create_charge(partner=self.brisa, amount=100.0)
        csrf = self.csrf(charge)
        attacks = {
            "currency": {"currency_id": self.usd.id},
            "customer": {"partner_id": self.brisa.id},
            "company": {"company_id": self.company_b.id},
            "reference": {"reference_prefix": "X"},
            "invoice": {"invoice_ids": [1]},
            "charge": {"charge_request_id": other.id},
            "token": {"token_id": 1},
            "validation": {"is_validation": True},
            "flow": {"flow": "token"},
            "amount text": {"amount": "lots"},
            "amount huge": {"amount": 1e300},
            "unpublished provider": {"provider_id": self.p_prueba.id},
            "method": {
                "payment_method_id": self.p_tarjeta.payment_method_ids.id + 100000
            },
            "method of another provider": {
                "payment_method_id": self.p_transfer.payment_method_ids.id
            },
        }
        for name, extra in attacks.items():
            with self.subTest(attack=name):
                response = self.post_pay(charge, self.p_tarjeta, extra=extra, csrf=csrf)
                self.assertEqual(response.status_code, 400, response.text)
        bad_csrf = self.post_pay(charge, self.p_tarjeta, csrf="bad")
        self.assertEqual(bad_csrf.status_code, 400)
        not_json = self.url_open(
            f"/cobro/{charge.sudo().access_key}/pagar",
            data="no json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(not_json.status_code, 400)
        self.assertFalse(charge.sudo().transaction_ids)
        self.assertFalse(other.sudo().transaction_ids)
        # A GET does not start anything.
        response = self.url_open(f"/cobro/{charge.sudo().access_key}/pagar")
        self.assertNotEqual(response.status_code, 200)

    def test_24_partial_payments(self):
        """R43, R45 (test 24): partial payments within the bounds."""
        charge = self.create_charge(
            amount=3000.0,
            description="Mesa (abono)",
            allow_partial=True,
            min_partial_amount=1000.0,
        )
        html = text(self.page(charge.sudo().access_key).text)
        self.assertIn("Monto a pagar", html)
        self.assertIn('value="3000.0"', html)
        response = self.post_pay(charge, self.p_tarjeta, amount=500.0)
        self.assertEqual(response.status_code, 400)
        self.assertIn(
            "El monto debe estar entre RD$ 1,000.00 y RD$ 3,000.00.",
            text(response.json()["error"]["message"]),
        )
        self.pay(charge, amount=1000.0)
        self.assertEqual(charge.state, "partial")
        self.assertEqual(charge.amount_net, 1000.0)
        self.assertEqual(charge.amount_payable, 2000.0)
        response = self.post_pay(charge, self.p_tarjeta, amount=2500.0)
        self.assertIn(
            "entre RD$ 1,000.00 y RD$ 2,000.00.",
            text(response.json()["error"]["message"]),
        )
        html = text(self.page(charge.sudo().access_key).text)
        self.assertIn("Pagado:", html)
        self.assertIn("Pendiente:", html)
        self.pay(charge, amount=2000.0)
        self.assertEqual(charge.state, "paid")
        # A charge without partial payments has no amount field.
        plain = self.create_charge(amount=100.0)
        self.assertNotIn("Monto a pagar", self.page(plain.sudo().access_key).text)

    def test_25_opened(self):
        """R47 (test 25): only a visitor's browser counts as an opening."""
        charge = self.create_charge()
        charge.with_user(self.rosa).action_link_copied()
        self.assertEqual(charge.state, "sent")
        self.seen(charge, "facebookexternalhit/1.1")
        self.seen(charge, "WhatsApp/2.23.20.0")
        self.assertEqual(charge.open_count, 0)
        self.authenticate("rosa.ventas", "rosa.ventas")
        self.seen(charge, "Mozilla/5.0 (X11; Linux x86_64) Firefox/120.0")
        self.assertEqual(charge.open_count, 0)
        self.assertEqual(charge.state, "sent")
        self.logout()
        browser = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0 Safari/537.36"
        response = self.seen(charge, browser)
        self.assertEqual(response.status_code, 204)
        charge.invalidate_recordset()
        self.assertEqual(charge.state, "opened")
        self.assertEqual(charge.open_count, 1)
        self.assertEqual(charge.first_open_date, self.utc("2027-01-04 14:00:00"))
        opened = "El cliente abrió el enlace de pago."
        self.assertEqual(self.bodies(charge).count(f"{opened}"), 1)
        message = charge.message_ids.filtered(lambda m: opened in m.body)
        self.assertEqual(
            message.subtype_id, self.env.ref("payment_charge_request.mt_charge_opened")
        )
        self.seen(charge, browser)
        charge.invalidate_recordset()
        self.assertEqual(charge.open_count, 2)
        self.assertEqual(self.bodies(charge).count(f"{opened}"), 1)
        # Neither the visitor's browser nor address is kept (the link's own
        # host, in base_url and public_url, is the server's).
        values = charge.read()[0]
        for name, value in values.items():
            self.assertNotIn("Chrome", str(value), name)
            if name not in ("base_url", "public_url"):
                self.assertNotIn("127.0.0.1", str(value), name)

    def test_26_payment_in_progress(self):
        """R44, R45 (test 26): a pending payment, then confirmed."""
        charge = self.create_charge()
        tx = self.pay(charge, self.p_transfer, state="pending")
        self.assertIn(charge.state, ("sent", "issued"))
        self.assertTrue(charge.is_in_progress)
        self.assertEqual(charge.amount_in_progress, 5900.0)
        self.assertEqual(charge.amount_payable, 0.0)
        html = self.page(charge.sudo().access_key).text
        self.assertIn(
            "Recibimos su pago y se está confirmando. No hace falta pagar de nuevo.",
            html,
        )
        self.assertNotIn("o_payment_form", html)
        response = self.post_pay(charge, self.p_tarjeta)
        self.assertNotEqual(response.status_code, 200)
        self.assertEqual(len(charge.sudo().transaction_ids), 1)
        self.set_tx_state(tx, "done")
        self.assertEqual(charge.state, "paid")
        self.assertIn(
            "Este cobro está pagado. Gracias.",
            self.page(charge.sudo().access_key).text,
        )

    def test_27_in_progress_line(self):
        """R44: a partly pending payment shows the line above the form."""
        charge = self.create_charge(
            amount=3000.0, allow_partial=True, min_partial_amount=500.0
        )
        self.pay(charge, self.p_transfer, amount=1000.0, state="pending")
        html = text(self.page(charge.sudo().access_key).text)
        self.assertIn("Hay un pago de RD$ 1,000.00 en proceso.", html)
        self.assertIn("o_payment_form", html)

    def test_93_page_language(self):
        """R35 (test 93): the customer's language when installed."""
        self.brisa.lang = "en_US"
        charge = self.create_charge(partner=self.brisa)
        charge.sudo()._write_internal({"is_cancelled": True})
        html = self.page(charge.sudo().access_key).text
        self.assertIn("This charge was cancelled.", html)
        self.brisa.lang = "es_DO"
        html = self.page(charge.sudo().access_key).text
        self.assertIn("Este cobro fue anulado.", html)
