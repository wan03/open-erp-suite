# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Legal and tax choices (spec section 8; acceptance tests 47-51)."""

from freezegun import freeze_time

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW

from .common import CHOSEN_AT, BTCPaySetupCommon, BTCPaySetupHttpCommon

MISSING_ALL = (
    "Antes de activar los pagos con cripto, elija una opción en: Identificación "
    "del cliente en pagos con cripto, Aviso sobre criptomonedas, Base de los "
    "reembolsos de pagos aceptados, Comisión de red cobrada al cliente."
)
DEFAULT_NOTICE = (
    "Las criptomonedas no son moneda de curso legal en la República Dominicana y "
    "no están respaldadas por el Banco Central. Su valor puede cambiar. Al pagar "
    "con ellas acepta ese riesgo."
)
_LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.addons.payment.models.payment_transaction",
    "odoo.http",
)
BANNER = "Modo de prueba: faltan decisiones de configuración"
# The identification message with its link to the customer's account. With a
# website installed, links of portal pages carry the language of the page
# (/es/my/account).
MY_ACCOUNT_LINK = (
    r'o_btcpay_identification"[^>]*>\s*<span>[^<]*</span>\s*'
    r'<a\s+href="(/[A-Za-z_@-]+)?/my/account"'
)
ID_NEEDED = (
    "Para pagos con cripto de más de RD$ 2,000.00 necesitamos su nombre completo "
    "y su cédula o RNC."
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestPolicyChoices(BTCPaySetupCommon):
    def test_47_gate_without_choices(self):
        """Test 47 (R77): without choices B1 cannot be enabled; the message
        lists the four missing choices in their fixed order."""
        with self.assertRaises(UserError) as caught:
            self.es(self.b1).state = "enabled"
        self.assertEqual(str(caught.exception), MISSING_ALL)

    def test_47b_gate_partial_choices_and_test_mode(self):
        """R77: test mode is allowed without choices; one missing choice still
        blocks going live, and only that one is named."""
        self.es(self.b1).state = "test"
        with freeze_time(CHOSEN_AT):
            self.choose("crypto_identification", "none")
            self.choose("crypto_notice", "show")
            self.choose("refund_basis", "crypto_amount")
        with self.assertRaises(UserError) as caught:
            self.es(self.b1).state = "enabled"
        self.assertEqual(
            str(caught.exception),
            "Antes de activar los pagos con cripto, elija una opción en: Comisión "
            "de red cobrada al cliente.",
        )
        self.choose("network_fee", "never")
        self.es(self.b1).state = "enabled"
        self.assertEqual(self.b1.state, "enabled")

    def test_47c_choices_are_per_company(self):
        """R76, R77: the choices of another company do not let B1 go live."""
        company = self.setup_other_company(name="Otra Empresa")["company"]
        self.admin.company_ids += company
        for policy, option in (
            ("crypto_identification", "none"),
            ("crypto_notice", "show"),
            ("refund_basis", "document_amount"),
            ("network_fee", "btcpay"),
        ):
            self.choose(policy, option, company=company)
        self.assertEqual(self.Choice._missing_policies(company), [])
        self.assertEqual(len(self.Choice._missing_policies(self.c1)), 4)
        with self.assertRaises(UserError):
            self.es(self.b1).state = "enabled"

    def test_50_refund_basis_sets_variant(self):
        """Test 50 (R73): document_amount gives the variant Fiat and the field
        is read-only on the form; a new choice crypto_amount gives RateThen."""
        self.with_choices(refund="document_amount")
        self.assertEqual(self.b1.btcpay_refund_variant, "Fiat")
        form = Form(self.b1.with_user(self.admin))
        with self.assertRaises(AssertionError):
            form.btcpay_refund_variant = "RateThen"
        self.choose("refund_basis", "crypto_amount")
        self.assertEqual(self.b1.btcpay_refund_variant, "RateThen")
        with self.assertRaises(UserError):
            self.b1.with_user(self.admin).btcpay_refund_variant = "Fiat"

    def test_51_history(self):
        """Test 51 (R76, R68): two successive notice choices are two rows; the
        latest is the current one; both keep admin and their time; B1's change
        log has two rows for the notice."""
        with freeze_time("2026-12-01 11:00:00"):
            first = self.choose("crypto_notice", "show")
        with freeze_time("2026-12-01 11:30:00"):
            second = self.choose("crypto_notice", "hide")
        rows = self.Choice.search(
            [("company_id", "=", self.c1.id), ("policy", "=", "crypto_notice")]
        )
        self.assertEqual(rows, second | first)
        self.assertEqual(rows[0], second, "the current choice is listed first")
        self.assertTrue(second.is_current)
        self.assertFalse(first.is_current)
        self.assertEqual((first | second).user_id, self.admin)
        self.assertEqual(
            first.chosen_at, fields.Datetime.to_datetime("2026-12-01 11:00:00")
        )
        self.assertEqual(
            second.chosen_at, fields.Datetime.to_datetime("2026-12-01 11:30:00")
        )
        self.assertEqual(self.b1.btcpay_crypto_notice, "hide")
        field = self.env["ir.model.fields"]._get(
            "payment.provider", "btcpay_crypto_notice"
        )
        audit = self.env["payment.btcpay.audit"].search(
            [("provider_id", "=", self.b1.id), ("field_id", "=", field.id)]
        )
        self.assertEqual(len(audit), 2)
        self.assertEqual(audit.user_id, self.admin)
        self.assertEqual(self.es(audit[0]).field_label, "Aviso sobre criptomonedas")
        self.assertEqual(audit[0].new_value, "No mostrar el aviso")
        self.assertEqual(audit[0].old_value, "Mostrar el aviso debajo de las monedas")

    def test_76_rows_are_kept(self):
        """R76: a choice keeps its option, author and sources; it cannot be
        changed or deleted, only followed by a new one. The sources shown at
        that moment are stored."""
        choice = self.choose("network_fee", "never")
        self.assertIn("358-05", choice.sources)
        self.assertIn("BTCPay", choice.sources)
        with self.assertRaises(UserError):
            choice.with_user(self.admin).option = "btcpay"
        with self.assertRaises(UserError):
            choice.with_user(self.admin).unlink()
        choice.with_user(self.admin).note = "Revisado con el contador"
        self.assertEqual(choice.note, "Revisado con el contador")

    def test_76b_option_must_fit(self):
        """R71, R76: an option of another decision, or a threshold without
        amount, is refused."""
        with self.assertRaises(ValidationError):
            self.choose("network_fee", "show")
        with self.assertRaises(ValidationError):
            self.choose("crypto_identification", "threshold", 0.0)

    def test_78_wizard_starts_empty(self):
        """R78: the choice form starts with no option selected and shows the
        options in a fixed order with their sources; saving it adds a row."""
        Wizard = self.env["payment.btcpay.policy.choice.wizard"].with_user(self.admin)
        form = Form(Wizard.with_context(lang="es_DO"))
        form.policy = "crypto_identification"
        self.assertFalse(form.option_identification)
        html = str(form.sources_html)
        none_at = html.index("No pedir datos adicionales")
        threshold_at = html.index("Pedir nombre completo y cédula o RNC")
        self.assertLess(none_at, threshold_at)
        self.assertIn("Ley 155-17", html)
        self.assertIn("GAFILAT", html)
        self.assertIn("no son asesoría legal", html)
        # R75: the built-in rules are shown with the choice, as texts.
        rules = str(form.rules_html)
        self.assertIn("no añade recargo ni da descuento", rules)
        self.assertIn("conservan sus impuestos, su moneda y su e-CF", rules)
        form.option_identification = "threshold"
        form.threshold_amount = 2000.0
        wizard = form.save()
        wizard.action_confirm()
        current = self.Choice._current_choices(self.c1)["crypto_identification"]
        self.assertEqual(current.option, "threshold")
        self.assertEqual(current.threshold_amount, 2000.0)
        self.assertEqual(current.user_id, self.admin)
        self.assertIn("Ley 155-17", current.sources)

    def test_78b_wizard_needs_an_option(self):
        """R78: nothing is chosen silently."""
        wizard = (
            self.env["payment.btcpay.policy.choice.wizard"]
            .with_user(self.admin)
            .create({"policy": "network_fee"})
        )
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertFalse(self.Choice._current_choices(self.c1))

    def test_71_transaction_refused(self):
        """R71 with R17: a crypto payment above the amount for a customer
        without a tax id is refused when it is created."""
        self.with_choices(identification="threshold", amount=2000.0)
        f5 = self._post_invoice(self.p2, 2000.0, taxes=self.itbis)
        values = {
            "provider_id": self.b1.id,
            "payment_method_id": self.coin_btc.id,
            "partner_id": self.p2.id,
            "amount": f5.amount_total,
            "currency_id": self.dop.id,
            "invoice_ids": [Command.set(f5.ids)],
        }
        with self.assertRaises(ValidationError):
            self.env["payment.transaction"].create(dict(values, reference="ID-P2"))
        tx = self.env["payment.transaction"].create(
            dict(values, partner_id=self.p1.id, reference="ID-P1")
        )
        self.assertTrue(tx)

    def test_99_coin_warnings(self):
        """Test 73 (R99): with Monero linked the coins tab warns about the
        shared wallet; with a USDT coin linked, about the address list."""
        provider = self.es(self.b1)
        self.assertEqual(
            provider.btcpay_monero_warning,
            "Monero usa una sola billetera para todo el servidor BTCPay. Use un "
            "servidor propio, no uno compartido con otros negocios.",
        )
        self.assertEqual(
            provider.btcpay_usdt_warning,
            "Cada pago abierto reserva una dirección de su lista en BTCPay. Cargue "
            "tantas direcciones como pagos simultáneos espere.",
        )
        arch = self.env["payment.provider"].get_view(
            self.env.ref("payment.payment_provider_form").id
        )["arch"]
        self.assertIn('name="btcpay_monero_warning"', arch)
        self.b1.payment_method_ids = [Command.unlink(self.coin_xmr.id)]
        self.b1.invalidate_recordset()
        self.assertFalse(self.b1.btcpay_monero_warning)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestPolicyPaymentForm(BTCPaySetupHttpCommon):
    def test_47_test_mode_banner(self):
        """Test 47 (R78): in test mode without choices F1's form shows the
        banner, and the notice (shown until a choice says otherwise)."""
        page = self.page(self.f1)
        self.assertIn(BANNER, page)
        self.assertIn(DEFAULT_NOTICE, page)
        self.with_choices()
        self.assertNotIn(BANNER, self.page(self.f1))

    def test_48_identification(self):
        """Test 48 (R71): above DOP 2,000.00 the coins are offered to P1 (who
        has a tax id), not to P2, who sees why and a link to their account;
        F3 (DOP 500.00) offers the coins to P2."""
        self.with_choices(identification="threshold", amount=2000.0)
        self.assertTrue(self.offered_coins(self.f1))
        self.assertNotIn(ID_NEEDED, self.page(self.f1))
        f5 = self._post_invoice(self.p2, 2000.0, taxes=self.itbis)
        page = self.page(f5, login="u2")
        self.assertIn(ID_NEEDED, page)
        self.assertRegex(page, MY_ACCOUNT_LINK)
        self.assertIn("Puede completarlos en Mi cuenta.", page)
        self.assertNotIn(f'data-provider-id="{self.b1.id}"', page)
        self.assertTrue(self.offered_coins(self.f3, login="u2"))
        self.assertNotIn(ID_NEEDED, self.page(self.f3, login="u2"))

    def test_48b_identification_visitor(self):
        """R71: a visitor paying P2's invoice with its link sees the message
        without a link."""
        self.with_choices(identification="threshold", amount=2000.0)
        f5 = self._post_invoice(self.p2, 2000.0, taxes=self.itbis)
        page = self.page(f5, login=None)
        self.assertIn("o_btcpay_identification", page)
        self.assertNotRegex(page, MY_ACCOUNT_LINK)

    def test_49_notice(self):
        """Test 49 (R72): notice `show` puts the default text on F1's form;
        `hide` removes it; the text is the provider's own when set."""
        self.with_choices(notice="show")
        self.assertIn(DEFAULT_NOTICE, self.page(self.f1))
        self.b1.with_context(
            lang="es_DO"
        ).btcpay_notice_text = "Aviso propio de prueba."
        page = self.page(self.f1)
        self.assertIn("Aviso propio de prueba.", page)
        self.assertNotIn(DEFAULT_NOTICE, page)
        self.choose("crypto_notice", "hide")
        page = self.page(self.f1)
        self.assertNotIn("Aviso propio de prueba.", page)
        self.assertNotIn(DEFAULT_NOTICE, page)

    @mute_logger(*_LOGGERS)
    def test_71_checkout_refused(self):
        """R71 with R9: a choice made after the transaction was created
        refuses its checkout before any call to BTCPay."""
        f5 = self._post_invoice(self.p2, 2000.0, taxes=self.itbis)
        values = self.create_tx(f5, self.coin_btc, login="u2")
        self.with_choices(identification="threshold", amount=2000.0)
        calls = len(self.fake.calls)
        response = self.checkout(values)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(self.fake.calls_to("POST", "/invoices"))
        self.assertEqual(len(self.fake.calls), calls)
