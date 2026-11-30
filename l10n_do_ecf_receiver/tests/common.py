import base64
import json
from urllib.parse import urlsplit

from lxml import etree

from odoo import Command

from odoo.addons.l10n_do_ecf.tests.certificates import PASSWORD, make_certificate
from odoo.addons.l10n_do_ecf.tests.common import FAKE as ISSUER_FAKE
from odoo.addons.l10n_do_ecf.tests.common import EcfCommon
from odoo.addons.l10n_do_ecf.tests.fake_dgii import DGII_HOSTS
from odoo.addons.l10n_do_ecf.tests.xmlsec_tools import verify
from odoo.addons.l10n_do_ecf.tools import xmltools

from . import fixtures
from .fake_services import SUPPLIER_HOST, FakeReceiverServices

FAKE = FakeReceiverServices()
# The issuer's test base registers every certificate it makes with its fake DGII;
# both fakes share the list.
FAKE.issuer_certificates = ISSUER_FAKE.issuer_certificates

RECEPTION = "/fe/recepcion/api/ecf"
SEED = "/fe/autenticacion/api/semilla"
VALIDATE = "/fe/autenticacion/api/validacioncertificado"
APPROVAL = "/fe/aprobacioncomercial/api/ecf"


class ReceiverCommon(EcfCommon):
    """Acceptance tests, common data: "Receptora Ficticia SRL", RNC 131000012,
    e-CF issuing and reception on, production; supplier "Suministros Ficticios
    SRL", RNC 131000029. Every value is fictional."""

    @classmethod
    def _request_handler(cls, s, r, **kw):
        # R62: DGII and suppliers are served by the fake.
        if urlsplit(r.url).hostname in (*DGII_HOSTS, SUPPLIER_HOST):
            return FAKE.handle(r)
        return super()._request_handler(s, r, **kw)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fake = FAKE
        cls.fake.reset()
        cls.company.with_context(no_vat_validation=True).write(
            {
                "name": "Receptora Ficticia SRL",
                "vat": fixtures.COMPANY_RNC,
                "l10n_do_ecf_environment": "ecf",
            }
        )
        cls.env.ref("base.USD").active = True
        cls.ana = cls.env["res.users"].create(
            {
                "name": "Ana Ficticia",
                "login": "ana.ficticia",
                "email": "ana@receptora-ficticia.example",
                "company_id": cls.company.id,
                "company_ids": [Command.set(cls.company.ids)],
                "group_ids": [
                    Command.set(
                        [
                            cls.env.ref("account.group_account_invoice").id,
                            cls.env.ref("base.group_user").id,
                        ]
                    )
                ],
            }
        )
        cls.bills_journal = cls.company_data["default_journal_purchase"]
        cls.company.write(
            {
                "l10n_do_ecf_rcv_enabled": True,
                "l10n_do_ecf_rcv_journal_id": cls.bills_journal.id,
                "l10n_do_ecf_rcv_responsible_id": cls.ana.id,
            }
        )
        cls.supplier = cls.env["res.partner"].create(
            {
                "name": "Suministros Ficticios SRL",
                "vat": fixtures.SUPPLIER_RNC,
                "is_company": True,
                "country_id": cls.env.ref("base.do").id,
            }
        )
        _data, cls.supplier_key, cls.supplier_cert = make_certificate(
            serial_number="00100000029", common_name="Suministros Ficticios SRL"
        )
        _data, cls.wrong_key, cls.wrong_cert = make_certificate(
            serial_number="00100000099", common_name="Otra clave ficticia"
        )
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.tax_18_purch = ref("tax_18_purch")
        cls.tax_18_purch_serv = ref("tax_18_purch_serv")
        cls.tax_0_purch = ref("tax_0_purch")
        cls.tax_tip_purch = ref("tax_tip_purch")

    # ------------------------------------------------------------------
    # Fixtures
    # ------------------------------------------------------------------

    def signed(self, values=None, key=None, cert=None, **options):
        """R63: a fixture signed by the supplier's test certificate."""
        return fixtures.sign(
            values or fixtures.f31(),
            key or self.supplier_key,
            cert or self.supplier_cert,
            **options,
        )

    def receive(self, data, client_ip="127.0.0.1"):
        """The reception's processing (R8 steps 4-11) without HTTP, as the
        controller runs it (superuser)."""
        return (
            self.env["l10n_do_ecf.received"]
            .sudo()
            ._receive_inbound(data, client_ip, lambda env, fingerprint: True)
        )

    def run_cron(self):
        """The scheduled action, as its user (superuser)."""
        self.env["l10n_do_ecf.received"].sudo()._cron_process()
        self.env.invalidate_all()

    def received_record(self, encf=fixtures.F31_ENCF, company=None):
        return self.env["l10n_do_ecf.received"].search(
            [
                ("encf", "=", encf),
                ("company_id", "=", (company or self.company).id),
            ],
            order="id desc",
        )

    def bill_of(self, data):
        """Receive `data`, run the scheduled action, return the record."""
        result = self.receive(data)
        self.assertEqual(result["status"], 200, result.get("internal_reason"))
        self.run_cron()
        encf = etree.fromstring(data).findtext("Encabezado/IdDoc/eNCF")
        return self.received_record(encf)[:1]

    # ------------------------------------------------------------------
    # Assertions
    # ------------------------------------------------------------------

    def company_cert(self, company=None):
        company = company or self.company
        return self.test_certificates[company.l10n_do_ecf_certificate_id.id][1]

    def assertArecf(self, body, estado, code=None, company=None, rnc_emisor=None):
        """R15, R64: the ARECF validates against the shipped XSD and its signature
        verifies with libxmlsec1 and the company's certificate."""
        root = etree.fromstring(body)
        self.assertEqual(root.tag, "ARECF")
        self.assertEqual(xmltools.validate(root, "ARECF"), [])
        self.assertTrue(
            verify(body, self.company_cert(company)),
            "R64: the ARECF signature must verify with xmlsec",
        )
        detail = root.find("DetalleAcusedeRecibo")
        self.assertEqual(detail.findtext("Estado"), estado)
        self.assertEqual(detail.findtext("CodigoMotivoNoRecibido"), code)
        self.assertEqual(
            detail.findtext("RNCEmisor"), rnc_emisor or fixtures.SUPPLIER_RNC
        )
        self.assertEqual(
            detail.findtext("RNCComprador"),
            (company or self.company)._l10n_do_ecf_rnc(),
        )
        return detail

    def assertGenericError(self, response, status):
        """R26: the fixed body and nothing else."""
        self.assertEqual(response.status_code, status)
        self.assertTrue(response.headers["Content-Type"].startswith("application/json"))
        body = json.loads(response.content)
        self.assertEqual(set(body), {"mensaje", "referencia"})
        self.assertEqual(len(body["referencia"]), 12)
        return body

    def attachment_bytes(self, attachment):
        return base64.b64decode(attachment.datas)

    # ------------------------------------------------------------------
    # Other company (acceptance test 4)
    # ------------------------------------------------------------------

    @classmethod
    def setup_second_company(cls):
        data = cls.setup_other_company(name="Otra Ficticia SRL")
        company = data["company"]
        key_data, key, cert = make_certificate(
            serial_number="00100000037", common_name="Otra Ficticia SRL"
        )
        certificate = cls.env["certificate.certificate"].create(
            {
                "name": "Certificado de prueba 2",
                "content": base64.b64encode(key_data),
                "pkcs12_password": PASSWORD,
                "company_id": company.id,
            }
        )
        cls.test_certificates[certificate.id] = (key, cert)
        cls.fake.issuer_certificates.append(cert)
        company.with_context(no_vat_validation=True).write(
            {
                "vat": fixtures.OTHER_COMPANY_RNC,
                "street": "Calle Ficticia 3",
                "l10n_do_ecf_certificate_id": certificate.id,
                "l10n_do_ecf_start_date": "2026-01-01",
                "l10n_do_ecf_environment": "ecf",
            }
        )
        company.l10n_do_ecf_enabled = True
        return data
