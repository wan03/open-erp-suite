# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The WhatsApp bridge (specs/sign_oca_workflow.md section N): acceptance tests
71 to 75, and R133, R135, R138 and the delivery status shown to the signer and
to the responsible."""

import json
import logging
import re

import requests

from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged
from odoo.tools import SQL, mute_logger

from odoo.addons.sign_oca_workflow.tests.common import CODES, SEND_AT
from odoo.addons.sign_oca_workflow.tests.test_flow import mails_to

from .common import FAILED, MASKED_PHONE, PHONE_NUMBER_ID, WhatsAppSignCommon, answer

REFUSED = "No se puede enviar el código a Cliente Ficticio SRL por WhatsApp: "
UNDELIVERABLE = [
    {
        "code": 131026,
        "title": "Message undeliverable",
        "message": "Message undeliverable",
        "error_data": {"details": "Message undeliverable"},
    }
]


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        try:
            self.lines.append(record.getMessage())
        except Exception:  # noqa: BLE001 - a broken record is not our concern
            self.lines.append(str(record.msg))


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestAvailability(WhatsAppSignCommon):
    def test_r133_channel(self):
        """R133: the channel «Por WhatsApp» is offered on signers, codes and the
        company default."""
        for model, field in (
            ("sign.oca.request.signer", "otp_channel"),
            ("sign.oca.otp", "channel"),
            ("res.company", "sign_workflow_otp_channel"),
        ):
            env = self.es(self.env[model]).env
            labels = dict(env[model]._fields[field]._description_selection(env))
            self.assertEqual(labels.get("whatsapp"), "Por WhatsApp", model)

    def test_71_sends_with_whatsapp(self):
        """R134, R136, R50 (test 71): with G1, an approved authentication
        template and P1's opt-in, Q1 is sent."""
        q1 = self.make_wa_q1()
        with self.assertNoCall():
            self.send(q1)
        self.assertEqual(q1.state, "0_sent")
        self.assertEqual(self.signer(q1, self.p1).otp_channel, "whatsapp")

    def test_71_template_not_approved(self):
        """R136, R50 (test 71): a pending template stops the sending, and the
        message names the template and its state."""
        self.wa_template.state = "pending"
        q1 = self.make_wa_q1()
        with self.assertRaises(UserError) as error:
            # The web client sends the user's language in the context.
            self.send(self.es(q1))
        message = str(error.exception)
        self.assertTrue(message.startswith(REFUSED), message)
        self.assertIn("codigo_firma", message)
        self.assertIn("Pendiente", message)
        self.assertEqual(q1.state, "1_draft")

    def test_r50_channel_name(self):
        """R50, R133 (#311): sentences name the channel «WhatsApp»; its label
        stays «Por WhatsApp»."""
        signer = self.es(self.signer(self.make_wa_q1(), self.p1))
        self.assertEqual(signer._sign_workflow_channel_name(), "WhatsApp")
        self.assertEqual(signer._sign_workflow_channel_label(), "Por WhatsApp")

    def test_71_opted_out(self):
        """R136, R50 (test 71): P1 opted out: the WhatsApp module's reason is
        shown as is."""
        self.consent.state = "opt_out"
        q1 = self.make_wa_q1()
        with self.assertRaises(UserError) as error:
            # The web client sends the user's language in the context.
            self.send(self.es(q1))
        message = str(error.exception)
        self.assertTrue(message.startswith(REFUSED), message)
        self.assertIn(
            "Esta persona se dio de baja de los mensajes de WhatsApp de Firmas de "
            "Prueba SRL",
            message,
        )

    def test_r136_other_reasons(self):
        """R136: no account, no template, a template that is not for
        authentication, no phone and a phone that cannot be read are refused
        with their reason."""
        signer = self.signer(self.make_wa_q1(), self.p1)

        def reason():
            signer.invalidate_recordset()
            return self.es(signer)._sign_workflow_channel_unavailable()

        self.assertFalse(reason())
        self.wa_template.category = "utility"
        self.assertIn("no es de autenticación", reason())
        self.wa_template.category = "authentication"
        self.company.sign_workflow_whatsapp_template_id = False
        self.assertIn("plantilla", reason())
        self.company.sign_workflow_whatsapp_gateway_id = False
        self.assertIn("cuenta de WhatsApp", reason())
        self.company.write(
            {
                "sign_workflow_whatsapp_gateway_id": self.g1.id,
                "sign_workflow_whatsapp_template_id": self.wa_template.id,
            }
        )
        self.p1.phone = False
        self.assertEqual(reason(), "el contacto no tiene teléfono")
        self.p1.phone = "12"
        self.assertIn("no es válido", reason())

    def test_r135_destination(self):
        """R135, R42: the contact's phone in E.164, with the contact's country or
        else the company's; shown masked."""
        signer = self.signer(self.make_wa_q1(), self.p1)
        self.assertEqual(signer._sign_workflow_destination_whatsapp(), "+18095550101")
        self.assertEqual(signer.otp_destination_masked, MASKED_PHONE)
        self.p1.write({"phone": "809-555-0101", "country_id": False})
        signer.invalidate_recordset()
        self.assertEqual(signer._sign_workflow_destination_whatsapp(), "+18095550101")

    def test_q2_company_default(self):
        """Q2: with the bridge, the company may make WhatsApp the default code
        channel of external signers; internal ones still get none (R37)."""
        self.company.sign_workflow_otp_channel = "whatsapp"
        q1 = self.make_q1()
        signer_vals = {"request_id": q1.id, "role_id": self.role_cliente.id}
        external = self.env["sign.oca.request.signer"].create(
            dict(signer_vals, partner_id=self.p3.id)
        )
        internal = self.env["sign.oca.request.signer"].create(
            dict(signer_vals, partner_id=self.p2.id)
        )
        self.assertEqual(external.otp_channel, "whatsapp")
        self.assertEqual(internal.otp_channel, "none")


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestWhatsAppCode(WhatsAppSignCommon):
    def setUp(self):
        super().setUp()
        self.q1 = self.make_wa_q1()
        self.send(self.q1)
        self.s1 = self.signer(self.q1, self.p1)
        self.open_page(self.s1)
        self.accept(self.s1)

    def counts(self):
        self.env.flush_all()
        counts = {}
        for table in ("mail_message", "mail_notification", "discuss_channel"):
            self.env.cr.execute(SQL("SELECT count(*) FROM %s", SQL.identifier(table)))
            counts[table] = self.env.cr.fetchone()[0]
        return counts

    def test_72_one_message_to_meta(self):
        """R137, R138, R39 (test 72): exactly one POST with the JSON of R137, the
        code twice; nothing posted in Odoo; the wamid kept on the code."""
        before = self.counts()
        self.meta.queue.append(answer("wamid.OTP1"))
        with self.patch_codes():
            result = self.send_code(self.s1)
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(
            result["message"],
            f"Le enviamos un código de 6 dígitos a {MASKED_PHONE}.",
        )
        calls = self.meta.message_calls()
        self.assertEqual(len(calls), 1)
        self.assertTrue(
            calls[0]["url"].endswith(f"/{PHONE_NUMBER_ID}/messages"), calls[0]["url"]
        )
        self.assertEqual(
            calls[0]["json"],
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": "+18095550101",
                "type": "template",
                "template": {
                    "name": "codigo_firma",
                    "language": {"code": "es"},
                    "components": [
                        {
                            "type": "body",
                            "parameters": [{"type": "text", "text": "482913"}],
                        },
                        {
                            "type": "button",
                            "sub_type": "url",
                            "index": "0",
                            "parameters": [{"type": "text", "text": "482913"}],
                        },
                    ],
                },
            },
        )
        self.assertEqual(self.counts(), before)
        otp = self.otps(self.s1)
        self.assertEqual(len(otp), 1)
        self.assertEqual(otp.channel, "whatsapp")
        self.assertEqual(otp.state, "active")
        self.assertEqual(otp.provider_message_id, "wamid.OTP1")
        self.assertEqual(otp.delivery_status, "sent")
        self.assertEqual(otp.destination_masked, MASKED_PHONE)
        self.assertEqual(otp.code_hmac, self.hmac_of(otp, "482913"))
        event = self.events(self.q1, "otp_sent")
        self.assertEqual(
            self.event_data(event),
            {"channel": "whatsapp", "destination": MASKED_PHONE, "otp_id": otp.id},
        )
        # A code that was sent is not shown as arrived (issue #294).
        whatsapp = result["whatsapp"]
        self.assertEqual(whatsapp["status"], "sent")
        self.assertEqual(
            whatsapp["status_text"],
            "El mensaje salió hacia WhatsApp. WhatsApp todavía no confirma que llegó.",
        )
        self.assertFalse(whatsapp["failed"])
        self.assertFalse(whatsapp["final"])

    def test_72_code_verified(self):
        """R43 with R133: the code received by WhatsApp is verified like any
        other."""
        with self.patch_codes():
            self.send_code(self.s1)
        result = self.verify(self.s1, "482913")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(len(self.events(self.q1, "otp_verified")), 1)
        self.assertEqual(self.otps(self.s1).state, "used")

    def test_73_meta_refuses(self):
        """R139, R47 (test 73): error 131026: the code is `failed`, the page says
        so, the event has Meta's code and no code."""
        self.meta.queue_error(131026, "Message undeliverable", "Message undeliverable")
        with self.patch_codes():
            result = self.send_code(self.s1)
        self.assertEqual(result["error"], FAILED)
        self.assertTrue(result["whatsapp"]["failed"])
        otp = self.otps(self.s1)
        self.assertEqual(otp.state, "failed")
        self.assertEqual(otp.delivery_status, "failed")
        self.assertIn("131026", otp.failure_reason)
        event = self.events(self.q1, "otp_delivery_failed")
        self.assertEqual(len(event), 1)
        data = self.event_data(event)
        self.assertEqual(data["error_code"], 131026)
        self.assertEqual(data["channel"], "whatsapp")
        self.assertIn("Message undeliverable", data["reason"])
        self.assertNotIn("482913", event.data)
        self.assertFalse(self.events(self.q1, "otp_sent"))

    def test_73_connection_error(self):
        """R139, R47: Meta cannot be reached: handled the same way, without an
        error code."""
        self.meta.queue_exception(requests.exceptions.ConnectTimeout("sin red"))
        with self.patch_codes():
            result = self.send_code(self.s1)
        self.assertEqual(result["error"], FAILED)
        self.assertEqual(self.otps(self.s1).state, "failed")
        data = self.event_data(self.events(self.q1, "otp_delivery_failed"))
        self.assertNotIn("error_code", data)
        self.assertNotIn("482913", json.dumps(data))

    def test_74_failed_status(self):
        """R140 (test 74): a signed `failed` status for wamid.OTP1: the code is
        `failed` and an `otp_delivery_failed` event has Meta's code."""
        self.meta.queue.append(answer("wamid.OTP1"))
        with self.patch_codes():
            self.send_code(self.s1)
        self.post_status("wamid.OTP1", "failed", UNDELIVERABLE)
        otp = self.otps(self.s1)
        self.assertEqual(otp.state, "failed")
        self.assertEqual(otp.delivery_status, "failed")
        event = self.events(self.q1, "otp_delivery_failed")
        self.assertEqual(len(event), 1)
        data = self.event_data(event)
        self.assertEqual(data["error_code"], 131026)
        self.assertEqual(data["otp_id"], otp.id)
        self.assertEqual(event.actor, "system")
        self.assertNotIn("482913", event.data)
        # The page learns it on its next status check, and tells the signer.
        status = self.route(self.s1, "code/status")["whatsapp"]
        self.assertTrue(status["failed"])
        self.assertTrue(status["final"])
        self.assertEqual(status["error"], FAILED)
        self.assertEqual(status["status_text"], "WhatsApp no pudo entregar el mensaje.")
        # The same status again writes nothing more.
        self.post_status("wamid.OTP1", "failed", UNDELIVERABLE)
        self.assertEqual(len(self.events(self.q1, "otp_delivery_failed")), 1)

    def test_r140_webhook_event_without_client_data(self):
        """R78, R140 (#311): the event written from Meta's webhook leaves the
        address and the browser empty: they are Meta's, not the signer's. The
        signer's own events keep theirs."""
        self.meta.queue.append(answer("wamid.OTP1"))
        with self.patch_codes():
            self.send_code(self.s1)
        sent = self.events(self.q1, "otp_sent")
        self.assertTrue(sent.ip)
        self.assertTrue(sent.user_agent)
        self.post_status("wamid.OTP1", "failed", UNDELIVERABLE)
        event = self.events(self.q1, "otp_delivery_failed")
        self.assertEqual(len(event), 1)
        self.assertEqual((event.ip, event.user_agent), ("", ""))
        self.assertEqual(event.actor, "system")

    def test_r45_failed_status_starts_no_wait(self):
        """R45, R140 (#311): once Meta reports that the code was not delivered,
        the signer can ask for another at once; the failed code still counts for
        the limit of five an hour."""
        self.meta.queue.append(answer("wamid.OTP1"))
        with self.patch_codes():
            self.send_code(self.s1)
            with freeze_time("2027-03-01 13:00:05"):
                early = self.send_code(self.s1)
            self.assertEqual(
                early["error"], "Espere 55 segundos para pedir otro código."
            )
            self.post_status("wamid.OTP1", "failed", UNDELIVERABLE)
            self.meta.queue.append(answer("wamid.OTP2"))
            with freeze_time("2027-03-01 13:00:10"):
                result = self.send_code(self.s1)
        self.assertTrue(result.get("ok"), result)
        first, second = self.otps(self.s1)
        self.assertEqual(first.state, "failed")
        self.assertEqual(second.provider_message_id, "wamid.OTP2")

    def test_74_delivered_and_read(self):
        """R140 (test 74): `delivered` and `read` set the delivery status, with
        no event; a status never goes back; the page and the request form show
        it."""
        self.meta.queue.append(answer("wamid.OTP1"))
        with self.patch_codes():
            self.send_code(self.s1)
        events = len(self.events(self.q1))
        self.post_status("wamid.OTP1", "delivered")
        otp = self.otps(self.s1)
        self.assertEqual(otp.delivery_status, "delivered")
        self.assertEqual(otp.state, "active")
        self.assertEqual(len(self.events(self.q1)), events)
        status = self.route(self.s1, "code/status")["whatsapp"]
        self.assertEqual(
            status["status_text"],
            "WhatsApp informa que el mensaje llegó a su teléfono.",
        )
        self.assertFalse(status["failed"])
        self.assertEqual(self.s1.otp_delivery_status, "delivered")
        self.post_status("wamid.OTP1", "read")
        self.assertEqual(otp.delivery_status, "read")
        self.assertEqual(
            self.route(self.s1, "code/status")["whatsapp"]["status_text"],
            "WhatsApp informa que el mensaje fue leído.",
        )
        self.post_status("wamid.OTP1", "delivered")
        self.assertEqual(otp.delivery_status, "read")
        self.assertEqual(len(self.events(self.q1)), events)

    def test_74_other_wamids(self):
        """R140: a status for a message that is not a code is left to the
        WhatsApp module, and changes no code."""
        self.meta.queue.append(answer("wamid.OTP1"))
        with self.patch_codes():
            self.send_code(self.s1)
        self.post_status("wamid.OTRO", "failed", UNDELIVERABLE)
        otp = self.otps(self.s1)
        self.assertEqual((otp.state, otp.delivery_status), ("active", "sent"))
        self.assertFalse(self.events(self.q1, "otp_delivery_failed"))

    def test_75_fallback_on(self):
        """R141 (test 75): after test 73, «Enviar el código por correo» sends
        105577 by e-mail and writes `otp_channel_changed` by the signer."""
        self.company.sign_workflow_whatsapp_email_fallback = True
        self.meta.queue_error(131026, "Message undeliverable", "Message undeliverable")
        with self.patch_codes():
            result = self.send_code(self.s1)
            self.assertTrue(result["whatsapp"]["fallback"])
            self.assertEqual(
                result["whatsapp"]["fallback_label"], "Enviar el código por correo"
            )
            info = self.info(self.s1)["workflow"]["code"]["whatsapp"]
            self.assertTrue(info["fallback"])
            # The code that failed does not start the waiting time (#311): the
            # signer asks for the e-mail at once.
            with (
                freeze_time("2027-03-01 13:00:10"),
                self.mock_mail_gateway(mail_unlink_sent=True),
            ):
                result = self.route(self.s1, "code/email")
                mails = mails_to(self._mails, "cliente@example.com")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(
            result["message"],
            "Le enviamos un código de 6 dígitos a c*****e@example.com.",
        )
        self.assertFalse(result["whatsapp"])
        self.assertEqual(
            result["code_intro"],
            "Le enviaremos un código de 6 dígitos a c*****e@example.com.",
        )
        self.assertEqual(len(mails), 1)
        self.assertIn("Su código de verificación es: 105577", mails[0]["body"])
        self.s1.invalidate_recordset()
        self.assertEqual(self.s1.otp_channel, "email")
        changed = self.events(self.q1, "otp_channel_changed")
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed.actor, "signer")
        self.assertEqual(self.event_data(changed), {"old": "whatsapp", "new": "email"})
        self.assertEqual(self.otps(self.s1)[-1].channel, "email")
        with freeze_time("2027-03-01 13:02:00"):
            self.assertTrue(self.verify(self.s1, "105577").get("ok"))

    def test_75_fallback_off(self):
        """R141 (test 75): fallback off: no button, the route refuses, and the
        page tells the signer to contact the company."""
        self.meta.queue_error(131026, "Message undeliverable", "Message undeliverable")
        with self.patch_codes():
            result = self.send_code(self.s1)
        self.assertEqual(result["error"], FAILED)
        self.assertFalse(result["whatsapp"]["fallback"])
        self.assertFalse(self.info(self.s1)["workflow"]["code"]["whatsapp"]["fallback"])
        with freeze_time("2027-03-01 13:01:00"):
            refused = self.route(self.s1, "code/email")
        self.assertEqual(refused, {"error": "No se puede enviar el código por correo."})
        self.assertEqual(self.s1.otp_channel, "whatsapp")
        self.assertFalse(self.events(self.q1, "otp_channel_changed"))

    def test_75_fallback_when_whatsapp_unusable(self):
        """R141 with R136: P1 opted out after the sending: no code can go by
        WhatsApp, the page says so and offers e-mail at once."""
        self.company.sign_workflow_whatsapp_email_fallback = True
        self.consent.state = "opt_out"
        with self.assertNoCall():
            result = self.send_code(self.s1)
        self.assertEqual(result["error"], FAILED)
        self.assertTrue(result["whatsapp"]["fallback"])
        with self.patch_codes(), self.mock_mail_gateway(mail_unlink_sent=True):
            result = self.route(self.s1, "code/email")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(self.s1.otp_channel, "email")

    def test_75_no_fallback_once_verified(self):
        """R141 with R37: a signer who already verified a code keeps the
        channel."""
        self.company.sign_workflow_whatsapp_email_fallback = True
        with self.patch_codes():
            self.send_code(self.s1)
        self.verify(self.s1, "482913")
        self.assertFalse(self.info(self.s1)["workflow"]["code"]["whatsapp"]["fallback"])
        refused = self.route(self.s1, "code/email")
        self.assertIn("error", refused)
        self.assertEqual(self.s1.otp_channel, "whatsapp")

    def test_r138_code_never_kept(self):
        """R138, R39 (issue #294): after a code sent, one refused by Meta, a
        failed status and a code by e-mail, no code appears in any table of the
        sign models, of mail, of the gateways and their conversations, nor in
        the log."""
        self.company.sign_workflow_whatsapp_email_fallback = True
        capture = _Capture()
        root = logging.getLogger()
        root.addHandler(capture)
        try:
            with self.patch_codes(), self.mock_mail_gateway(mail_unlink_sent=True):
                self.meta.queue.append(answer("wamid.OTP1"))
                self.send_code(self.s1)
                self.post_status("wamid.OTP1", "failed", UNDELIVERABLE)
                with freeze_time("2027-03-01 13:01:00"):
                    self.meta.queue_error(131026, "Message undeliverable", "105577")
                    self.send_code(self.s1)
                with freeze_time("2027-03-01 13:02:00"):
                    self.route(self.s1, "code/email")
                    self.verify(self.s1, "000000")
                self.env["mail.mail"].sudo().process_email_queue()
        finally:
            root.removeHandler(capture)
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND ("
            "table_name LIKE 'sign_oca%%' OR table_name LIKE 'mail_%%' "
            "OR table_name LIKE 'discuss_%%')"
        )
        tables = [row[0] for row in self.env.cr.fetchall()]
        self.assertIn("mail_notification", tables)
        for table in tables:
            self.env.cr.execute(SQL("SELECT * FROM %s", SQL.identifier(table)))
            dump = repr(self.env.cr.fetchall())
            for code in CODES[:3]:
                # Not inside a longer number, such as a random message id
                found = re.search(rf"(?<!\d){code}(?!\d)", dump)
                self.assertFalse(found, f"{code} in {table}")
        log = "\n".join(capture.lines)
        for code in CODES[:3]:
            self.assertNotIn(code, log)

    def test_r80_phone_in_the_package(self):
        """R80: the evidence package gives the phone of a signer who verified a
        WhatsApp code, and no phone otherwise."""
        self.assertEqual(self.s1._sign_workflow_package_contact(), {})
        with self.patch_codes():
            self.send_code(self.s1)
        self.verify(self.s1, "482913")
        self.assertEqual(
            self.s1._sign_workflow_package_contact(), {"phone": "+18095550101"}
        )
        p2 = self.signer(self.q1, self.p2)
        self.assertEqual(p2._sign_workflow_package_contact(), {})

    def test_r140_closed_request(self):
        """R140: a status that arrives after the request was cancelled updates
        the code, and adds nothing to a closed evidence record."""
        self.meta.queue.append(answer("wamid.OTP1"))
        with self.patch_codes():
            self.send_code(self.s1)
        with self.mock_mail_gateway():
            self.q1.with_user(self.u1).cancel(reason="Ya no hace falta")
        self.assertEqual(self.q1.state, "3_cancel")
        events = len(self.events(self.q1))
        with mute_logger("odoo.addons.mail_gateway_whatsapp_document"):
            self.post_status("wamid.OTP1", "failed", UNDELIVERABLE)
        self.assertEqual(self.otps(self.s1).delivery_status, "failed")
        self.assertEqual(len(self.events(self.q1)), events)
