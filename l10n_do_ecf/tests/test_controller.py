import base64
import json
from datetime import datetime, timedelta
from unittest.mock import patch

from lxml import etree

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged

from ..tools import xmldsig, xmltools
from . import xmlsec_tools
from .certificates import make_ca, make_certificate
from .common import EcfCommon

APPROVAL = "/fe/aprobacioncomercial/api/ecf"
SEED = "/fe/autenticacion/api/semilla"
VALIDATE = "/fe/autenticacion/api/validacioncertificado"
REFUSED = "documento no aceptado"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestInboundServices(EcfCommon, HttpCase):
    """R68-R71, acceptance 18 (HTTP calls to the controllers)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.create_range("31", 1, 100, "2099-12-31")
        # R70a: the buyer's certificate carries its RNC and is issued under the
        # test CA, which is on the list of trusted roots.
        cls.trusted_root = cls.trust_ca()
        cls.buyer_key, cls.buyer_cert = cls.make_buyer_certificate()

    def setUp(self):
        super().setUp()
        self.move = self.make_invoice(date=fields.Date.today(), send=True)
        self.assertEqual(self.move.l10n_do_ecf_state, "accepted")
        self.document = self.move.l10n_do_ecf_document_id

    def _acecf(
        self,
        total="1280.00",
        estado="2",
        reason="Precio incorrecto",
        broken=False,
        key=None,
        cert=None,
        encf=None,
        chain=(),
        chain_first=False,
        signed_at="15-06-2026 10:00:00",
    ):
        root = etree.Element("ACECF")
        detail = etree.SubElement(root, "DetalleAprobacionComercial")
        values = [
            ("Version", "1.0"),
            ("RNCEmisor", "131000001"),
            ("eNCF", encf or self.document.encf),
            ("FechaEmision", self.document.issue_date.strftime("%d-%m-%Y")),
            ("MontoTotal", total),
            ("RNCComprador", "131000002"),
            ("Estado", estado),
        ]
        if estado == "2":
            values.append(("DetalleMotivoRechazo", reason))
        values.append(("FechaHoraAprobacionComercial", signed_at))
        for tag, text in values:
            etree.SubElement(detail, tag).text = text
        data = xmlsec_tools.sign(
            root,
            key or self.buyer_key,
            cert or self.buyer_cert,
            chain=chain,
            chain_first=chain_first,
        )
        if broken:
            data = data.replace(b"Precio incorrecto", b"Precio incorrectO")
        return data

    def assertRefused(self, response, label=None):
        """R70b: every refusal is the same HTTP 400 with the same fixed text.

        With l10n_do_ecf_receiver installed, that module wraps these services and
        its R26 replaces the text by its fixed JSON body for every HTTP 400 (only
        the random reference differs between answers)."""
        self.assertEqual(response.status_code, 400, label)
        if "l10n_do_ecf_receiver" not in self.env.registry._init_modules:
            self.assertEqual(response.text, REFUSED, label)
            return
        body = json.loads(response.text)
        self.assertEqual(set(body), {"mensaje", "referencia"}, label)
        self.assertEqual(body["mensaje"], "Solicitud no válida.", label)
        self.assertEqual(len(body["referencia"]), 12, label)

    def _post(self, data, path=APPROVAL, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else None
        self.env.flush_all()
        response = self.url_open(
            path,
            files={"xml": ("131000002E310000000001.xml", data, "text/xml")},
            headers=headers,
        )
        self.env.invalidate_all()
        return response

    def test_r69_r71_refusal_accepted(self):
        """R69, R71: a valid ACECF is stored; a refusal is shown with an activity."""
        response = self._post(self._acecf(total=self.document.total_text))
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "refused")
        self.assertEqual(self.move.l10n_do_ecf_approval_reason, "Precio incorrecto")
        self.assertTrue(self.document.acecf_attachment_id)
        self.assertTrue(
            self.move.activity_ids.filtered(lambda a: "credit note" in (a.note or ""))
        )

    def test_r69_mismatch_and_bad_signature(self):
        """R69, R70b: a different total or a broken signature -> HTTP 400 with the
        fixed text, nothing stored."""
        wrong_total = f"{float(self.document.total_text) + 1:.2f}"
        self.assertRefused(self._post(self._acecf(total=wrong_total)))
        self.assertRefused(
            self._post(self._acecf(total=self.document.total_text, broken=True))
        )
        self.assertFalse(self.document.acecf_attachment_id)
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        self.assertFalse(self.document.response_ids)

    def test_r70b_every_refusal_is_the_same(self):
        """R70b: every refusal under R69 is the same HTTP 400 with the same text;
        parser and XSD errors are not sent back."""
        total = self.document.total_text
        bodies = {
            "unparsable": b"<ACECF><no-cierra>",
            "entities": b'<!DOCTYPE a [<!ENTITY e "x">]><ACECF>&e;</ACECF>',
            "not ACECF": xmlsec_tools.sign(
                etree.fromstring(b"<ARECF><Version>1.0</Version></ARECF>"),
                self.buyer_key,
                self.buyer_cert,
            ),
            "XSD": self._acecf(total=total, estado="7"),
            "signature": self._acecf(total=total, broken=True),
            "total": self._acecf(total=f"{float(total) + 1:.2f}"),
            "e-NCF": self._acecf(total=total, encf="E310000009999"),
        }
        for label, body in bodies.items():
            self.assertRefused(self._post(body), label)
        self.assertFalse(self.document.acecf_attachment_id)

    def test_r70a_untrusted_signer_waits_for_review(self):
        """R70a: a validly signed ACECF whose certificate is not the buyer's is
        answered 200, stored for review with its signer, and changes nothing
        until a user accepts it."""
        _data, key, cert = make_certificate(
            serial_number="00100000009", common_name="Firmante Desconocido"
        )
        data = self._acecf(
            total=self.document.total_text, estado="1", key=key, cert=cert
        )
        response = self._post(data)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        self.assertFalse(self.document.acecf_attachment_id)
        review = self.document.response_ids
        self.assertEqual(review.state, "pending_review")
        self.assertEqual(review.kind, "acecf")
        self.assertEqual(review.estado, "1")
        self.assertEqual(review.signer_serial, "00100000009")
        self.assertIn("Firmante Desconocido", review.signer_subject)
        self.assertEqual(
            review.signer_fingerprint, xmldsig.certificate_fingerprint(cert)
        )
        self.assertTrue(
            self.move.activity_ids.filtered(
                lambda a: a.summary == "Buyer response to review"
            )
        )
        review.action_accept_and_trust()
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")
        self.assertTrue(self.document.acecf_attachment_id)
        self.assertEqual(
            self.partner_a.l10n_do_ecf_trusted_certificate_ids.fingerprint,
            xmldsig.certificate_fingerprint(cert),
        )
        # Now trusted for this buyer: the next ACECF applies at once.
        refusal = self._acecf(total=self.document.total_text, key=key, cert=cert)
        self.assertEqual(self._post(refusal).status_code, 200)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "refused")
        self.assertEqual(len(self.document.response_ids), 1)

    def test_r70a_rejected_review_changes_nothing(self):
        """R70a: rejecting a response leaves the approval state unchanged."""
        _data, key, cert = make_certificate(serial_number="00100000009")
        self._post(self._acecf(total=self.document.total_text, key=key, cert=cert))
        review = self.document.response_ids
        review.action_reject()
        self.assertEqual(review.state, "rejected")
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        self.assertFalse(self.partner_a.l10n_do_ecf_trusted_certificate_ids)

    # ------------------------------------------------------------------
    # Issue #124: who gets the review activity of a buyer's post when the
    # company has no accounting manager (R96, via _l10n_do_ecf_manager)
    # ------------------------------------------------------------------

    def _company_users(self, *xmlids):
        """Active internal users allowed in the company, in `xmlids` groups."""
        domain = [("share", "=", False), ("company_ids", "in", self.company.ids)]
        for xmlid in xmlids:
            domain.append(("all_group_ids", "in", self.env.ref(xmlid).ids))
        return self.env["res.users"].sudo().search(domain, order="id")

    def _drop_group(self, xmlid):
        """Take group `xmlid` away from every user allowed in the company."""
        users = self._company_users(xmlid)
        self.env.ref(xmlid).sudo().write(
            {"user_ids": [Command.unlink(user.id) for user in users]}
        )
        self.assertFalse(self._company_users(xmlid), "test setup")

    def _untrusted_acecf(self):
        """An ACECF from a signer not trusted for the buyer (R70a)."""
        _data, key, cert = make_certificate(serial_number="00100000009")
        return self._acecf(total=self.document.total_text, key=key, cert=cert)

    def _post_for_review(self, data=None):
        """POST, as the public user, an ACECF from an untrusted signer (R70a);
        return the review activity it creates (R96)."""
        response = self._post(data or self._untrusted_acecf())
        self.assertEqual(response.status_code, 200, response.text)
        activity = self.move.sudo().activity_ids.filtered(
            lambda a: a.summary == "Buyer response to review"
        )
        self.assertEqual(len(activity), 1)
        self.assertEqual(
            self.document.sudo().response_ids.activity_id, activity, "R70a"
        )
        return activity

    def test_issue_124_no_manager_falls_back_to_administrator(self):
        """Issue #124: with no accounting manager, a buyer's post (made as the
        public user) assigns the review to the first system administrator
        allowed in the company, never to the public user."""
        self._drop_group("account.group_account_manager")
        administrator = self._company_users("base.group_system")[:1]
        self.assertTrue(administrator, "test setup")
        activity = self._post_for_review()
        self.assertEqual(activity.user_id, administrator)
        self.assertNotEqual(activity.user_id, self.env.ref("base.public_user"))
        self.assertFalse(activity.user_id.share)

    def test_issue_124_no_administrator_falls_back_to_internal_user(self):
        """Issue #124: with neither an accounting manager nor a system
        administrator, the review goes to an internal user of the company."""
        self._drop_group("account.group_account_manager")
        self._drop_group("base.group_system")
        internal = self._company_users()
        self.assertTrue(internal, "test setup")
        activity = self._post_for_review()
        self.assertEqual(activity.user_id, internal[:1])
        self.assertFalse(activity.user_id.share)

    def test_issue_124_no_internal_user_leaves_activity_unassigned(self):
        """Issue #124: with no internal user allowed in the company, a warning
        is logged and the review activity is still created, unassigned. Every
        read after the setup is sudo: the test user leaves the company too."""
        data = self._untrusted_acecf()
        main_company = self.env.ref("base.main_company")
        self.assertNotEqual(main_company, self.company, "test setup")
        self.env.flush_all()
        for user in self._company_users():
            other = (user.company_ids - self.company)[:1] or main_company
            user.write(
                {
                    "company_ids": [
                        Command.link(other.id),
                        Command.unlink(self.company.id),
                    ],
                    "company_id": (
                        user.company_id if user.company_id != self.company else other
                    ).id,
                }
            )
        self.assertFalse(self._company_users(), "test setup")
        logger = "odoo.addons.l10n_do_ecf.models.res_company"
        with self.assertLogs(logger, "WARNING") as logs:
            activity = self._post_for_review(data)
        self.assertIn("left unassigned", logs.output[0])
        self.assertFalse(activity.user_id)

    # ------------------------------------------------------------------
    # R70a: an RNC match counts only with a trusted CA chain (issue #18)
    # ------------------------------------------------------------------

    def _post_acecf_by(self, key, cert, **kwargs):
        """POST an ACECF (Estado 2) signed by `key`; libxmlsec1, not the module,
        confirms that its signature is valid for `cert`."""
        data = self._acecf(total=self.document.total_text, key=key, cert=cert, **kwargs)
        self.assertSignatureValid(data, cert)
        response = self._post(data)
        self.assertEqual(response.status_code, 200, response.text)
        return response

    def assertApplied(self):
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "refused")
        self.assertTrue(self.document.acecf_attachment_id)
        self.assertFalse(self.document.response_ids)

    def assertPendingReview(self, cert):
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        self.assertFalse(self.document.acecf_attachment_id)
        review = self.document.response_ids
        self.assertEqual(review.state, "pending_review")
        self.assertEqual(review.kind, "acecf")
        self.assertEqual(
            review.signer_fingerprint, xmldsig.certificate_fingerprint(cert)
        )

    def test_r70a_self_signed_buyer_serial_waits_for_review(self):
        """R70a, issue #18 test 1: a self-signed certificate whose serialNumber is
        the buyer's RNC is not trusted, even with a trusted CA configured."""
        _data, key, cert = make_certificate(
            serial_number="131000002", common_name="Comprador Ficticio"
        )
        self._post_acecf_by(key, cert)
        self.assertPendingReview(cert)

    def test_r70a_trusted_ca_chain_applies(self):
        """R70a, issue #18 test 2: issued under a trusted CA, with the buyer's RNC
        as serialNumber -> applied at once."""
        self._post_acecf_by(self.buyer_key, self.buyer_cert)
        self.assertApplied()
        self.assertEqual(self.move.l10n_do_ecf_approval_reason, "Precio incorrecto")

    def test_r70a_ca_not_configured_waits_for_review(self):
        """R70a, issue #18 test 3: the same certificate, but its CA is not on the
        list (the default: empty) -> pending_review."""
        self.trusted_root.unlink()
        self.assertFalse(self.env["l10n_do_ecf.trusted.root"].search([]))
        self._post_acecf_by(self.buyer_key, self.buyer_cert)
        self.assertPendingReview(self.buyer_cert)

    def test_r70a_archived_root_is_not_trusted(self):
        """R70a: an archived root is off the list."""
        self.trusted_root.active = False
        self._post_acecf_by(self.buyer_key, self.buyer_cert)
        self.assertPendingReview(self.buyer_cert)

    def test_r70a_pinned_fingerprint_needs_no_chain(self):
        """R70a, issue #18 test 4: a fingerprint on the buyer's list is trusted
        without any chain: self-signed, another serialNumber, no CA configured."""
        self.trusted_root.unlink()
        _data, key, cert = make_certificate(
            serial_number="00100000009", common_name="Firmante Fijado"
        )
        self.env["l10n_do_ecf.trusted.certificate"].create(
            {
                "partner_id": self.partner_a.id,
                "fingerprint": xmldsig.certificate_fingerprint(cert).lower(),
            }
        )
        self._post_acecf_by(key, cert)
        self.assertApplied()

    def test_r70a_expired_certificate_waits_for_review(self):
        """R70a, issue #18 test 5: issued under the trusted CA but expired before
        the signing time -> pending_review."""
        key, cert = self.make_buyer_certificate(
            not_before=datetime(2025, 1, 1), not_after=datetime(2026, 1, 1)
        )
        self._post_acecf_by(key, cert)
        self.assertPendingReview(cert)

    def test_r70a_validity_at_the_signing_time(self):
        """R70a: validity is checked at FechaHoraAprobacionComercial, the
        response's signing time (GMT-4): not yet valid then -> pending_review."""
        key, cert = self.make_buyer_certificate(
            not_before=datetime(2026, 6, 15, 14, 30), not_after=datetime(2030, 1, 1)
        )
        # 10:00 GMT-4 is 14:00 UTC, before the certificate's validity.
        self._post_acecf_by(key, cert, signed_at="15-06-2026 10:00:00")
        self.assertPendingReview(cert)
        # 11:00 GMT-4 is 15:00 UTC: valid.
        self._post_acecf_by(key, cert, signed_at="15-06-2026 11:00:00")
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "refused")

    def test_r70a_intermediate_ca_from_key_info(self):
        """R70a: the path is built from the certificates in KeyInfo plus the
        configured roots: an intermediate CA sent in KeyInfo (after or before the
        signer's certificate) completes the chain; without it there is none."""
        intermediate = make_ca(
            "CA Intermedia Ficticia", issuer=(self.test_ca_key, self.test_ca)
        )
        key, cert = self.make_buyer_certificate(issuer=intermediate)
        self._post_acecf_by(key, cert)
        self.assertPendingReview(cert)
        self._post_acecf_by(key, cert, chain=[intermediate[1]], chain_first=True)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "refused")
        self.assertEqual(len(self.document.response_ids), 1)

    def test_r70a_end_entity_cannot_issue(self):
        """R70a: a certificate issued by an end-entity certificate of the trusted
        CA (not a CA) does not chain, even with its issuer in KeyInfo."""
        rogue_issuer = self.make_buyer_certificate(
            serial_number="00100000009", common_name="Firmante Final"
        )
        key, cert = self.make_buyer_certificate(issuer=rogue_issuer)
        self._post_acecf_by(key, cert, chain=[rogue_issuer[1]])
        self.assertPendingReview(cert)

    def test_r70a_trusted_chain_other_rnc_waits_for_review(self):
        """R70a: a trusted chain proves the serialNumber; another RNC than the
        e-CF's RNCComprador is still not the buyer."""
        key, cert = self.make_buyer_certificate(serial_number="131000003")
        self._post_acecf_by(key, cert)
        self.assertPendingReview(cert)

    def test_r70a_trusted_root_must_be_a_ca_root(self):
        """R70a: only self-issued CA certificates are accepted as roots."""
        _data, _key, leaf = make_certificate(serial_number="131000002")
        intermediate = make_ca("CA Intermedia", issuer=(self.test_ca_key, self.test_ca))
        for certificate in (leaf, intermediate[1]):
            with self.assertRaises(ValidationError), self.cr.savepoint():
                self.trust_ca(certificate, name="No es raíz")
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["l10n_do_ecf.trusted.root"].create(
                {"name": "Basura", "content": base64.b64encode(b"no es un certificado")}
            )
        self.assertEqual(
            self.trusted_root.fingerprint, xmldsig.certificate_fingerprint(self.test_ca)
        )

    def test_r68_paths_are_case_insensitive(self):
        """R68: /FE/AprobacionComercial/api/ECF behaves the same."""
        response = self._post(
            self._acecf(total=self.document.total_text, estado="1"),
            path="/FE/AprobacionComercial/api/ECF",
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")

    def _signed_seed(self, key=None, cert=None):
        self.env.flush_all()
        response = self.url_open(SEED)
        self.assertEqual(response.status_code, 200)
        seed = etree.fromstring(response.content)
        return xmlsec_tools.sign(seed, key or self.buyer_key, cert or self.buyer_cert)

    def _validate(self, signed):
        self.env.flush_all()
        response = self.url_open(
            "/FE/Autenticacion/api/ValidacionCertificado",
            files={"xml": ("semilla.xml", signed, "text/xml")},
        )
        self.env.invalidate_all()
        return response

    def _token(self, tamper=False, key=None, cert=None):
        signed = self._signed_seed(key, cert)
        if tamper:
            signed = signed.replace(b"<valor>", b"<valor>x")
        return self._validate(signed)

    def _seed_record(self, signed):
        self.env.invalidate_all()
        value = etree.fromstring(signed).findtext("valor")
        return self.env["l10n_do_ecf.seed"].sudo().search([("value", "=", value)])

    def test_r70_inbound_authentication(self):
        """R70, acceptance 18: with authentication on, a token is required."""
        self.company.l10n_do_ecf_inbound_auth = True
        data = self._acecf(total=self.document.total_text, estado="1")
        self.assertEqual(self._post(data).status_code, 401)
        refused = self._token(tamper=True)
        self.assertEqual(refused.status_code, 400)
        response = self._token()
        self.assertEqual(response.status_code, 200, response.text)
        token = json.loads(response.text)["token"]
        self.assertEqual(self._post(data, token=token).status_code, 200)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")

    def test_r70a_token_bound_to_its_certificate(self):
        """R70a: a token only posts documents signed by the certificate that
        obtained it; otherwise the refusal is the fixed HTTP 400 (R70b)."""
        self.company.l10n_do_ecf_inbound_auth = True
        other_key, other_cert = self.make_buyer_certificate()
        token = json.loads(self._token(key=other_key, cert=other_cert).text)["token"]
        data = self._acecf(total=self.document.total_text, estado="1")
        self.assertRefused(self._post(data, token=token))
        self.assertFalse(self.move.l10n_do_ecf_approval_state)
        data = self._acecf(
            total=self.document.total_text, estado="1", key=other_key, cert=other_cert
        )
        self.assertEqual(self._post(data, token=token).status_code, 200)
        self.assertEqual(self.move.l10n_do_ecf_approval_state, "approved")

    def test_r70_seed_rules(self):
        """R70, issue #11: an expired seed, a reused seed and an expired token are
        refused."""
        self.company.l10n_do_ecf_inbound_auth = True
        expired = self._signed_seed()
        seed = self._seed_record(expired).sudo()
        seed.issued_at = fields.Datetime.now() - timedelta(minutes=6)
        self.assertRefused(self._validate(expired))
        signed = self._signed_seed()
        self.assertEqual(self._validate(signed).status_code, 200)
        self.assertRefused(self._validate(signed))
        token = self._seed_record(signed).sudo().token
        data = self._acecf(total=self.document.total_text, estado="1")
        self._seed_record(signed).sudo().token_expires_at = (
            fields.Datetime.now() - timedelta(seconds=1)
        )
        self.assertEqual(self._post(data, token=token).status_code, 401)
        self.assertFalse(self.move.l10n_do_ecf_approval_state)

    def test_r68_no_seed_without_inbound_authentication(self):
        """Issue #11: the seed and validation services answer 404 when no company
        has inbound authentication on."""
        self.assertFalse(self.company.l10n_do_ecf_inbound_auth)
        self.assertEqual(self.url_open(SEED).status_code, 404)
        self.assertFalse(self.env["l10n_do_ecf.seed"].sudo().search([]))
        response = self.url_open(
            VALIDATE, files={"xml": ("s.xml", b"<a/>", "text/xml")}
        )
        self.assertEqual(response.status_code, 404)

    def test_r68_seeds_capped_per_ip(self):
        """Issue #11: at most 10 seeds per client IP and minute."""
        self.company.l10n_do_ecf_inbound_auth = True
        statuses = [self.url_open(SEED).status_code for _i in range(11)]
        self.assertEqual(statuses, [200] * 10 + [429])
        self.env["l10n_do_ecf.seed"].sudo().search([]).issued_at = (
            fields.Datetime.now() - timedelta(minutes=2)
        )
        self.assertEqual(self.url_open(SEED).status_code, 200)

    def test_r70_cron_deletes_expired_seeds_and_tokens(self):
        """Issue #11: the scheduled action deletes seeds that can no longer be
        validated and tokens past their expiry, and keeps the others."""
        Seed = self.env["l10n_do_ecf.seed"].sudo()
        now = fields.Datetime.now()
        old_seed, fresh_seed, old_token, live_token = Seed.create(
            [
                {"value": "a", "issued_at": now - timedelta(minutes=6)},
                {"value": "b", "issued_at": now - timedelta(minutes=1)},
                {
                    "value": "c",
                    "issued_at": now - timedelta(hours=2),
                    "used": True,
                    "token": "t-old",
                    "token_expires_at": now - timedelta(minutes=1),
                },
                {
                    "value": "d",
                    "issued_at": now - timedelta(minutes=30),
                    "used": True,
                    "token": "t-live",
                    "token_expires_at": now + timedelta(minutes=30),
                },
            ]
        )
        cron = self.env.ref("l10n_do_ecf.ir_cron_delete_expired_seeds")
        self.assertEqual(cron.code, "model._cron_delete_expired()")
        Seed._cron_delete_expired()
        self.assertFalse(old_seed.exists())
        self.assertFalse(old_token.exists())
        self.assertTrue(fresh_seed.exists())
        self.assertTrue(live_token.exists())

    def test_inbound_body_over_1_mib_refused_before_parsing(self):
        """Issue #11: uploads larger than 1 MiB are refused before any parsing."""
        self.company.l10n_do_ecf_inbound_auth = True
        big = b"<ACECF>" + b" " * (1024 * 1024) + b"</ACECF>"
        self.env.flush_all()
        with patch.object(xmltools, "parse", wraps=xmltools.parse) as parse:
            for path in (APPROVAL, VALIDATE):
                response = self.url_open(
                    path,
                    files={"xml": ("big.xml", big, "text/xml")},
                    headers={"Authorization": "Bearer x"},
                )
                self.assertEqual(response.status_code, 413, path)
            self.assertFalse(parse.called, "nothing was parsed")
            # A body just under the limit is read and parsed as usual.
            small = self._acecf(total=self.document.total_text, estado="1")
            self.assertEqual(self._post(small).status_code, 401, "token required")
            self.assertTrue(parse.called)
