import base64
from contextlib import contextmanager
from unittest.mock import patch
from urllib.parse import urlsplit

from lxml import etree

from odoo import Command, fields

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from .certificates import PASSWORD, make_certificate
from .fake_dgii import BUYER_HOST, DGII_HOSTS, FakeDgii
from .independent_verifier import verify_enveloped

FAKE = FakeDgii()


class EcfCommon(AccountTestInvoicingCommon):
    """Company "Prueba Ficticia SRL", RNC 131000001, pre-certification, e-CF on,
    issuer since 01-01-2026 (spec, Acceptance tests). Every value is fictional."""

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
        cls.company = cls.company_data["company"]
        cls.certificate = cls._create_certificate()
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
        return cls.env["certificate.certificate"].create(
            {
                "name": "Certificado de prueba",
                "content": base64.b64encode(data),
                "pkcs12_password": PASSWORD,
                "company_id": cls.company_data["company"].id,
            }
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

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
        return move

    @staticmethod
    def signed_xml(move):
        document = move.l10n_do_ecf_document_ids.sorted("id")[-1]
        return base64.b64decode(document.xml_attachment_id.datas)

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

    def assertSignatureValid(self, data):
        self.assertTrue(verify_enveloped(data), "R43: the signature must verify")

    @contextmanager
    def frozen(self, moment="2026-06-15 12:00:00"):
        from freezegun import freeze_time

        with freeze_time(moment) as frozen:
            yield frozen

    @staticmethod
    def now():
        return fields.Datetime.now()
