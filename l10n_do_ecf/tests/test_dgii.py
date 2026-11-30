import base64
from datetime import datetime, timedelta
from unittest.mock import patch

import requests
from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from ..tools import xmldsig, xmltools
from .certificates import make_ca, make_certificate
from .common import EcfCommon
from .fake_dgii import connection_refused

START = "2026-06-15 12:00:00"
RANGES = "TablaRangoSecuenciasAnuladaseNCF/Secuencias"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestDgiiFlows(EcfCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code in ("31", "32", "33", "34", "41", "43", "44", "45", "46", "47"):
            cls.create_range(
                code, 1, 100, None if code in ("32", "34") else "2026-12-31"
            )

    def run_cron(self):
        self.env["l10n_do_ecf.document"]._cron_process()

    def chatter_lines(self, move):
        return [m.body for m in move.message_ids if "→" in (m.body or "")]

    # ------------------------------------------------------------------
    # Acceptance 8: tokens
    # ------------------------------------------------------------------

    def test_r45_r47_token_reuse_and_renewal(self):
        """R45-R47, acceptance 8."""
        with freeze_time(START) as frozen:
            for _i in range(3):
                self.make_invoice(send=True)
            self.assertEqual(self.fake.count("seed"), 1)
            self.assertEqual(self.fake.count("validate"), 1)
            self.assertEqual(self.fake.count("reception"), 3)
            for call in self.fake.calls:
                if call["operation"] not in ("seed", "validate"):
                    self.assertEqual(call["headers"]["Authorization"], "Bearer token-1")
                self.assertTrue(
                    call["url"].startswith("https://ecf.dgii.gov.do/testecf/")
                )
            frozen.tick(timedelta(minutes=56))
            self.make_invoice(send=True)
            self.assertEqual(self.fake.count("validate"), 2)
            last_reception = [
                c for c in self.fake.calls if c["operation"] == "reception"
            ][-1]
            self.assertEqual(
                last_reception["headers"]["Authorization"], "Bearer token-2"
            )
            # One 401: one renewal, one retry.
            self.fake.unauthorized["reception"] = 1
            move = self.make_invoice(send=True)
            self.assertEqual(self.fake.count("validate"), 3)
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            # Two 401: authentication error, no third attempt.
            self.fake.reset()
            self.fake.unauthorized["reception"] = 2
            move = self.make_invoice(send=True)
            self.assertEqual(self.fake.count("reception"), 2)
            self.assertEqual(move.l10n_do_ecf_state, "send_failed")
            self.assertTrue(move.l10n_do_ecf_document_id.needs_review)
            self.assertEqual(move.l10n_do_ecf_document_id.failure_kind, "auth")

    def test_r45_delegation_refused(self):
        """R45, R48: an HTTP 400 on the seed validation shows DGII's text and a
        hint; the token never appears in messages."""
        from ..models.l10n_do_ecf_client import DgiiError
        from .fake_dgii import make_response

        def refuse(request):
            return make_response(request, 400, "Certificado no delegado", "text/plain")

        with freeze_time(START), patch.object(self.fake, "_validate", refuse):
            with self.assertRaisesRegex(DgiiError, "Oficina Virtual") as caught:
                self.env["l10n_do_ecf.client"]._get_token(self.company, "testecf")
            self.assertIn("Certificado no delegado", caught.exception.message)
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "send_failed")
            self.assertIn("Oficina Virtual", move.message_ids[0].body)

    # ------------------------------------------------------------------
    # Acceptance 9-11: verdicts
    # ------------------------------------------------------------------

    def test_r49_r51_r57_accepted_path(self):
        """R49-R51, R57, acceptance 9."""
        with freeze_time(START) as frozen:
            self.fake.reception.append({"trackId": "abc-123"})
            self.fake.status.extend(
                [
                    {"codigo": 3, "estado": "En Proceso"},
                    {"codigo": 1, "estado": "Aceptado"},
                ]
            )
            move = self.make_invoice(send=True)
            document = move.l10n_do_ecf_document_id
            self.assertEqual(move.l10n_do_ecf_state, "sent")
            self.assertEqual(document.track_id, "abc-123")
            filename, data = self.fake.received[0]
            self.assertEqual(filename, "131000001E310000000001.xml")
            self.assertEqual(data, self.signed_xml(move))
            self.run_cron()
            self.assertEqual(self.fake.count("status"), 1, "back-off: not due yet")
            frozen.tick(timedelta(minutes=3))
            self.run_cron()
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            self.assertEqual(len(self.chatter_lines(move)), 2)
            self.assertTrue(document.sequence_used)

    def test_r50_conditional_acceptance(self):
        """R50, acceptance 10."""
        with freeze_time(START):
            self.fake.status.append(
                {
                    "codigo": 4,
                    "estado": "Aceptado Condicional",
                    "mensajes": [{"codigo": 1, "valor": "Observación de prueba"}],
                }
            )
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "accepted_conditional")
            self.assertIn("Observación de prueba", move.l10n_do_ecf_dgii_messages)

    def test_r50_unknown_code_is_error(self):
        """R50: an unknown codigo is an error, never "not found"."""
        with freeze_time(START):
            self.fake.status.append({"codigo": 9})
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "sent")
            self.assertIn("Unexpected", move.l10n_do_ecf_document_id.dgii_messages)

    def test_r53_rejection_without_used_sequence(self):
        """R53, acceptance 11: same e-NCF after correcting a rejected document."""
        with freeze_time(START):
            self.fake.status.append(
                {
                    "codigo": 2,
                    "estado": "Rechazado",
                    "secuenciaUtilizada": False,
                    "mensajes": [{"codigo": 145, "valor": "Error de prueba"}],
                }
            )
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "rejected")
            self.assertIn("Error de prueba", move.l10n_do_ecf_dgii_messages)
            move.button_draft()
            move.invoice_line_ids[0].price_unit = 120.0
            move.action_post()
            self.run_postcommit()
            self.assertEqual(move.name, "E310000000001")
            self.assertEqual(len(move.l10n_do_ecf_document_ids), 2)
            self.assertEqual(move.l10n_do_ecf_state, "accepted")

    def test_r53_rejection_with_used_sequence(self):
        """R53, acceptance 11: a consumed number is never reused."""
        with freeze_time(START):
            self.fake.status.append(
                {"codigo": 2, "estado": "Rechazado", "secuenciaUtilizada": True}
            )
            move = self.make_invoice(send=True)
            first = move.l10n_do_ecf_document_id
            move.button_draft()
            move.action_post()
            self.run_postcommit()
            self.assertEqual(move.name, "E310000000002")
            self.assertEqual(first.encf, "E310000000001")
            self.assertEqual(first.state, "rejected")

    # ------------------------------------------------------------------
    # Issue #11 §3: no DGII call inside the posting transaction
    # ------------------------------------------------------------------

    def test_r21_r95_posting_commits_before_any_dgii_call(self):
        """R21, R95, issue #11 §3: posting makes no network call; the number, the
        signed XML and the document (to_send) are committed first, and the
        document is sent right after the commit."""
        with freeze_time(START):
            move = self.make_invoice(post=False)
            move.action_post()
            self.assertEqual(self.fake.calls, [], "no DGII call while posting")
            document = move.l10n_do_ecf_document_id
            self.assertEqual(document.state, "to_send")
            self.assertTrue(document.xml_attachment_id)
            self.assertEqual(move.name, "E310000000001")
            self.run_postcommit()
            self.assertEqual(self.fake.count("reception"), 1)
            self.assertEqual(move.l10n_do_ecf_state, "accepted")

    def test_r21_failed_post_keeps_next_number(self):
        """R21: when posting fails after the number was taken, nothing is kept:
        the range's next number is unchanged and the move stays a draft."""
        number_range = self.env["l10n_do_ecf.range"].search([("ecf_type", "=", "31")])
        self.assertEqual(number_range.next_number, 1)
        with freeze_time(START):
            move = self.make_invoice(post=False)
            with (
                patch.object(
                    type(self.env["l10n_do_ecf.client"]),
                    "_sign_xml",
                    side_effect=UserError("Firma imposible"),
                ),
                self.assertRaises(UserError),
            ):
                move.action_post()
            self.assertEqual(number_range.next_number, 1)
            self.assertEqual(move.state, "draft")
            self.assertFalse(move.l10n_do_ecf_document_ids)
            move.with_context(l10n_do_ecf_no_send=True).action_post()
            self.assertEqual(move.name, "E310000000001")

    def test_r95_cron_failure_of_one_document_keeps_the_others(self):
        """R95, issue #11 §3: an unexpected error on one document in the cron does
        not undo or stop the others; that document waits for a person and its
        retry asks DGII first (R52)."""
        with freeze_time(START):
            first = self.make_invoice()
            second = self.make_invoice()
            self.fake.errors["reception"].append(RuntimeError("fallo inesperado"))
            with self.assertLogs(
                "odoo.addons.l10n_do_ecf.models.l10n_do_ecf_document", "ERROR"
            ) as logs:
                self.run_cron()
            self.assertIn("E310000000001", logs.output[0])
            self.assertEqual(self.fake.count("reception"), 2)
            self.assertEqual(first.l10n_do_ecf_state, "send_failed")
            self.assertTrue(first.l10n_do_ecf_needs_review)
            self.assertEqual(first.l10n_do_ecf_document_id.failure_kind, "timeout")
            self.assertEqual(second.l10n_do_ecf_state, "sent")
            self.fake.trackids = (200, [{"trackId": "t-1", "estado": "Aceptado"}])
            first.action_l10n_do_ecf_send()
            self.run_postcommit()
            self.assertEqual(self.fake.count("trackids"), 1)
            self.assertEqual(self.fake.count("reception"), 2, "R52: no blind re-send")
            self.assertEqual(first.l10n_do_ecf_document_id.track_id, "t-1")
            self.assertEqual(first.l10n_do_ecf_state, "accepted")

    # ------------------------------------------------------------------
    # Issue #11 §4: only a failure to connect means "never reached DGII"
    # ------------------------------------------------------------------

    def test_r52_http_5xx_looks_up_track_ids(self):
        """R52, issue #11 §4: an HTTP 5xx after the e-CF was posted means the
        outcome is unknown: DGII is asked for TrackIds before any re-send."""
        with freeze_time(START) as frozen:
            self.fake.reception.append((500, "Error interno"))
            self.fake.trackids = (200, [{"trackId": "t-5", "estado": "Aceptado"}])
            move = self.make_invoice(send=True)
            self.assertEqual(self.fake.count("trackids"), 1)
            self.assertEqual(move.l10n_do_ecf_document_id.track_id, "t-5")
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            frozen.tick(timedelta(hours=1))
            self.run_cron()
            self.assertEqual(self.fake.count("reception"), 1)

    def test_r52_error_after_the_request_went_out(self):
        """R52, issue #11 §4: a transport error after connecting (here a broken
        chunked answer) is not "unreachable": the TrackId lookup runs first, and
        only DGII's explicit "not found" allows one re-send after the back-off."""
        with freeze_time(START) as frozen:
            self.fake.errors["reception"].append(
                requests.exceptions.ChunkedEncodingError("Connection broken")
            )
            self.fake.trackids = (
                400,
                {"codigo": 0, "estado": "TrackId no encontrado."},
            )
            move = self.make_invoice(send=True)
            self.assertEqual(self.fake.count("trackids"), 1)
            self.assertEqual(self.fake.count("reception"), 1)
            self.assertFalse(move.l10n_do_ecf_contingency)
            frozen.tick(timedelta(minutes=3))
            self.run_cron()
            self.assertEqual(self.fake.count("reception"), 2)
            self.assertEqual(move.l10n_do_ecf_state, "sent")

    def test_r95_connection_refused_is_unreachable(self):
        """R95, issue #11 §4: a refused connection never reached DGII: the
        document stays to_send, without a TrackId lookup, and is sent later."""
        with freeze_time(START) as frozen:
            self.fake.errors["reception"].append(connection_refused())
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "to_send")
            self.assertEqual(move.l10n_do_ecf_document_id.failure_kind, "unreachable")
            self.assertEqual(self.fake.count("trackids"), 0)
            frozen.tick(timedelta(minutes=2))
            self.run_cron()
            self.assertEqual(self.fake.count("reception"), 2)
            self.assertEqual(move.l10n_do_ecf_state, "sent")

    def test_r52_authentication_failure_is_not_a_send(self):
        """R52, issue #11 §4: when the token cannot be obtained, the e-CF itself
        was not sent, so no TrackId lookup is needed."""
        with freeze_time(START):
            self.fake.errors["seed"].append(
                requests.exceptions.ReadTimeout("Read timed out.")
            )
            move = self.make_invoice(send=True)
            self.assertEqual(self.fake.count("reception"), 0)
            self.assertEqual(self.fake.count("trackids"), 0)
            self.assertEqual(move.l10n_do_ecf_state, "to_send")

    def test_r102_connect_failure_classification(self):
        """Issue #11 §4: only errors raised while opening the connection count
        as a connect failure."""
        from ..models.l10n_do_ecf_client import is_connect_failure

        self.assertTrue(is_connect_failure(connection_refused()))
        self.assertTrue(is_connect_failure(requests.exceptions.ConnectTimeout()))
        for error in (
            requests.exceptions.ReadTimeout("Read timed out."),
            requests.exceptions.ChunkedEncodingError("Connection broken"),
            requests.exceptions.ConnectionError("Connection aborted."),
            requests.exceptions.SSLError("bad record mac"),
        ):
            self.assertFalse(is_connect_failure(error), error)

    # ------------------------------------------------------------------
    # Acceptance 12: timeouts
    # ------------------------------------------------------------------

    def test_r52_timeout_adopts_track_id(self):
        """R52, acceptance 12: after a timeout, DGII's TrackId is adopted."""
        with freeze_time(START):
            self.fake.timeouts["reception"] = 1
            self.fake.trackids = (
                200,
                [
                    {
                        "trackId": "t-9",
                        "estado": "En Proceso",
                        "fechaRecepcion": "15/06/2026",
                    }
                ],
            )
            move = self.make_invoice(send=True)
            self.assertEqual(self.fake.count("reception"), 1)
            self.assertEqual(move.l10n_do_ecf_document_id.track_id, "t-9")
            trackids_call = next(
                c for c in self.fake.calls if c["operation"] == "trackids"
            )
            self.assertEqual(trackids_call["query"]["encf"], ["E310000000001"])
            self.assertEqual(trackids_call["query"]["rncemisor"], ["131000001"])

    def test_r52_timeout_not_found_resends_once(self):
        """R52, acceptance 12: an explicit "not found" allows one re-send."""
        with freeze_time(START) as frozen:
            self.fake.timeouts["reception"] = 1
            self.fake.trackids = (
                400,
                {"codigo": 0, "estado": "TrackId no encontrado."},
            )
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "to_send")
            self.run_cron()
            self.assertEqual(self.fake.count("reception"), 1)
            frozen.tick(timedelta(minutes=3))
            self.run_cron()
            self.assertEqual(self.fake.count("reception"), 2)
            self.assertEqual(move.l10n_do_ecf_state, "sent")

    def test_r52_timeout_other_error_needs_review(self):
        """R52, acceptance 12: any other answer stops for review, no re-send."""
        with freeze_time(START) as frozen:
            self.fake.timeouts["reception"] = 1
            self.fake.trackids = (500, "Internal error")
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "send_failed")
            self.assertTrue(move.l10n_do_ecf_needs_review)
            frozen.tick(timedelta(hours=1))
            self.run_cron()
            self.assertEqual(self.fake.count("reception"), 1)

    def test_r49_error_answer_without_track_id(self):
        """R49: an answer without TrackId is stored; the document is send_failed."""
        with freeze_time(START):
            self.fake.reception.append((400, {"mensajes": ["Estructura invalida"]}))
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "send_failed")
            self.assertIn("Estructura invalida", move.l10n_do_ecf_dgii_messages)
            exchange = move.l10n_do_ecf_document_id.exchange_ids.filtered(
                lambda e: e.operation == "send"
            )
            self.assertIn("Estructura invalida", exchange.body)
            self.assertNotIn("token-", exchange.body or "")

    # ------------------------------------------------------------------
    # Acceptance 13: RFCE
    # ------------------------------------------------------------------

    def test_r58_r61_rfce_under_threshold(self):
        """R58-R61, acceptance 13."""
        with freeze_time(START):
            move = self.make_invoice(
                partner=self.partner_b,
                lines=[
                    {"price_unit": 211864.40, "quantity": 1, "tax_ids": self.tax_18}
                ],
                send=True,
            )
            self.assertEqual(move.amount_total, 249999.99)
            self.assertEqual(move.l10n_do_ecf_type_code, "32")
            self.assertEqual(self.fake.count("rfce"), 1)
            self.assertEqual(self.fake.count("reception"), 0)
            document = move.l10n_do_ecf_document_id
            self.assertTrue(document.is_rfce)
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            filename, rfce = self.fake.received[0]
            self.assertEqual(filename, "131000001E320000000001.xml")
            tree = etree.fromstring(rfce)
            self.assertEqual(tree.tag, "RFCE")
            self.assertEqual(
                tree.findtext("Encabezado/CodigoSeguridadeCF"), document.security_code
            )
            self.assertIsNone(tree.find("Encabezado/Comprador"))
            self.assertEqual(
                tree.findtext("Encabezado/Totales/MontoTotal"), "249999.99"
            )
            self.assertEqual(xmltools.validate(tree, "RFCE"), [])
            self.assertSignatureValid(rfce)
            self.assertEqual(document.delivery_state, "not_applicable")

    def test_r58_full_32_at_threshold(self):
        """R58, acceptance 13: 250,000.00 or more goes in full."""
        with freeze_time(START):
            move = self.make_invoice(
                type_code="32",
                lines=[
                    {"price_unit": 250000.0, "quantity": 1, "tax_ids": self.tax_exempt}
                ],
                send=True,
            )
            self.assertEqual(self.fake.count("reception"), 1)
            self.assertEqual(self.fake.count("rfce"), 0)
            tree = self.xml_tree(move)
            self.assertEqual(
                tree.findtext("Encabezado/Comprador/RNCComprador"), "131000002"
            )
            self.assertFalse(move.l10n_do_ecf_document_id.is_rfce)

    def test_r9_32_at_threshold_needs_buyer(self):
        """R9: a type 32 of 250,000.00 or more needs an identified buyer."""
        with freeze_time(START), self.assertRaisesRegex(UserError, "foreign tax ID"):
            self.make_invoice(
                partner=self.partner_b,
                lines=[
                    {"price_unit": 250000.0, "quantity": 1, "tax_ids": self.tax_exempt}
                ],
            )

    def test_r61_rfce_timeout_queries_before_resend(self):
        """R61: after an RFCE failure the module asks DGII before any re-send."""
        with freeze_time(START) as frozen:
            self.fake.timeouts["rfce"] = 1
            self.fake.rfce_query = (200, {"codigo": 1, "estado": "Aceptado"})
            move = self.make_invoice(partner=self.partner_b, send=True)
            self.assertEqual(self.fake.count("rfce_query"), 1)
            self.assertEqual(self.fake.count("rfce"), 1)
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            query = next(c for c in self.fake.calls if c["operation"] == "rfce_query")
            self.assertEqual(
                query["query"]["Cod_Seguridad_eCF"], [move.l10n_do_ecf_security_code]
            )
            frozen.tick(timedelta(minutes=5))
            self.run_cron()
            self.assertEqual(self.fake.count("rfce"), 1)

    def test_r61_rfce_unknown_resent_after_backoff(self):
        """R61: an RFCE that DGII does not know is sent again after the back-off."""
        with freeze_time(START) as frozen:
            self.fake.timeouts["rfce"] = 1
            move = self.make_invoice(partner=self.partner_b, send=True)
            self.assertEqual(self.fake.count("rfce_query"), 1)
            self.assertEqual(move.l10n_do_ecf_state, "to_send")
            self.run_cron()
            self.assertEqual(self.fake.count("rfce"), 1)
            frozen.tick(timedelta(minutes=3))
            self.run_cron()
            self.assertEqual(self.fake.count("rfce"), 2)
            self.assertEqual(move.l10n_do_ecf_state, "accepted")

    # ------------------------------------------------------------------
    # Acceptance 17: delivery to electronic buyers
    # ------------------------------------------------------------------

    def _list_buyer(self, rnc="131000002"):
        # R70a: the buyer's certificate carries its RNC and is issued under the
        # test CA, which is on the list of trusted roots.
        self.trusted_root = self.trust_ca()
        key, cert = self.make_buyer_certificate(serial_number=rnc)
        self.fake.buyer_key, self.fake.buyer_certificate = key, cert
        self.fake.directory[rnc] = (
            200,
            {
                "nombre": "Comprador Ficticio",
                "rnc": rnc,
                "urlRecepcion": "https://buyer.example/test",
                "urlAceptacion": "https://buyer.example/test",
                "urlOpcional": "",
            },
        )

    def test_r63_r65_delivery(self):
        """R63-R65, acceptance 17."""
        with freeze_time(START):
            self._list_buyer()
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            self.assertEqual(move.l10n_do_ecf_delivery_state, "received")
            buyer_call = next(
                c for c in self.fake.calls if c["operation"] == "buyer_reception"
            )
            self.assertEqual(
                buyer_call["url"], "https://buyer.example/test/fe/recepcion/api/ecf"
            )
            self.assertEqual(self.fake.buyer_received[0][1], self.fake.received[0][1])
            self.assertEqual(
                self.fake.buyer_received[0][0], "131000001E310000000001.xml"
            )
            self.assertTrue(move.l10n_do_ecf_document_id.arecf_attachment_id)
            self.make_invoice(send=True)
            self.assertEqual(self.fake.count("directory"), 1, "R63: 24-hour cache")

    def test_r66_buyer_not_listed(self):
        """R66, acceptance 17: not listed -> not_electronic, nothing sent."""
        with freeze_time(START):
            self.fake.directory["131000002"] = (200, [])
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_delivery_state, "not_electronic")
            self.assertEqual(self.fake.count("buyer_reception"), 0)

    def test_r65_broken_receipt(self):
        """R65, acceptance 17: an ARECF that does not verify -> delivery_error."""
        with freeze_time(START):
            self._list_buyer()
            self.fake.buyer_broken_signature = True
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_delivery_state, "delivery_error")

    def test_r70a_untrusted_receipt(self):
        """R65, R70a: a validly signed ARECF from a certificate that is not the
        buyer's gives received_unverified and a response to review; accepting it
        applies its Estado and may trust the certificate."""
        with freeze_time(START):
            self._list_buyer()
            _data, key, cert = make_certificate(
                serial_number="99999999999", common_name="Otro firmante"
            )
            self.fake.buyer_key, self.fake.buyer_certificate = key, cert
            move = self.make_invoice(send=True)
            document = move.l10n_do_ecf_document_id
            self.assertEqual(document.delivery_state, "received_unverified")
            response = document.response_ids
            self.assertEqual(response.state, "pending_review")
            self.assertEqual(response.kind, "arecf")
            self.assertEqual(response.signer_serial, "99999999999")
            self.assertEqual(len(response.signer_fingerprint), 64)
            self.assertTrue(
                move.activity_ids.filtered(
                    lambda a: a.summary == "Buyer response to review"
                )
            )
            response.action_accept_and_trust()
            self.assertEqual(response.state, "accepted")
            self.assertEqual(document.delivery_state, "received")
            self.assertTrue(response.signer_trusted)
            # The same certificate is now trusted for this buyer.
            second = self.make_invoice(send=True)
            self.assertEqual(second.l10n_do_ecf_delivery_state, "received")
            self.assertFalse(second.l10n_do_ecf_document_id.response_ids)

    def _receipt_by(self, key, cert, chain=()):
        """Deliver an invoice whose ARECF (Estado 0) the buyer signs with `key`;
        libxmlsec1, not the module, confirms that the ARECF's signature is valid
        for `cert`. Return the e-CF document."""
        self.fake.buyer_key, self.fake.buyer_certificate = key, cert
        self.fake.buyer_chain = chain
        move = self.make_invoice(send=True)
        document = move.l10n_do_ecf_document_id
        arecf = base64.b64decode(document.arecf_attachment_id.datas)
        self.assertIn(b"<ARECF>", arecf)
        self.assertSignatureValid(arecf, cert)
        return document

    def assertReceiptUnverified(self, document, cert):
        self.assertEqual(document.delivery_state, "received_unverified")
        self.assertEqual(document.response_ids.state, "pending_review")
        self.assertEqual(document.response_ids.kind, "arecf")
        self.assertEqual(
            document.response_ids.signer_fingerprint,
            xmldsig.certificate_fingerprint(cert),
        )

    def test_r70a_receipt_signer_trust(self):
        """R65, R70a, issue #18 tests 1-5 for ARECF: the buyer's RNC as
        serialNumber counts only with a chain to a trusted root, valid at
        FechaHoraAcuseRecibo; a pinned fingerprint needs no chain."""
        with freeze_time(START):
            self._list_buyer()
            # 1. Self-signed, serialNumber = buyer RNC -> received_unverified.
            _data, key, cert = make_certificate(serial_number="131000002")
            self.assertReceiptUnverified(self._receipt_by(key, cert), cert)
            # 2. Issued under the trusted CA -> received.
            key, cert = self.make_buyer_certificate()
            document = self._receipt_by(key, cert)
            self.assertEqual(document.delivery_state, "received")
            self.assertFalse(document.response_ids)
            # 5. Issued under the trusted CA, expired before signing.
            expired_key, expired = self.make_buyer_certificate(
                not_before=datetime(2025, 1, 1), not_after=datetime(2026, 1, 1)
            )
            document = self._receipt_by(expired_key, expired)
            self.assertReceiptUnverified(document, expired)
            # An intermediate CA in KeyInfo completes the path.
            intermediate = make_ca(
                "CA Intermedia Ficticia", issuer=(self.test_ca_key, self.test_ca)
            )
            leaf_key, leaf = self.make_buyer_certificate(issuer=intermediate)
            document = self._receipt_by(leaf_key, leaf, chain=[intermediate[1]])
            self.assertEqual(document.delivery_state, "received")
            # 3. The CA is not configured -> received_unverified.
            self.trusted_root.unlink()
            document = self._receipt_by(key, cert)
            self.assertReceiptUnverified(document, cert)
            # 4. A pinned fingerprint on a self-signed certificate, no CA at all.
            _data, pinned_key, pinned = make_certificate(serial_number="00100000009")
            self.env["l10n_do_ecf.trusted.certificate"].create(
                {
                    "partner_id": self.partner_a.id,
                    "fingerprint": xmldsig.certificate_fingerprint(pinned),
                }
            )
            document = self._receipt_by(pinned_key, pinned)
            self.assertEqual(document.delivery_state, "received")
            self.assertFalse(document.response_ids)

    def test_r70a_receipt_without_signing_time(self):
        """R70a: without a readable FechaHoraAcuseRecibo there is no signing time
        to check the chain at -> received_unverified."""
        with freeze_time(START):
            self._list_buyer()
            self.fake.buyer_signed_at = "15/06/2026"
            key, cert = self.make_buyer_certificate()
            self.assertReceiptUnverified(self._receipt_by(key, cert), cert)

    def test_r70a_rejected_receipt(self):
        """R70a: rejecting an unverified receipt makes it a delivery error."""
        with freeze_time(START):
            self._list_buyer()
            _data, key, cert = make_certificate(serial_number="99999999999")
            self.fake.buyer_key, self.fake.buyer_certificate = key, cert
            move = self.make_invoice(send=True)
            response = move.l10n_do_ecf_document_id.response_ids
            clerk = new_test_user(
                self.env,
                login="clerk_review",
                groups="account.group_account_invoice",
                company_id=self.company.id,
                company_ids=[(6, 0, self.company.ids)],
            )
            with self.assertRaises(AccessError):
                response.with_user(clerk).action_accept()
            response.action_reject()
            self.assertEqual(response.state, "rejected")
            self.assertEqual(move.l10n_do_ecf_delivery_state, "delivery_error")
            self.assertFalse(
                self.partner_a.l10n_do_ecf_trusted_certificate_ids,
                "rejecting trusts nothing",
            )

    def test_r65_not_received(self):
        """R65: Estado 1 with its reason code."""
        with freeze_time(START):
            self._list_buyer()
            self.fake.buyer_estado = "1"
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_delivery_state, "not_received")
            self.assertIn("3", move.l10n_do_ecf_document_id.delivery_reason)

    def test_r67_purchase_types_not_delivered(self):
        """R67: types 41, 43, 47 are never delivered."""
        with freeze_time(START):
            bill = self.make_invoice(
                move_type="in_invoice",
                journal=self.purchase_journal,
                type_code="43",
                lines=[{"price_unit": 300, "tax_ids": self.tax_0_purchase}],
                send=True,
            )
            self.assertEqual(bill.l10n_do_ecf_state, "accepted")
            self.assertEqual(bill.l10n_do_ecf_delivery_state, "not_applicable")
            self.assertEqual(self.fake.count("directory"), 0)

    # ------------------------------------------------------------------
    # Acceptance 19: voiding
    # ------------------------------------------------------------------

    def _annulment(self, first, last, type_code="31"):
        return self.env["l10n_do_ecf.annulment"].create(
            {
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "document_type_id": self.doc_types[type_code].id,
                            "first_number": first,
                            "last_number": last,
                        },
                    )
                ]
            }
        )

    def test_r72_r74_voiding(self):
        """R72-R74, acceptance 19."""
        with freeze_time(START):
            for _i in range(3):
                self.make_invoice(send=True)
            annulment = self._annulment(10, 20)
            annulment.action_send()
            self.assertEqual(annulment.state, "done")
            _filename, data = self.fake.received[-1]
            tree = etree.fromstring(data)
            self.assertEqual(tree.tag, "ANECF")
            self.assertEqual(xmltools.validate(tree, "ANECF"), [])
            self.assertSignatureValid(data)
            self.assertEqual(tree.findtext("Encabezado/CantidadeNCFAnulados"), "11")
            self.assertEqual(tree.findtext("Encabezado/RncEmisor"), "131000001")
            lines = tree.findall("DetalleAnulacion/Anulacion")
            self.assertEqual(len(lines), 1)
            self.assertXmlValues(
                lines[0],
                {
                    "TipoeCF": "31",
                    f"{RANGES}/SecuenciaeNCFDesde": "E310000000010",
                    f"{RANGES}/SecuenciaeNCFHasta": "E310000000020",
                    "CantidadeNCFAnulados": "11",
                },
            )
            names = [self.make_invoice().name for _i in range(7)]
            self.assertEqual(names[0], "E310000000004")
            self.assertEqual(names[5], "E310000000009")
            self.assertEqual(names[6], "E310000000021")
            with self.assertRaisesRegex(UserError, "already sent"):
                self._annulment(2, 2).action_send()

    def test_r72_void_unsent_move(self):
        """R72, R73: voiding the e-NCF of a never-sent move annuls and cancels it."""
        with freeze_time(START):
            move = self.make_invoice()
            self.assertEqual(move.l10n_do_ecf_state, "to_send")
            action = move.action_l10n_do_ecf_void()
            annulment = self.env["l10n_do_ecf.annulment"].browse(action["res_id"])
            annulment.action_send()
            self.assertEqual(move.l10n_do_ecf_state, "annulled")
            self.assertEqual(move.state, "cancel")

    def test_r73_partial_answer(self):
        """R73: numbers DGII lists as not voided stay usable."""
        with freeze_time(START):
            self.fake.anecf = (
                200,
                {"codigo": "2", "mensajes": ["Anulado excepto E310000000012"]},
            )
            annulment = self._annulment(10, 12)
            annulment.action_send()
            self.assertEqual(annulment.state, "partial")
            voids = self.env["l10n_do_ecf.range.void"].search(
                [("annulment_id", "=", annulment.id)]
            )
            self.assertEqual(
                [(v.first_number, v.last_number) for v in voids], [(10, 11)]
            )

    def test_r73_failure_changes_nothing(self):
        """R73: on failure nothing is voided and DGII's message is kept."""
        with freeze_time(START):
            self.fake.anecf = (400, {"mensajes": ["Rango invalido"]})
            annulment = self._annulment(10, 12)
            annulment.action_send()
            self.assertEqual(annulment.state, "failed")
            self.assertIn("Rango invalido", annulment.messages)
            self.assertFalse(self.env["l10n_do_ecf.range.void"].search([]))

    # ------------------------------------------------------------------
    # Acceptance 20: environments
    # ------------------------------------------------------------------

    def _switch(self, environment):
        wizard = self.env["l10n_do_ecf.environment.wizard"].create(
            {"company_id": self.company.id, "new_environment": environment}
        )
        return wizard.action_confirm()

    def test_r90_r91_environment_switch(self):
        """R90, R91, acceptance 20."""
        with freeze_time(START) as frozen:
            self.fake.status.append({"codigo": 3, "estado": "En Proceso"})
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "sent")
            with self.assertRaisesRegex(UserError, "waiting for DGII"):
                self._switch("ecf")
            frozen.tick(timedelta(minutes=3))
            self.run_cron()
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            self._switch("ecf")
            self.assertEqual(self.company.l10n_do_ecf_environment, "ecf")
            log = self.company.l10n_do_ecf_environment_log_ids
            self.assertEqual(
                (log.old_environment, log.new_environment), ("testecf", "ecf")
            )
            with self.assertRaisesRegex(UserError, "Production"):
                self.make_invoice()
            self.create_range("31", 1, 100, "2026-12-31", environment="ecf")
            self.fake.reset()
            production = self.make_invoice(send=True)
            self.assertEqual(production.name, "E310000000001")
            self.assertEqual(production.l10n_do_ecf_document_id.environment, "ecf")
            self.assertEqual(self.fake.count("seed"), 1, "R90: a new token")
            for call in self.fake.calls:
                self.assertTrue(call["url"].startswith("https://ecf.dgii.gov.do/ecf/"))
            self.assertEqual(move.l10n_do_ecf_document_id.environment, "testecf")

    def test_r91_environment_change_only_through_wizard(self):
        """R91: the environment field is not written directly once documents exist."""
        with freeze_time(START):
            self.make_invoice()
            with self.assertRaisesRegex(UserError, "Change environment"):
                self.company.l10n_do_ecf_environment = "ecf"

    # ------------------------------------------------------------------
    # Acceptance 22: offline and contingency
    # ------------------------------------------------------------------

    def test_r95_r97_offline_posting(self):
        """R95-R97, acceptance 22."""
        self.company.l10n_do_ecf_send_rate = 2
        with freeze_time(START) as frozen:
            self.fake.refuse_connections = True
            moves = [self.make_invoice(send=True) for _i in range(3)]
            for move in moves:
                self.assertEqual(move.state, "posted")
                self.assertEqual(move.l10n_do_ecf_state, "to_send")
                self.assertTrue(move.l10n_do_ecf_contingency)
                self.assertTrue(move._l10n_do_ecf_print_values()["contingency"])
            self.fake.refuse_connections = False
            self.fake.reset()
            frozen.tick(timedelta(minutes=5))
            self.run_cron()
            self.assertEqual(self.fake.count("reception"), 2)
            self.assertEqual(
                [name for name, _data in self.fake.received],
                ["131000001E310000000001.xml", "131000001E310000000002.xml"],
            )
            self.assertEqual(moves[2].l10n_do_ecf_state, "to_send")
            frozen.tick(timedelta(minutes=1))
            self.run_cron()
            self.assertEqual(moves[2].l10n_do_ecf_state, "sent")

    def test_r96_stale_documents(self):
        """R96, acceptance 22: 73 hours in to_send -> needs review."""
        with freeze_time(START) as frozen:
            self.company.l10n_do_ecf_offline = True
            move = self.make_invoice(send=True)
            self.assertTrue(move.l10n_do_ecf_contingency, "R97: signed while offline")
            self.assertEqual(self.fake.calls, [], "R98: no DGII call while offline")
            frozen.tick(timedelta(hours=73))
            self.run_cron()
            self.assertTrue(move.l10n_do_ecf_needs_review)
            self.assertTrue(move.activity_ids)
            self.company.l10n_do_ecf_offline = False
            self.run_cron()
            self.assertEqual(move.l10n_do_ecf_state, "sent")

    def test_r99_contingency_replacement(self):
        """R99, acceptance 23."""
        with freeze_time("2026-10-02 12:00:00"):
            self._list_buyer()
            plain = self.company_data["default_journal_sale"].copy(
                {
                    "name": "Contingencia",
                    "code": "CNT",
                    "l10n_latam_use_documents": False,
                }
            )
            move = self.make_invoice(date="2026-10-01", journal=plain)
            self.assertFalse(move.l10n_do_ecf_document_ids)
            move.write(
                {
                    "l10n_do_ecf_contingency_ncf": "B0100000123",
                    "l10n_do_ecf_contingency_date": "2026-10-01",
                }
            )
            move.action_l10n_do_ecf_replace_contingency()
            self.run_postcommit()
            document = move.l10n_do_ecf_document_ids
            self.assertEqual(document.ecf_type, "31")
            self.assertTrue(document.is_replacement)
            tree = self.xml_tree(move)
            self.assertXmlValues(
                tree,
                {
                    "InformacionReferencia/NCFModificado": "B0100000123",
                    "InformacionReferencia/FechaNCFModificado": "01-10-2026",
                    "InformacionReferencia/CodigoModificacion": "4",
                },
            )
            self.assertEqual(xmltools.validate(tree, "31"), [])
            self.assertEqual(document.state, "accepted")
            self.assertEqual(self.fake.count("buyer_reception"), 0)
            self.assertEqual(document.delivery_state, "not_applicable")

    # ------------------------------------------------------------------
    # Acceptance 25, 26: certificate and access
    # ------------------------------------------------------------------

    def test_r5_expired_certificate(self):
        """R5, acceptance 25: signing with an expired certificate is refused."""
        with freeze_time("2026-06-10 12:00:00"):
            short = self._create_certificate(not_after=datetime(2026, 6, 14, 23, 0))
            short.name = "Certificado corto"
            self.company.l10n_do_ecf_certificate_id = short
            self.assertIn("expires", self.company.l10n_do_ecf_certificate_warning)
        with (
            freeze_time(START),
            self.assertRaisesRegex(UserError, r"Certificado corto.*2026-06-14"),
        ):
            self.make_invoice()

    def test_r4_certificate_needs_serial_number(self):
        """R2, R4: a certificate without subject serialNumber cannot be used."""
        from odoo.exceptions import ValidationError

        with freeze_time(START):
            self.assertEqual(self.company.l10n_do_ecf_certificate_serial, "00100000001")
            self.assertIn(
                "Prueba Ficticia", self.company.l10n_do_ecf_certificate_subject
            )
            self.assertTrue(self.company.l10n_do_ecf_certificate_expiry)
            no_sn = self._create_certificate(with_serial=False)
            with self.assertRaisesRegex(ValidationError, "serialNumber"):
                self.company.l10n_do_ecf_certificate_id = no_sn

    def test_r2_activation_requirements(self):
        """R2: missing items are listed in one message."""
        from odoo.exceptions import ValidationError

        self.company.l10n_do_ecf_enabled = False
        self.company.with_context(no_vat_validation=True).write(
            {"vat": False, "street": False}
        )
        with self.assertRaisesRegex(ValidationError, "RNC.*street"):
            self.company.l10n_do_ecf_enabled = True

    def test_r100_access(self):
        """R100, acceptance 26."""
        clerk = new_test_user(
            self.env,
            login="clerk",
            groups="account.group_account_invoice",
            company_id=self.company.id,
            company_ids=[(6, 0, self.company.ids)],
        )
        number_range = self.env["l10n_do_ecf.range"].search([("ecf_type", "=", "31")])
        with self.assertRaises(AccessError):
            number_range.with_user(clerk).write({"last_number": 50})
        with self.assertRaises(AccessError):
            self.env["l10n_do_ecf.environment.wizard"].with_user(clerk).create(
                {"company_id": self.company.id, "new_environment": "ecf"}
            )
        with freeze_time(START):
            self.fake.refuse_connections = True
            move = self.make_invoice(post=False)
            move.with_user(clerk).action_post()
            self.run_postcommit()
            self.assertEqual(move.l10n_do_ecf_state, "to_send")
            self.fake.refuse_connections = False
            move.with_user(clerk).action_l10n_do_ecf_send()
            self.run_postcommit()
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            documents = self.env["l10n_do_ecf.document"].with_user(clerk).search([])
            self.assertIn(move.l10n_do_ecf_document_id, documents)
            with self.assertRaises(AccessError):
                move.l10n_do_ecf_document_id.with_user(clerk).write(
                    {"state": "rejected"}
                )
