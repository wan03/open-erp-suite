# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import BinanceCommon, fail

CREATE = "/binancepay/openapi/v3/order"
CERTS_NEW = "/binancepay/openapi/certificates-new"
REFUND = "/binancepay/openapi/order/refund"


@tagged("post_install", "-at_install")
class TestSpanish(BinanceCommon):
    """R120: every user-visible string has its Spanish text."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_spanish()
        cls.env.user.lang = "es_DO"
        cls.env = cls.env(context=dict(cls.env.context, lang="es_DO"))
        cls.binance = cls.binance.with_env(cls.env)
        cls.provider = cls.binance

    def test_po_complete(self):
        """R120: every term of the POT has a Spanish translation, none fuzzy."""
        po = PoFileReader(file_path("payment_binance_merchant/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("payment_binance_merchant/i18n/payment_binance_merchant.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_37_messages(self):
        """Test 37 (tests 9, 11, 13 in es_DO): the strings table and Appendix A.6
        in Spanish."""
        self.fake.set(CREATE, fail("400201"))
        tx = self.pay()
        self.assertEqual(
            tx.state_message, "El número de pedido no es válido o ya se usó."
        )
        self.fake.set(CREATE, fail("499999", "Raro"))
        tx = self.pay("S00042-1")
        self.assertEqual(
            tx.state_message, "Binance rechazó el pedido (código 499999): Raro"
        )

        self.fake.set(CREATE, lambda body: self.create_order_answer())
        tx = self.pay("S00042-2")
        self.assertEqual(tx.state_message, "Esperando el pago en Binance.")
        self.env["payment.transaction"]._binance_handle_notification(
            self.webhook_payload(
                tx,
                **{'\\"totalFee\\":19.18699187': '\\"totalFee\\":19.00000000'},
            )
        )
        self.assertEqual(
            tx.state_message,
            "El importe o la moneda que confirmó Binance no coincide: se esperaba "
            "19.18699187 USDT y se recibió 19.00000000 USDT.",
        )

        tx = self.pay("S00042-3")
        self.env["payment.transaction"]._binance_handle_notification(
            self.webhook_payload(tx, "PAY_CLOSED")
        )
        self.assertEqual(tx.state_message, "El pedido se cerró en Binance.")

    def test_37_eligibility(self):
        """Test 37 (test 24 in es_DO): M2 names "Estados Unidos" and 05/01/2026;
        M3 and the refusal are in Spanish."""
        self.company_do.country_id = self.env.ref("base.us")
        self.binance.invalidate_recordset()
        self.assertEqual(
            self.binance.binance_country_warning,
            "El país de su empresa (Estados Unidos) figura en la lista de países "
            "prohibidos de Binance del 05/01/2026. Consulte con Binance antes de "
            "usar este proveedor.",
        )
        action = self.binance.with_context(
            decision_topic="binance_eligibility"
        ).action_open_decision_form()
        wizard = self.env[action["res_model"]].browse(action["res_id"])
        self.assertEqual(wizard.topic_title, "Requisitos de Binance")
        self.assertEqual(
            wizard.line_ids.label,
            "Tenemos una cuenta de comerciante de Binance aprobada y leímos el aviso",
        )
        wizard.line_ids.action_choose()
        self.binance.state = "enabled"
        self.binance.binance_prohibited_list_date = "2027-02-01"
        self.assertEqual(
            self.binance.binance_list_changed_warning,
            "La lista de países prohibidos de Binance cambió. Vuelva a confirmar los "
            "requisitos de Binance.",
        )

    def test_37_connection_messages(self):
        """R5 in Spanish."""
        self.fake.set(CERTS_NEW, fail("400002"))
        message = self.binance.action_binance_test_connection()["params"]["message"]
        self.assertEqual(message, "La firma no es válida: revise la clave secreta.")

    def test_120_labels_and_view(self):
        """R120: field labels, buttons and the M23 notice in Spanish."""
        labels = self.env["payment.provider"].fields_get(
            [
                "binance_api_key",
                "binance_secret_key",
                "binance_trade_prefix",
                "binance_pay_codes",
                "binance_crypto_codes",
            ],
            ["string"],
        )
        self.assertEqual(labels["binance_api_key"]["string"], "Clave de API de Binance")
        self.assertEqual(labels["binance_secret_key"]["string"], "Clave secreta")
        self.assertEqual(labels["binance_trade_prefix"]["string"], "Prefijo de pedidos")
        self.assertEqual(
            labels["binance_pay_codes"]["string"], "Monedas de pago permitidas"
        )
        self.assertEqual(
            labels["binance_crypto_codes"]["string"], "Criptomonedas del pedido"
        )
        arch = self.env["payment.provider"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        for text in (
            "Binance no tiene un entorno de pruebas: los pagos hechos en modo de "
            "prueba son reales.",
            "Probar conexión",
            "Excluir países de la lista",
            "Decisiones",
        ):
            self.assertIn(text, arch)
        arch = self.env["payment.transaction"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        self.assertIn("Consultar en Binance", arch)
        self.assertIn("Cerrar en Binance", arch)
        cron = self.env.ref("payment_binance_merchant.cron_binance_query_pending")
        self.assertEqual(cron.name, "Consultar pedidos pendientes de Binance")
        cron = self.env.ref(
            "payment_binance_merchant.cron_binance_refresh_certificates"
        )
        self.assertEqual(cron.name, "Actualizar certificados de Binance")

    def test_37_refund_messages(self):
        """Test 37 (tests 29 and 30 in es_DO): 400611, 400610, M17, M18, M19 and
        the refund field labels in Spanish."""
        self.quiet()
        tx = self.make_paid_tx()
        self.fake.set(REFUND, fail("400611"))
        child = self.refund(tx, 100.0)
        self.assertEqual(
            child.state_message, "No hay saldo suficiente en Binance para el reembolso."
        )
        self.fake.set(REFUND, fail("400610"))
        child = self.refund(tx, 100.0)
        self.assertEqual(
            child.state_message,
            "El reembolso supera su límite; un administrador debe aprobarlo en "
            "Binance.",
        )
        self.fake.set(REFUND, self.refund_answer("CANCELLED", attempts=1))
        child = self.refund(tx, 100.0)
        self.assertEqual(child.state_message, "Binance no realizó el reembolso.")
        with self.assertRaises(UserError) as caught:
            tx.action_refund(amount_to_refund=100.0)
        self.assertEqual(
            str(caught.exception),
            "En el próximo reembolso de este pedido Binance devolverá todo el saldo "
            "restante, por lo que solo se permite un reembolso total.",
        )
        tx._binance_set_remaining_attempts(0)
        with self.assertRaises(UserError) as caught:
            tx.action_refund(amount_to_refund=100.0)
        self.assertEqual(
            str(caught.exception), "Este pedido ya no admite más reembolsos en Binance."
        )
        labels = self.env["payment.transaction"].fields_get(
            [
                "binance_refund_request_id",
                "binance_refund_id",
                "binance_refunded_total",
                "binance_remaining_attempts",
            ],
            ["string"],
        )
        self.assertEqual(
            labels["binance_refund_request_id"]["string"], "Id. de reembolso enviado"
        )
        self.assertEqual(
            labels["binance_refund_id"]["string"], "Id. de reembolso en Binance"
        )
        self.assertEqual(
            labels["binance_refunded_total"]["string"], "Total reembolsado en Binance"
        )
        self.assertEqual(
            labels["binance_remaining_attempts"]["string"], "Reembolsos restantes"
        )
