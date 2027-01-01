# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The signer page (I3): consent (tests 15-17), one-time code (tests 18-26),
identity line (R101), refusing from the page (R61) and state pages (test 53)."""

import hashlib
import hmac
import logging
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import freeze_time, tagged
from odoo.tests.common import Opener
from odoo.tools import SQL, mute_logger

from .common import CODES, SEND_AT, UA, sha256
from .test_flow import FlowCommon, mails_to

NOT_YET = "Debe aceptar el texto de consentimiento antes de firmar."
WRONG = "El código no es correcto o ya venció."
VERIFY_FIRST = "Verifique el código antes de firmar."


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        try:
            self.lines.append(record.getMessage())
        except Exception:  # noqa: BLE001 - a broken record is not our concern
            self.lines.append(str(record.msg))


class SignerPageCommon(FlowCommon):
    def run_job(self, at):
        with freeze_time(at), self.mock_mail_gateway():
            self.env["sign.oca.request"]._cron_sign_workflow()
            self.env["mail.mail"].sudo().process_email_queue()
            return list(self._mails)

    def route(self, signer, name, token=None, **params):
        url = f"/sign_oca_workflow/{name}/{signer.id}/{token or signer.access_token}"
        response = self.rpc(url, **params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["result"]

    def info(self, signer):
        response = self.rpc(self.page_url(signer, route="info"))
        self.assertEqual(response.status_code, 200)
        return response.json()["result"]

    def open_page(self, signer):
        response = self.get(self.page_url(signer))
        self.assertEqual(response.status_code, 200)
        return response

    def accept(self, signer):
        return self.route(signer, "consent")

    def send_code(self, signer):
        return self.route(signer, "code/send")

    def verify(self, signer, code):
        return self.route(signer, "code/verify", code=code)

    def sign_by_route(self, signer):
        response = self.rpc(
            self.page_url(signer, route="sign"), items=self.items_for(signer)
        )
        self.assertEqual(response.status_code, 200)
        return response.json()["result"]

    def otps(self, signer):
        return (
            self.env["sign.oca.otp"]
            .sudo()
            .search([("signer_id", "=", signer.id)], order="id")
        )

    def hmac_of(self, otp, code):
        secret = self.env["ir.config_parameter"].sudo().get_param("database.secret")
        return hmac.new(
            secret.encode(), f"{otp.id}:{code}".encode(), hashlib.sha256
        ).hexdigest()


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestConsentPage(SignerPageCommon):
    def test_15_consent_shown_and_kept(self):
        """R31-R34, R101 (test 15): the page shows the rendered text and the
        identity line; accepting keeps exactly what was shown."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.open_page(p1)
        info = self.info(p1)
        workflow = info["workflow"]
        html = workflow["consent"]["html"]
        self.assertIn(
            "Firmas de Prueba SRL le pide firmar «Contrato de servicios» "
            "(FIRMA-2027-00001)",
            html,
        )
        self.assertIn(
            "al menos 10 años desde que se complete o cierre la solicitud", html
        )
        self.assertIn("la dirección IP y el navegador desde los que actúa", html)
        self.assertEqual(
            workflow["identity"],
            "Esta solicitud es para Cliente Ficticio SRL (c*****e@example.com). Si "
            "usted no es esa persona, no continúe y avise a Firmas de Prueba SRL.",
        )
        self.assertEqual(
            workflow["consent"]["checkbox_label"], "He leído este texto y lo acepto"
        )
        self.assertFalse(workflow["consent"]["accepted"])
        result = self.accept(p1)
        self.assertTrue(result.get("ok"), result)
        acceptance = p1.consent_acceptance_ids
        self.assertEqual(len(acceptance), 1)
        self.assertEqual(acceptance.text_id.version, 1)
        self.assertEqual(acceptance.rendered_html, html)
        self.assertEqual(acceptance.rendered_sha256, sha256(html.encode()))
        self.assertEqual(acceptance.ip, "127.0.0.1")
        self.assertEqual(acceptance.user_agent, UA)
        self.assertEqual(acceptance.doc_sha256, self.h0)
        self.assertEqual(acceptance.checkbox_label, "He leído este texto y lo acepto")
        event = self.events(q1, "consent_accepted")
        self.assertEqual(len(event), 1)
        data = self.event_data(event)
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["rendered_sha256"], acceptance.rendered_sha256)
        self.assertEqual(data["body_sha256"], acceptance.text_id.body_sha256)
        # Accepting twice does nothing more.
        self.accept(p1)
        self.assertEqual(len(p1.consent_acceptance_ids), 1)
        self.assertEqual(len(self.events(q1, "consent_accepted")), 1)
        self.assertTrue(self.info(p1)["workflow"]["consent"]["accepted"])

    def test_16_text_fixed_at_first_opening(self):
        """R31 (test 16): a version activated after the signer opened the page does
        not change what they accept."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.open_page(p1)
        v1 = p1.consent_text_id
        self.assertEqual(v1.version, 1)
        action = v1.with_user(self.u2).action_new_version()
        v2 = self.env["sign.oca.consent.text"].browse(action["res_id"])
        v2.with_user(self.u2).write({"body": "<p>Versión dos {empresa}</p>"})
        v2.with_user(self.u2).action_activate()
        self.assertNotIn("Versión dos", self.info(p1)["workflow"]["consent"]["html"])
        self.accept(p1)
        self.assertEqual(p1.consent_acceptance_ids.text_id, v1)

    def test_16b_text_kept_as_first_shown(self):
        """R31, R34 (answer 6 of #275): the text is kept as it was first shown to
        the signer; a later change of what its placeholders say (here the
        company's name and e-mail) changes neither the page nor what the
        acceptance records."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.open_page(p1)
        first = self.info(p1)["workflow"]["consent"]["html"]
        self.assertIn("Firmas de Prueba SRL le pide firmar", first)
        self.company.write(
            {"name": "Empresa Renombrada SRL", "email": "nueva@example.com"}
        )
        again = self.info(p1)["workflow"]["consent"]["html"]
        self.assertEqual(again, first)
        self.assertTrue(self.accept(p1).get("ok"))
        acceptance = p1.consent_acceptance_ids
        self.assertEqual(acceptance.rendered_html, first)
        self.assertNotIn("Empresa Renombrada SRL", acceptance.rendered_html)
        self.assertEqual(acceptance.rendered_sha256, sha256(first.encode()))
        data = self.event_data(self.events(q1, "consent_accepted"))
        self.assertEqual(data["rendered_sha256"], sha256(first.encode()))
        self.assertEqual(p1.consent_shown_html, first)
        self.assertEqual(p1.consent_shown_sha256, sha256(first.encode()))
        self.assertEqual(p1.consent_shown_on, fields.Datetime.now())
        # Only the module's own code writes what was shown.
        with self.assertRaises(UserError):
            p1.with_user(self.u1).write({"consent_shown_html": "<p>Otro</p>"})

    def test_17_consent_required_to_sign(self):
        """R35 (test 17): with the code verified but no consent, signing is
        refused."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.open_page(p1)
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(p1)
        self.assertTrue(self.verify(p1, CODES[0]).get("ok"))
        result = self.sign_by_route(p1)
        self.assertEqual(result, {"error": NOT_YET})
        self.assertFalse(p1.signed_on)

    def test_r61_refuse_from_the_page(self):
        """R38, R61: refusing from the page needs the code when the signer has one."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.open_page(p1)
        self.accept(p1)
        result = self.route(p1, "refuse", reason="Los montos no coinciden")
        self.assertEqual(result, {"error": VERIFY_FIRST})
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(p1)
        self.verify(p1, CODES[0])
        result = self.route(p1, "refuse", reason="Los montos no coinciden")
        self.assertEqual(
            result,
            {
                "ok": True,
                "message": "Rechazó la firma. Avisamos a Firmas de Prueba SRL.",
            },
        )
        self.assertEqual(q1.state, "4_refused")


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestCodes(SignerPageCommon):
    def setUp(self):
        super().setUp()
        self.q1 = self.make_q1()
        self.send(self.q1)
        self.s1 = self.signer(self.q1, self.p1)
        self.open_page(self.s1)
        self.accept(self.s1)

    def test_18_send_code(self):
        """R39-R42 (test 18): the e-mail with the code, the masked destination, the
        HMAC and the event."""
        with self.patch_codes(), self.mock_mail_gateway(mail_unlink_sent=True):
            result = self.send_code(self.s1)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(result["message"].endswith("a c*****e@example.com."))
        to_p1 = mails_to(self._mails, "cliente@example.com")
        self.assertEqual(len(to_p1), 1)
        self.assertEqual(
            to_p1[0]["subject"], "Su código para firmar Contrato de servicios"
        )
        self.assertIn("Su código de verificación es: 482913", to_p1[0]["body"])
        self.assertIn("Vence en 10 minutos.", to_p1[0]["body"])
        otp = self.otps(self.s1)
        self.assertEqual(len(otp), 1)
        self.assertEqual(otp.state, "active")
        self.assertEqual(otp.channel, "email")
        self.assertEqual(otp.destination_masked, "c*****e@example.com")
        self.assertEqual(otp.expires_on, fields.Datetime.now() + timedelta(minutes=10))
        self.assertEqual(otp.code_hmac, self.hmac_of(otp, "482913"))
        event = self.events(self.q1, "otp_sent")
        self.assertEqual(
            self.event_data(event),
            {
                "channel": "email",
                "destination": "c*****e@example.com",
                "otp_id": otp.id,
            },
        )

    def test_19_verify_bound_to_the_session(self):
        """R43, R44 (test 19): verifying binds the code to this browser."""
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
        result = self.verify(self.s1, "482913")
        self.assertEqual(result.get("ok"), True, result)
        otp = self.otps(self.s1)
        self.assertEqual(otp.state, "used")
        self.assertEqual(
            self.s1.otp_verified_until, fields.Datetime.now() + timedelta(minutes=60)
        )
        self.assertEqual(len(self.events(self.q1, "otp_verified")), 1)
        self.opener = Opener(self)
        self.assertEqual(self.sign_by_route(self.s1), {"error": VERIFY_FIRST})
        self.assertFalse(self.s1.signed_on)

    def test_19b_signs_in_the_verified_session(self):
        """R51: consent and code in this browser: the signature is accepted."""
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
        self.verify(self.s1, "482913")
        result = self.sign_by_route(self.s1)
        self.assertNotIn("error", result or {})
        self.assertTrue(self.s1.signed_on)

    def test_20_attempts_and_waiting(self):
        """R43, R45 (test 20): five wrong entries lock the code; a new code only
        after 60 seconds; the signer's failures carry over."""
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
            first = self.otps(self.s1)
            for number in range(5):
                result = self.verify(self.s1, "000000")
                expected = (
                    "Demasiados intentos. Pida un código nuevo."
                    if number == 4
                    else WRONG
                )
                self.assertEqual(result, {"error": expected})
            self.assertEqual(len(self.events(self.q1, "otp_failed")), 5)
            self.assertEqual(first.state, "locked")
            self.assertIn("error", self.verify(self.s1, "482913"))
            self.assertEqual(self.s1.otp_failures, 6)
            with freeze_time("2027-03-01 13:00:30"):
                result = self.send_code(self.s1)
            self.assertEqual(
                result, {"error": "Espere 30 segundos para pedir otro código."}
            )
            with freeze_time("2027-03-01 13:01:00"):
                result = self.send_code(self.s1)
                self.assertTrue(result.get("ok"), result)
                second = self.otps(self.s1) - first
                self.assertEqual(second.code_hmac, self.hmac_of(second, "105577"))
                self.assertEqual(second.state, "active")
                # R39 supersedes only the active code; the spec's test 20 says the
                # old one becomes `superseded`, but it was `locked` (question 1).
                self.assertEqual(first.state, "locked")
        self.assertEqual(self.s1.otp_failures, 6)

    def test_20b_new_code_supersedes_the_active_one(self):
        """R39: a new code makes the earlier active one unusable."""
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
            with freeze_time("2027-03-01 13:01:00"):
                self.send_code(self.s1)
                first, second = self.otps(self.s1)
                self.assertEqual(first.state, "superseded")
                self.assertEqual(self.verify(self.s1, "482913"), {"error": WRONG})
                self.assertTrue(self.verify(self.s1, "105577").get("ok"))

    def test_21_codes_per_hour(self):
        """R45 (test 21): at most five codes in any 60 minutes."""
        with self.patch_codes(), self.mock_mail_gateway():
            for minute in range(5):
                with freeze_time(f"2027-03-01 13:0{minute}:00"):
                    self.assertTrue(self.send_code(self.s1).get("ok"))
            with freeze_time("2027-03-01 13:05:00"):
                result = self.send_code(self.s1)
            self.assertEqual(
                result,
                {
                    "error": "Ha pedido demasiados códigos. Inténtelo de nuevo a las "
                    "10:00."
                },
            )
            with freeze_time("2027-03-01 14:00:00"):
                self.assertTrue(self.send_code(self.s1).get("ok"))

    def test_22_blocked_and_unblocked(self):
        """R45 (test 22): fifteen wrong entries block the verification until the
        responsible unblocks it."""
        blocked = (
            "Por seguridad, la verificación quedó bloqueada. Firmas de Prueba SRL le "
            "contactará."
        )
        with self.patch_codes(), self.mock_mail_gateway():
            for number in range(3):
                with freeze_time(f"2027-03-01 13:0{number * 2}:00"):
                    self.send_code(self.s1)
                    for _attempt in range(5):
                        result = self.verify(self.s1, "000000")
            self.assertEqual(result, {"error": blocked})
            self.assertTrue(self.s1.otp_blocked)
            self.assertEqual(len(self.events(self.q1, "otp_blocked")), 1)
            activity = self.q1.activity_ids.filtered(lambda a: a.user_id == self.u1)
            self.assertIn("Código de firma bloqueado", activity.mapped("summary"))
            with freeze_time("2027-03-01 13:10:00"):
                self.assertEqual(self.send_code(self.s1), {"error": blocked})
                self.assertEqual(self.verify(self.s1, "000000"), {"error": blocked})
                self.s1.with_user(self.u1).action_sign_workflow_unblock()
                self.assertEqual(len(self.events(self.q1, "otp_unblocked")), 1)
                self.assertEqual(self.s1.otp_failures, 0)
                self.assertFalse(self.s1.otp_blocked)
                self.assertTrue(self.send_code(self.s1).get("ok"))

    def test_22b_success_resets_the_failures(self):
        """R45 (test 22): four wrong entries then the right code: back to 0."""
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
        for _attempt in range(4):
            self.verify(self.s1, "000000")
        self.assertEqual(self.s1.otp_failures, 4)
        self.assertTrue(self.verify(self.s1, "482913").get("ok"))
        self.assertEqual(self.s1.otp_failures, 0)

    def test_23_expired_code(self):
        """R43, R45 (test 23): a code entered after 10 minutes is refused like a
        wrong one."""
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
        with freeze_time("2027-03-01 13:10:01"):
            self.assertEqual(self.verify(self.s1, "482913"), {"error": WRONG})
        self.assertNotEqual(self.otps(self.s1).state, "used")

    def test_24_code_never_stored(self):
        """R39 (test 24): the codes appear nowhere but in the e-mail to the
        signer: not in any table of the sign models or of mail, not in the log."""
        # The log is captured at the server's configured levels. SQL query
        # logging (DEBUG on odoo.sql_db) prints every parameter, e-mail bodies
        # included, and is not a log a production server keeps.
        capture = _Capture()
        root = logging.getLogger()
        root.addHandler(capture)
        try:
            with self.patch_codes(), self.mock_mail_gateway(mail_unlink_sent=True):
                self.send_code(self.s1)
                self.verify(self.s1, "000000")
                self.verify(self.s1, "482913")
                with freeze_time("2027-03-01 13:01:00"):
                    self.send_code(self.s1)
                with freeze_time("2027-03-01 13:02:00"):
                    self.send_code(self.s1)
                self.env["mail.mail"].sudo().process_email_queue()
        finally:
            root.removeHandler(capture)
        self.env.flush_all()
        tables = ["mail_message", "mail_mail", "mail_notification"]
        self.env.cr.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name LIKE 'sign_oca%%'"
        )
        tables += [row[0] for row in self.env.cr.fetchall()]
        for table in tables:
            self.env.cr.execute(SQL("SELECT * FROM %s", SQL.identifier(table)))
            dump = repr(self.env.cr.fetchall())
            for code in CODES[:3]:
                self.assertNotIn(code, dump, f"{code} in {table}")
        log = "\n".join(capture.lines)
        for code in CODES[:3]:
            self.assertNotIn(code, log)

    def test_25_delivery_failure(self):
        """R47 (test 25): the mail server fails: the code is `failed`, the event
        is written, the page says so, and the e-mail is not kept."""

        server = self.env.registry["ir.mail_server"]
        with (
            self.patch_codes(),
            mute_logger("odoo.addons.mail.models.mail_mail"),
            self.mock_mail_gateway(),
            patch.object(
                server,
                "send_email",
                side_effect=ConnectionRefusedError("servidor de prueba caído"),
            ),
        ):
            result = self.send_code(self.s1)
        self.assertEqual(
            result,
            {
                "error": "No pudimos enviar el código. Inténtelo de nuevo en unos "
                "minutos o avise a Firmas de Prueba SRL."
            },
        )
        otp = self.otps(self.s1)
        self.assertEqual(otp.state, "failed")
        self.assertTrue(otp.failure_reason)
        event = self.events(self.q1, "otp_delivery_failed")
        self.assertEqual(len(event), 1)
        self.assertNotIn("482913", event.data)
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT count(*) FROM mail_message WHERE body::text LIKE %s", ["%482913%"]
        )
        self.assertEqual(self.env.cr.fetchone()[0], 0)

    def test_25b_failed_code_starts_no_wait(self):
        """R45, R47 (#311): a code that was not delivered does not start the
        60-second wait, so the signer can ask again at once; it still counts for
        the limit of five codes an hour."""
        server = self.env.registry["ir.mail_server"]

        def failing():
            return patch.object(
                server,
                "send_email",
                side_effect=ConnectionRefusedError("servidor de prueba caído"),
            )

        with (
            self.patch_codes(),
            mute_logger("odoo.addons.mail.models.mail_mail"),
            self.mock_mail_gateway(),
        ):
            # A delivered code, then a failed one a minute later: the failure
            # does not make the signer wait for the next one.
            self.assertTrue(self.send_code(self.s1).get("ok"))
            with freeze_time("2027-03-01 13:01:00"), failing():
                self.assertIn("error", self.send_code(self.s1))
            with freeze_time("2027-03-01 13:01:05"):
                result = self.send_code(self.s1)
            self.assertTrue(result.get("ok"), result)
            # A delivered code still makes the signer wait.
            with freeze_time("2027-03-01 13:01:20"):
                result = self.send_code(self.s1)
            self.assertEqual(
                result, {"error": "Espere 45 segundos para pedir otro código."}
            )
            # Two more failures, one second apart: five codes in the hour.
            for second in ("2027-03-01 13:02:10", "2027-03-01 13:02:11"):
                with freeze_time(second), failing():
                    self.assertIn("error", self.send_code(self.s1))
            with freeze_time("2027-03-01 13:02:12"):
                result = self.send_code(self.s1)
        self.assertEqual(
            result,
            {"error": "Ha pedido demasiados códigos. Inténtelo de nuevo a las 10:00."},
        )
        states = self.otps(self.s1).mapped("state")
        self.assertEqual((len(states), states.count("failed")), (5, 3))

    def test_26_default_channel(self):
        """R37 (test 26): the partner of an internal user of the company signs
        without a code by default; others get the company's default (e-mail)."""
        request = self.make_q2(signer_ids=[])
        Signer = self.env["sign.oca.request.signer"]
        internal_signer = Signer.create(
            {
                "request_id": request.id,
                "partner_id": self.p2.id,
                "role_id": self.role_empresa.id,
            }
        )
        external = Signer.create(
            {
                "request_id": request.id,
                "partner_id": self.p1.id,
                "role_id": self.role_cliente.id,
            }
        )
        self.assertEqual(internal_signer.otp_channel, "none")
        self.assertEqual(external.otp_channel, "email")

    def test_r48_code_digest_hidden(self):
        """R48: nobody reads `code_hmac` through the ORM, not even an
        administrator; the signer shows the masked destination instead."""
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
        otp = self.otps(self.s1)
        with self.assertRaises(AccessError):
            otp.with_user(self.u2).read(["code_hmac"])
        values = self.s1.with_user(self.u1).read(
            ["otp_channel", "otp_destination_masked", "otp_verified_on", "otp_blocked"]
        )[0]
        self.assertEqual(values["otp_destination_masked"], "c*****e@example.com")

    def test_r37_channel_change_recorded(self):
        """R37: after sending, a change of channel is an event, and it is refused
        once the signer verified a code."""
        p2 = self.signer(self.q1, self.p2)
        p2.with_user(self.u1).otp_channel = "email"
        event = self.events(self.q1, "otp_channel_changed")
        self.assertEqual(self.event_data(event), {"old": "none", "new": "email"})
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
        self.verify(self.s1, "482913")
        with self.assertRaises(UserError):
            self.s1.with_user(self.u1).otp_channel = "none"

    def test_r46_job_expires_codes(self):
        """R46: the hourly job marks codes past their expiry and deletes old
        ones that are not active."""
        with self.patch_codes(), self.mock_mail_gateway():
            self.send_code(self.s1)
        otp = self.otps(self.s1)
        self.run_job("2027-03-01 14:00:00")
        self.assertEqual(otp.state, "expired")
        self.run_job("2027-04-01 14:00:00")
        self.assertFalse(otp.exists())
        self.assertTrue(self.events(self.q1, "otp_sent"))


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestStatePages(SignerPageCommon):
    def test_53_state_pages(self):
        """R103 (test 53): what a valid link shows in each state."""
        q2 = self.make_q2()
        self.send(q2)
        p1, p3 = self.signer(q2, self.p1), self.signer(q2, self.p3)
        p2 = self.signer(q2, self.p2)
        self.assertIn(
            "Todavía no es su turno. Le avisaremos por correo cuando le toque firmar.",
            self.open_page(p2).text,
        )
        self.sign_by_method(p1)
        self.assertIn(
            "Ya firmó. Le enviaremos el documento firmado cuando firmen todos.",
            self.open_page(p1).text,
        )
        self.refuse_by_method(p3, "No estoy de acuerdo")
        self.assertIn(
            "Esta solicitud fue rechazada y quedó cerrada.", self.open_page(p1).text
        )
        q1 = self.make_q1()
        self.send(q1)
        q1.with_user(self.u1).cancel(reason="Error en el anexo")
        self.assertIn(
            "Esta solicitud fue cancelada por Firmas de Prueba SRL.",
            self.open_page(self.signer(q1, self.p1)).text,
        )
        q1b = self.make_q1()
        self.send(q1b)
        with freeze_time("2027-03-11 05:00:00"):
            text = self.open_page(self.signer(q1b, self.p1)).text
        self.assertIn("Esta solicitud venció el 10/03/2027.", text)

    def refuse_by_method(self, signer, reason):
        prepared = self.prepare_signer(signer)
        return self.acting(prepared).action_sign_workflow_refuse(reason)
