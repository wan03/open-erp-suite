# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section K of specs/payment_charge_request.md, sharing (R97-R99):
acceptance test 66, and each refusal of the WhatsApp module's own rules
(service window, consent, approved templates; specs/mail_gateway_whatsapp_document.md
R12, R21, R32-R34)."""

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import html2plaintext

from odoo.addons.payment_charge_request.tests.common import text

from .common import JUAN_DIGITS, ChargeWhatsAppCommon

SENT_NOTE = "Cobro {ref} enviado por WhatsApp."


@tagged("post_install", "-at_install")
class TestWhatsAppShare(ChargeWhatsAppCommon):
    def _charge(self, **values):
        return self.create_charge(**values)

    def _juan_notes(self):
        return [
            body for body in self.bodies(self.juan) if "enviado por WhatsApp" in body
        ]

    # ------------------------------------------------------------------ R97

    def test_66_button_needs_agent_and_gateway(self):
        """R97 (test 66): the button shows for WhatsApp agents when a gateway of
        the charge's company, or of no company, exists; without any gateway it
        is absent."""
        charge = self._charge()
        self.assertTrue(charge.with_user(self.marta).whatsapp_charge_available)
        # Rosa is no WhatsApp agent.
        self.assertFalse(charge.with_user(self.rosa).whatsapp_charge_available)
        with self.assertRaises(AccessError):
            charge.with_user(self.rosa).action_send_whatsapp()
        # A gateway of another company does not count.
        self.gateway.company_id = self.company_b
        charge.invalidate_recordset()
        self.assertFalse(charge.with_user(self.marta).whatsapp_charge_available)
        # A gateway without company does.
        self.gateway.company_id = False
        charge.invalidate_recordset()
        self.assertTrue(charge.with_user(self.marta).whatsapp_charge_available)
        # Without any gateway the button is absent, and the action refuses.
        self.env["mail.gateway"].sudo().search(
            [("gateway_type", "=", "whatsapp")]
        ).unlink()
        charge.invalidate_recordset()
        self.assertFalse(charge.with_user(self.marta).whatsapp_charge_available)
        with self.assertRaises(UserError):
            charge.with_user(self.marta).action_send_whatsapp()

    def test_66_button_on_form_and_share_step(self):
        """R97, Screens: "Enviar por WhatsApp" on the charge form and on the
        "Compartir" step of the wizard."""
        # The button is for WhatsApp agents (`groups`): Marta sees it, Rosa not.
        for model in (
            "payment.charge.request",
            "payment.charge.request.wizard",
        ):
            arch = (
                self.env[model]
                .with_user(self.marta)
                .get_views([(False, "form")])["views"]["form"]["arch"]
            )
            self.assertIn('name="action_send_whatsapp"', arch, model)
            self.assertIn("Enviar por WhatsApp", arch, model)
            arch = (
                self.env[model]
                .with_user(self.rosa)
                .get_views([(False, "form")])["views"]["form"]["arch"]
            )
            self.assertNotIn('name="action_send_whatsapp"', arch, model)
        self.set_policy("manual")
        wizard = self.wizard(self.juan, self.marta)
        wizard.write({"amount": 5900.0, "description": "Juego de sillas (anticipo)"})
        wizard.action_preview()
        wizard.action_create_link()
        self.assertTrue(wizard.whatsapp_charge_available)
        action = wizard.action_send_whatsapp()
        self.assertEqual(action["res_model"], "whatsapp.composer")
        self.assertEqual(
            action["context"]["default_res_model"], "payment.charge.request"
        )
        self.assertEqual(action["context"]["default_res_id"], wizard.charge_id.id)

    # ------------------------------------------------------------------ R98, R99

    def test_66_window_open_free_text(self):
        """R97, R98, R99 (test 66): with the window open the text is prefilled
        in the customer's language; once Meta returns a message id the charge
        is shared by WhatsApp and the source gets a note; the customer's reply
        lands on the charge (WA R42)."""
        charge = self._charge()
        self.incoming("2027-01-04 13:00:00")
        composer = self.open_composer(charge)
        self.assertEqual(composer.partner_id, self.juan)
        self.assertEqual(composer.phone, f"+{JUAN_DIGITS}")
        self.assertTrue(composer.window_open)
        self.assertFalse(composer.is_required_template)
        expected = (
            "Hola Juan Pérez, le enviamos el enlace para pagar Juego de sillas "
            f"(anticipo) por RD$ 5,900.00: {charge.public_url}"
        )
        self.assertEqual(text(composer.body), expected)
        self.assertTrue(charge.public_url.endswith(f"/cobro/{charge.access_key}"))
        composer.action_send_whatsapp()
        self.env.invalidate_all()
        bodies = self.meta.bodies()
        self.assertEqual(len(bodies), 1)
        self.assertEqual(bodies[0]["to"], f"+{JUAN_DIGITS}")
        self.assertEqual(bodies[0]["type"], "text")
        # The WhatsApp module turns the link into a footnote as well ("[1]"),
        # which is its own behaviour for any link in free text; the text sent
        # starts with the prefilled one.
        self.assertTrue(text(bodies[0]["text"]["body"]).startswith(expected))
        message = self.whatsapp_messages(charge)
        self.assertEqual(len(message), 1)
        notification = self.gateway_notification(message)
        self.assertEqual(notification.notification_status, "sent")
        self.assertEqual(notification.gateway_message_id, "wamid.OUT1")
        # R99, R20, R50.
        self.assertEqual(charge.state, "sent")
        self.assertEqual(charge.shared_date, self.utc("2027-01-04 14:00:00"))
        self.assertEqual(charge.share_channel_ids.mapped("code"), ["whatsapp"])
        self.assertEqual(self._juan_notes(), [SENT_NOTE.format(ref=charge.name)])
        # The note is written once per message (WA writes both notifications
        # and later statuses).
        self.assertEqual(len(self._juan_notes()), 1)
        # WA R41, R42: the reply lands on the charge.
        self.incoming(
            "2027-01-04 14:00:00", text="Gracias, pago hoy", wamid="wamid.IN2"
        )
        self.assertIn("Gracias, pago hoy", "\n".join(self.bodies(charge)))

    def test_98_customer_language(self):
        """R98: the text is in the customer's language (an English customer
        gets the English text)."""
        self.env["res.lang"]._activate_lang("en_US")
        self.juan.lang = "en_US"
        charge = self._charge()
        self.incoming("2027-01-04 13:00:00")
        composer = self.open_composer(charge)
        self.assertTrue(text(composer.body).startswith("Hello Juan Pérez,"))
        self.assertIn(charge.public_url, composer.body)

    def test_66_window_closed_template(self):
        """R98 (test 66): with the window closed a template is needed and the
        text is not prefilled; the approved template renders {{4}} as the
        link and is sent with the charge's values."""
        charge = self._charge()
        composer = self.open_composer(charge)
        self.assertFalse(composer.window_open)
        self.assertTrue(composer.is_required_template)
        self.assertFalse(composer.body)
        # WA R21: free text is refused while the window is closed.
        composer.body = "Hola"
        self.assertTrue(composer.block_reason)
        with self.assertNoCall(), self.assertRaises(UserError):
            composer.action_send_whatsapp()
        self.assertFalse(charge.share_channel_ids)
        # WA R12: the approved templates of the charge model are offered.
        self.assertIn(self.link_template, composer.available_template_ids)
        self.assertIn(self.reminder_template, composer.available_template_ids)
        composer.template_id = self.link_template
        composer.onchange_template_id()
        self.assertEqual(
            text(composer.body),
            "Hola Juan Pérez, puede pagar Juego de sillas (anticipo) por "
            f"RD$ 5,900.00 aquí: {charge.public_url}",
        )
        self.assertFalse(composer.block_reason)
        composer.action_send_whatsapp()
        self.env.invalidate_all()
        body = self.meta.bodies()[-1]
        self.assertEqual(body["type"], "template")
        self.assertEqual(body["template"]["name"], "charge_link")
        parameters = [
            text(p["text"]) for p in body["template"]["components"][0]["parameters"]
        ]
        self.assertEqual(
            parameters,
            [
                "Juan Pérez",
                "Juego de sillas (anticipo)",
                "RD$ 5,900.00",
                charge.public_url,
            ],
        )
        self.assertEqual(charge.share_channel_ids.mapped("code"), ["whatsapp"])
        self.assertEqual(self._juan_notes(), [SENT_NOTE.format(ref=charge.name)])

    # ------------------------------------------------------------------ refusals

    def _composer_with_template(self, charge, template=None):
        composer = self.open_composer(charge)
        composer.template_id = template or self.link_template
        composer.onchange_template_id()
        return composer

    def _assert_refused(self, composer, charge):
        self.assertTrue(composer.block_reason)
        with self.assertNoCall(), self.assertRaises(UserError):
            composer.action_send_whatsapp()
        self.env.invalidate_all()
        self.assertFalse(charge.share_channel_ids)
        self.assertEqual(charge.state, "issued")
        self.assertFalse(self._juan_notes())

    def test_97_refused_opt_out(self):
        """R97 (WA R32, R34): a customer who opted out gets no template."""
        self.consent_juan.state = "opt_out"
        charge = self._charge()
        self._assert_refused(self._composer_with_template(charge), charge)

    def test_97_refused_no_consent(self):
        """R97 (WA R32, R34): without consent no template is sent (policy
        "every template needs an opt-in")."""
        self.consent_juan.unlink()
        charge = self._charge()
        self._assert_refused(self._composer_with_template(charge), charge)

    def test_97_refused_template_not_approved(self):
        """R97 (WA R12): a template that is not approved is not offered, and
        a template of another model neither."""
        self.link_template.state = "paused"
        charge = self._charge()
        composer = self.open_composer(charge)
        self.assertNotIn(self.link_template, composer.available_template_ids)
        partner_template = self._charge_template(
            "Contacto", "Hola {{1}}", "300000000000109", ["name"]
        )
        partner_template.model_id = self.env["ir.model"]._get_id("res.partner")
        composer.invalidate_recordset()
        self.assertNotIn(partner_template, composer.available_template_ids)

    def test_97_refused_no_number(self):
        """R97 (WA R11): a customer without a valid number cannot be written
        to."""
        self.juan.phone = False
        charge = self._charge()
        composer = self._composer_with_template(charge)
        self.assertFalse(composer.phone)
        self._assert_refused(composer, charge)

    def test_99_meta_refusal_not_shared(self):
        """R99: a message that Meta refuses (notification in exception, no
        message id) does not mark the charge shared."""
        charge = self._charge()
        composer = self._composer_with_template(charge)
        self.meta.queue_error(131026, "Message undeliverable")
        composer.action_send_whatsapp()
        self.env.invalidate_all()
        notification = self.gateway_notification(self.whatsapp_messages(charge))
        self.assertEqual(notification.notification_status, "exception")
        self.assertFalse(charge.share_channel_ids)
        self.assertEqual(charge.state, "issued")
        self.assertFalse(self._juan_notes())

    def test_99_shared_keeps_other_channels(self):
        """R20, R99: WhatsApp adds its channel to those already used and keeps
        the first share time."""
        charge = self._charge()
        charge.with_user(self.rosa).action_link_copied()
        self.move_to("2027-01-05 14:00:00")
        composer = self._composer_with_template(charge)
        composer.action_send_whatsapp()
        self.env.invalidate_all()
        self.assertEqual(
            sorted(charge.share_channel_ids.mapped("code")), ["link", "whatsapp"]
        )
        self.assertEqual(charge.shared_date, self.utc("2027-01-04 14:00:00"))

    def test_98_templates_on_charges(self):
        """R98: templates on charges may use the charge's fields, the payment
        link and the formatted amount; they render on a charge whose optional
        fields are empty."""
        charge = self._charge(expiry_date=False)
        self.assertFalse(charge.expiry_date)
        template = self._charge_template(
            "Vence",
            "Hola {{1}}, su enlace {{2}} vence {{3}} ({{4}})",
            "300000000000110",
            ["partner_id.name", "public_url", "expiry_display", "invoice_id.name"],
        )
        body = template.with_context(default_res_id=charge.id).render_body_message()
        self.assertIn(charge.public_url, body)
        self.assertTrue(body.startswith("Hola Juan Pérez, su enlace"))

    def test_98_demo_template(self):
        """R98: the demo data's template is a draft in Spanish, bound to the
        customer's name, the concept, the formatted amount and the link."""
        from odoo.tools import convert_file

        convert_file(
            self.env(su=True),
            "payment_charge_request_whatsapp",
            "demo/mail_whatsapp_template_demo.xml",
            {},
            mode="init",
            noupdate=False,
        )
        template = self.env.ref(
            "payment_charge_request_whatsapp.mail_whatsapp_template_demo_charge"
        )
        self.assertEqual(template.state, "draft")
        self.assertEqual(template.language, "es")
        self.assertEqual(template.model, "payment.charge.request")
        self.assertEqual(
            template.body, "Hola {{1}}, puede pagar {{2}} por {{3}} aquí: {{4}}"
        )
        self.assertEqual(
            template._body_variables().mapped("field_name"),
            ["partner_id.name", "description", "amount_display", "public_url"],
        )
        charge = self._charge()
        body = template.with_context(
            default_res_id=charge.id, lang="es_DO"
        ).render_body_message()
        self.assertEqual(
            text(html2plaintext(body)),
            "Hola Juan Pérez, puede pagar Juego de sillas (anticipo) por "
            f"RD$ 5,900.00 aquí: {charge.public_url}",
        )
