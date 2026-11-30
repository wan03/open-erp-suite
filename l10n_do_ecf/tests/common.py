import base64
from contextlib import ExitStack, contextmanager
from unittest.mock import patch
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from lxml import etree

from odoo import Command, fields

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from ..tools import pki, xmldsig
from . import xmlsec_tools
from .certificates import PASSWORD, make_ca, make_certificate
from .fake_dgii import BUYER_HOST, DGII_HOSTS, FakeDgii

FAKE = FakeDgii()


def _all_lists_clear(self, company, path, at, received_after=None):
    """Revocation fixture: every certificate of `path` below the root is on a
    current revocation list that does not list it (specs/l10n_do_ecf_revocation.md
    RV13 `clear`)."""
    results = [
        {
            "sequence": index,
            "is_leaf": index == 0,
            "certificate_subject": pki.subject_text(certificate.subject),
            "certificate_serial": pki.serial_hex(certificate),
            "issuer_subject": pki.subject_text(path[index + 1].subject),
            "result": "clear",
            "source_ids": [],
        }
        for index, certificate in enumerate(path[:-1])
    ]
    return results, self.browse()


class EcfCommon(AccountTestInvoicingCommon):
    """Company "Prueba Ficticia SRL", RNC 131000001, pre-certification, e-CF on,
    issuer since 01-01-2026 (spec, Acceptance tests). Every value is fictional.

    The tests written before the revocation checks (R70a, delivery, inbound
    services) use test CAs that publish no revocation list. Under
    specs/l10n_do_ecf_revocation.md RV1 a CA-chain signer needs every list of its
    path current and clear, so those tests run with `revocation_lists = "clear"`:
    the revocation check reports `clear` for every certificate. The revocation
    tests set it to None and use real lists from a fake CA server.
    """

    revocation_lists = "clear"

    @classmethod
    def _request_handler(cls, s, r, **kw):
        # R103: DGII and buyers are served by the fake; nothing leaves the process.
        if urlsplit(r.url).hostname in (*DGII_HOSTS, BUYER_HOST):
            return FAKE.handle(r)
        return super()._request_handler(s, r, **kw)

    @classmethod
    @AccountTestInvoicingCommon.setup_country("do")
    def setUpClass(cls):
        super().setUpClass()
        cls.fake = FAKE
        cls.fake.reset()
        cls.startClassPatcher(
            patch(
                "odoo.addons.l10n_do_ecf.models.l10n_do_ecf_document."
                "L10nDoEcfDocument._sleep",
                lambda self, seconds: None,
            )
        )
        if cls.revocation_lists == "clear":
            cls.startClassPatcher(
                patch.object(
                    type(cls.env["l10n_do_ecf.revocation.source"]),
                    "_check_path",
                    _all_lists_clear,
                )
            )
        cls.company = cls.company_data["company"]
        # certificate.certificate id -> (private key, x509 certificate)
        cls.test_certificates = {}
        cls.certificate = cls._create_certificate()
        # R70a: a test certification authority. Only the tests that call
        # trust_ca() put it on the database's list of trusted roots.
        cls.test_ca_key, cls.test_ca = make_ca()
        cls.company.with_context(no_vat_validation=True).write(
            {
                "name": "Prueba Ficticia SRL",
                "vat": "131000001",
                "street": "Calle Ficticia 1",
                "city": "Santo Domingo",
                "state_id": cls.env.ref("base.state_DO_01").id,
                "phone": "809-555-0100",
                "email": "facturas@prueba-ficticia.example",
                "l10n_do_ecf_certificate_id": cls.certificate.id,
                "l10n_do_ecf_start_date": "2026-01-01",
            }
        )
        cls.company.l10n_do_ecf_enabled = True
        cls.sale_journal = cls.company_data["default_journal_sale"]
        cls.purchase_journal = cls.company_data["default_journal_purchase"]
        cls.purchase_journal.l10n_latam_use_documents = True
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.tax_18 = ref("tax_18_sale")
        cls.tax_exempt = ref("tax_0_sale")
        cls.tax_tip = ref("tax_tip_sale")
        cls.tax_0_purchase = ref("tax_0_purch")
        cls.partner_a = cls.env["res.partner"].create(
            {
                "name": "Comprador Ficticio SRL",
                "vat": "131000002",
                "country_id": cls.env.ref("base.do").id,
                "is_company": True,
            }
        )
        cls.partner_b = cls.env["res.partner"].create({"name": "Consumidor Ficticio"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Producto ficticio",
                "type": "consu",
                "lst_price": 100.0,
                "uom_id": cls.env.ref("uom.product_uom_unit").id,
            }
        )
        cls.service = cls.env["product.product"].create(
            {"name": "Servicio ficticio", "type": "service", "lst_price": 100.0}
        )
        cls.doc_types = {
            code: cls.env.ref(f"l10n_do_ecf.document_type_{code}")
            for code in ("31", "32", "33", "34", "41", "43", "44", "45", "46", "47")
        }

    def setUp(self):
        super().setUp()
        self.fake.reset()

    @classmethod
    def _create_certificate(cls, **kwargs):
        data, key, cert = make_certificate(**kwargs)
        record = cls.env["certificate.certificate"].create(
            {
                "name": "Certificado de prueba",
                "content": base64.b64encode(data),
                "pkcs12_password": PASSWORD,
                "company_id": cls.company_data["company"].id,
            }
        )
        cls.test_certificates[record.id] = (key, cert)
        # The fake DGII verifies seeds with the issuer certificates it knows (R45).
        cls.fake.issuer_certificates.append(cert)
        return record

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @classmethod
    def trust_ca(cls, certificate=None, name="CA Ficticia de Prueba", company=None):
        """R70a.2: put a CA root (default: the test CA) on the trusted list, for
        `company` or (default) for every company."""
        certificate = certificate or cls.test_ca
        roots = cls.env["l10n_do_ecf.trusted.root"].with_context(active_test=False)
        existing = roots.search(
            [
                ("fingerprint", "=", xmldsig.certificate_fingerprint(certificate)),
                ("company_id", "=", company.id if company else False),
            ]
        )
        if existing:
            existing.active = True
            return existing
        return roots.create(
            {
                "name": name,
                "content": base64.b64encode(
                    certificate.public_bytes(serialization.Encoding.PEM)
                ),
                "company_id": company.id if company else False,
            }
        )

    @classmethod
    def make_buyer_certificate(
        cls, serial_number="131000002", common_name="Comprador Ficticio", **kwargs
    ):
        """(key, certificate) of a buyer certificate issued by the test CA."""
        kwargs.setdefault("issuer", (cls.test_ca_key, cls.test_ca))
        _data, key, certificate = make_certificate(
            serial_number=serial_number, common_name=common_name, **kwargs
        )
        return key, certificate

    @classmethod
    def create_range(
        cls,
        type_code,
        first=1,
        last=100,
        expiry="2026-12-31",
        environment="testecf",
        company=None,
    ):
        return cls.env["l10n_do_ecf.range"].create(
            {
                "company_id": (company or cls.company).id,
                "environment": environment,
                "document_type_id": cls.doc_types[type_code].id,
                "first_number": first,
                "last_number": last,
                "expiry_date": expiry,
                "authorization_date": "2026-01-01",
            }
        )

    def make_invoice(
        self,
        partner=None,
        lines=None,
        date="2026-06-15",
        type_code=None,
        move_type="out_invoice",
        journal=None,
        post=True,
        currency=None,
        send=False,
        **values,
    ):
        lines = lines or [{"price_unit": 100.0, "quantity": 1, "tax_ids": self.tax_18}]
        line_commands = []
        for line in lines:
            line = dict(line)
            line.setdefault("product_id", self.product.id)
            taxes = line.pop("tax_ids", self.env["account.tax"])
            line["tax_ids"] = [Command.set(taxes.ids)]
            line_commands.append(Command.create(line))
        move_values = {
            "move_type": move_type,
            "partner_id": (partner or self.partner_a).id,
            "invoice_date": date,
            "date": date,
            "invoice_line_ids": line_commands,
            **values,
        }
        if journal:
            move_values["journal_id"] = journal.id
        if currency:
            move_values["currency_id"] = currency.id
        if type_code:
            move_values["l10n_latam_document_type_id"] = self.doc_types[type_code].id
        move = self.env["account.move"].create(move_values)
        if post:
            move.with_context(l10n_do_ecf_no_send=not send).action_post()
            if send:
                self.run_postcommit()
        return move

    def run_postcommit(self):
        """Run what the module left for after the commit (issue #11 §3: sending
        happens after the posting transaction commits), as a real commit would."""
        self.env.flush_all()
        with ExitStack() as stack:
            if not type(self)._registry_patched:
                # New cursors must see the test's uncommitted data.
                stack.enter_context(self.enter_registry_test_mode())
            self.env.cr.postcommit.run()
        self.env.invalidate_all()

    def signed_xml(self, move):
        """The stored signed e-CF of `move`; every one a test reads must verify
        with libxmlsec1 (R43, issue #11)."""
        document = move.l10n_do_ecf_document_ids.sorted("id")[-1]
        data = base64.b64decode(document.xml_attachment_id.datas)
        self.assertSignatureValid(data, any_test_certificate=True)
        return data

    def xml_tree(self, move):
        return etree.fromstring(self.signed_xml(move))

    def assertXmlValues(self, tree, expected):
        for path, value in expected.items():
            nodes = tree.findall(path)
            if value is None:
                self.assertFalse(nodes, f"{path} must be absent")
            else:
                self.assertTrue(nodes, f"{path} is missing")
                self.assertEqual(nodes[0].text, value, path)

    def assertNoEmptyElements(self, tree):
        for element in tree.iter():
            if not isinstance(element.tag, str) or len(element):
                continue
            self.assertTrue(
                (element.text or "").strip() or element.attrib,
                f"R24: empty element {element.tag}",
            )

    def company_x509(self):
        """The x509 certificate of the company's current signing certificate."""
        return self.test_certificates[self.company.l10n_do_ecf_certificate_id.id][1]

    def assertSignatureValid(self, data, certificate=None, any_test_certificate=False):
        """R43: libxmlsec1 verifies the signature with the key of a test
        certificate (never with the one in the document's KeyInfo): `certificate`,
        else the company's current one, or any certificate the test created."""
        if any_test_certificate:
            certificates = [cert for _key, cert in self.test_certificates.values()]
        else:
            certificates = [certificate or self.company_x509()]
        self.assertTrue(
            xmlsec_tools.verify_any(data, certificates),
            "R43: the signature must verify with xmlsec",
        )

    @contextmanager
    def frozen(self, moment="2026-06-15 12:00:00"):
        from freezegun import freeze_time

        with freeze_time(moment) as frozen:
            yield frozen

    @staticmethod
    def now():
        return fields.Datetime.now()
