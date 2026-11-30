"""Shared setup of the buyer-response signer tests: acceptance test 30 of
specs/l10n_do_ecf.md (R70a) and the revocation tests of
specs/l10n_do_ecf_revocation.md.

Every certificate is generated at test time and every value is fictional
(standards/testing.md §6).
"""

import base64
import datetime as dt

from cryptography.hazmat.primitives import serialization
from freezegun import freeze_time
from lxml import etree

from odoo import Command
from odoo.tests import HttpCase

from ..tools import xmldsig
from . import xmlsec_tools
from .certificates import PASSWORD, make_certificate, make_x509
from .common import EcfCommon

APPROVAL = "/fe/aprobacioncomercial/api/ecf"
# 30, common setup: receipt time 15-11-2026 14:00:00 UTC, 10:00:00 in GMT-4.
RECEIPT = "2026-11-15 14:00:00"
SIGNED = "15-11-2026 09:59:00"
ISSUED = "2026-10-01"
BUYER_RNC = "131000002"
SIGNING_USAGE = ("digital_signature", "content_commitment")


class SignerCommon(EcfCommon, HttpCase):
    """R70a, acceptance 30: company A (RNC 131000001) and company B (RNC
    131000003) each have an accepted type-31 e-CF E310000000001 to the buyer RNC
    131000002, MontoTotal 1280.00, issued 01-10-2026."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.company
        cls.create_range("31", 1, 100, "2099-12-31")
        cls._setup_company_b()
        # 30, common setup: root RA and leaf L1.
        cls.ra = make_x509(
            "Raiz Ficticia A",
            not_before=dt.datetime(2020, 1, 1),
            not_after=dt.datetime(2035, 12, 31, 23, 59, 59),
            ca=True,
            key_usage=("key_cert_sign",),
        )
        cls.l1 = cls.leaf("Comprador Ficticio L1")

    @classmethod
    def _setup_company_b(cls):
        """30, common setup: company B, "Segunda Ficticia SRL", RNC 131000003,
        configured as company A."""
        data_b = cls.setup_other_company(name="Segunda Ficticia SRL")
        cls.company_b = data_b["company"]
        cls.sale_journal_b = data_b["default_journal_sale"]
        pkcs12_data, key, cert = make_certificate(
            serial_number="00100000005", common_name="Segunda Ficticia SRL"
        )
        certificate = cls.env["certificate.certificate"].create(
            {
                "name": "Certificado de prueba B",
                "content": base64.b64encode(pkcs12_data),
                "pkcs12_password": PASSWORD,
                "company_id": cls.company_b.id,
            }
        )
        cls.test_certificates[certificate.id] = (key, cert)
        cls.fake.issuer_certificates.append(cert)
        cls.company_b.with_context(no_vat_validation=True).write(
            {
                "vat": "131000003",
                "street": "Calle Ficticia 2",
                "city": "Santo Domingo",
                "state_id": cls.env.ref("base.state_DO_01").id,
                "phone": "809-555-0200",
                "email": "facturas@segunda-ficticia.example",
                "l10n_do_ecf_certificate_id": certificate.id,
                "l10n_do_ecf_start_date": "2026-01-01",
            }
        )
        cls.company_b.l10n_do_ecf_enabled = True
        cls.sale_journal_b.l10n_latam_use_documents = True
        cls.tax_18_b = (
            cls.env["account.chart.template"]
            .with_company(cls.company_b)
            .ref("tax_18_sale")
        )
        cls.tax_exempt_b = (
            cls.env["account.chart.template"]
            .with_company(cls.company_b)
            .ref("tax_0_sale")
        )
        cls.create_range("31", 1, 100, "2099-12-31", company=cls.company_b)

    @classmethod
    def leaf(cls, common_name, issuer=None, **kwargs):
        """A leaf like L1: issued by RA, subject serialNumber 131000002, keyUsage
        digitalSignature and nonRepudiation, valid 01-01-2026 to 31-12-2027."""
        kwargs.setdefault("serial_number", BUYER_RNC)
        kwargs.setdefault("key_usage", SIGNING_USAGE)
        return make_x509(common_name, issuer=issuer or cls.ra, **kwargs)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def setUp(self):
        super().setUp()
        self._documents = {}

    def document(self, company=None):
        """The accepted e-CF E310000000001 of `company` (default A), issued and
        sent to DGII on 01-10-2026."""
        company = company or self.company_a
        if company.id not in self._documents:
            with freeze_time(f"{ISSUED} 15:00:00"):
                if company == self.company_a:
                    move = self.make_invoice(
                        date=ISSUED,
                        lines=[
                            {"price_unit": 1000.0, "tax_ids": self.tax_18},
                            {"price_unit": 100.0, "tax_ids": self.tax_exempt},
                        ],
                        send=True,
                    )
                else:
                    move = self._invoice_b()
            self.assertEqual(move.l10n_do_ecf_state, "accepted")
            document = move.l10n_do_ecf_document_id
            self.assertEqual(document.encf, "E310000000001")
            self.assertEqual(document.total_text, "1280.00")
            self._documents[company.id] = document
        return self._documents[company.id]

    def _invoice_b(self):
        move = (
            self.env["account.move"]
            .with_company(self.company_b)
            .create(
                {
                    "move_type": "out_invoice",
                    "partner_id": self.partner_a.id,
                    "journal_id": self.sale_journal_b.id,
                    "invoice_date": ISSUED,
                    "date": ISSUED,
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": self.product.id,
                                "price_unit": price,
                                "quantity": 1,
                                "tax_ids": [Command.set(taxes.ids)],
                            }
                        )
                        for price, taxes in (
                            (1000.0, self.tax_18_b),
                            (100.0, self.tax_exempt_b),
                        )
                    ],
                }
            )
        )
        move.action_post()
        self.run_postcommit()
        return move

    def acecf(self, signer, chain=(), estado="1", signed_at=SIGNED, document=None):
        """An ACECF for `document` (default: company A's), signed by `signer`
        (key, certificate) with `chain` added to KeyInfo after the signer."""
        document = document or self.document()
        root = etree.Element("ACECF")
        detail = etree.SubElement(root, "DetalleAprobacionComercial")
        values = [
            ("Version", "1.0"),
            ("RNCEmisor", document.company_id._l10n_do_ecf_rnc()),
            ("eNCF", document.encf),
            ("FechaEmision", document.issue_date.strftime("%d-%m-%Y")),
            ("MontoTotal", document.total_text),
            ("RNCComprador", BUYER_RNC),
            ("Estado", estado),
        ]
        if estado == "2":
            values.append(("DetalleMotivoRechazo", "Precio incorrecto"))
        values.append(("FechaHoraAprobacionComercial", signed_at))
        for tag, text in values:
            etree.SubElement(detail, tag).text = text
        key, certificate = signer
        data = xmlsec_tools.sign(root, key, certificate, chain=list(chain))
        # libxmlsec1, not the module, confirms the signature is valid.
        self.assertSignatureValid(data, certificate)
        return data

    def post(self, data, clock=RECEIPT):
        """POST an ACECF with the server clock at `clock` (the receipt time); every
        trusted or untrusted ACECF is answered HTTP 200 (R70a)."""
        self.env.flush_all()
        with freeze_time(clock):
            response = self.url_open(
                APPROVAL,
                files={"xml": ("131000002E310000000001.xml", data, "text/xml")},
            )
        self.env.invalidate_all()
        self.assertEqual(response.status_code, 200, response.text)
        return response

    def assertOutcome(self, expected, signer, chain=(), document=None, **kwargs):
        """Post an ACECF (Estado 1) signed by `signer` for `document` and check the
        outcome: "approved" or "review" (30, common setup)."""
        document = document or self.document()
        move = document.move_id
        before_state = move.l10n_do_ecf_approval_state
        before_reviews = document.response_ids
        clock = kwargs.pop("clock", RECEIPT)
        self.post(
            self.acecf(signer, chain=chain, document=document, **kwargs), clock=clock
        )
        reviews = document.response_ids - before_reviews
        if expected == "approved":
            self.assertFalse(reviews, "the ACECF must be applied, not reviewed")
            self.assertEqual(move.l10n_do_ecf_approval_state, "approved")
            self.assertTrue(document.acecf_attachment_id)
            return None
        self.assertEqual(expected, "review")
        self.assertEqual(len(reviews), 1, "the ACECF must wait for review")
        self.assertEqual(reviews.state, "pending_review")
        self.assertEqual(reviews.kind, "acecf")
        self.assertEqual(
            reviews.signer_fingerprint, xmldsig.certificate_fingerprint(signer[1])
        )
        self.assertEqual(reviews.signer_subject, xmldsig.certificate_subject(signer[1]))
        self.assertTrue(
            move.activity_ids.filtered(
                lambda a: a.summary == "Buyer response to review"
            )
        )
        self.assertEqual(move.l10n_do_ecf_approval_state, before_state)
        return reviews

    def pin(self, certificate):
        return self.env["l10n_do_ecf.trusted.certificate"].create(
            {
                "partner_id": self.partner_a.id,
                "fingerprint": xmldsig.certificate_fingerprint(certificate),
            }
        )

    def upload(self, certificate, company=None, name="Raiz subida"):
        return self.env["l10n_do_ecf.trusted.root"].create(
            {
                "name": name,
                "content": base64.b64encode(
                    certificate.public_bytes(serialization.Encoding.PEM)
                ),
                "company_id": company.id if company else False,
            }
        )

    def _deliver(
        self, signer, signed_at, chain=(), clock=RECEIPT, date="2026-11-15"
    ):
        """R64, R65: deliver a new e-CF dated `date` to the listed buyer with the
        clock at the receipt time `clock`; the fake buyer answers an ARECF
        (Estado 0) signed by `signer` with FechaHoraAcuseRecibo `signed_at`."""
        self.fake.directory[BUYER_RNC] = (
            200,
            {
                "nombre": "Comprador Ficticio",
                "rnc": BUYER_RNC,
                "urlRecepcion": "https://buyer.example/test",
                "urlAceptacion": "https://buyer.example/test",
                "urlOpcional": "",
            },
        )
        self.fake.buyer_key, self.fake.buyer_certificate = signer
        self.fake.buyer_chain = list(chain)
        self.fake.buyer_signed_at = signed_at
        with freeze_time(clock):
            move = self.make_invoice(date=date, send=True)
        document = move.l10n_do_ecf_document_id
        arecf = base64.b64decode(document.arecf_attachment_id.datas)
        self.assertIn(b"<ARECF>", arecf)
        self.assertSignatureValid(arecf, signer[1])
        return document
