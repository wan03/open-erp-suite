# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of specs/payment_charge_request.md, step 6 (acceptance tests
80-82): the data of step 2's tests, with company A set up for e-CF as
`l10n_do_ecf`'s own tests do it: the Dominican chart of accounts, a signing
certificate made at test time, number ranges, and DGII's servers replaced by
`l10n_do_ecf`'s fake (nothing leaves the process).

Every value is fictional. Hotel Brisa SRL's RNC is 199000082 rather than the
spec's 199000080, whose check digit is wrong: `l10n_do_ecf` (its R9) refuses
a type 31 for a buyer with an invalid RNC (see the PR's questions).
"""

import base64
import os
from unittest.mock import patch
from urllib.parse import urlsplit

from lxml import etree

from odoo import Command
from odoo.exceptions import UserError
from odoo.tools import file_path

from odoo.addons.l10n_do_ecf.const import XSD_FILES
from odoo.addons.l10n_do_ecf.tests import xmlsec_tools
from odoo.addons.l10n_do_ecf.tests.certificates import PASSWORD, make_certificate
from odoo.addons.l10n_do_ecf.tests.common import _all_lists_clear
from odoo.addons.l10n_do_ecf.tests.fake_dgii import BUYER_HOST, DGII_HOSTS, FakeDgii
from odoo.addons.l10n_do_ecf.tools import xmltools
from odoo.addons.payment_charge_request_sale.tests.common import SaleChargeCommon

BRISA_RNC = "199000082"
TOTALS = "Encabezado/Totales"
ID_DOC = "Encabezado/IdDoc"
ENTRY = "DescuentosORecargos/DescuentoORecargo"
FAKE = FakeDgii()


def dgii_xsd_path(key):
    """DGII's XSD as the spec keeps it, under specs/l10n_do_ecf/xsd: the
    copy `lxml` can compile (`patched/`) when there is one, else DGII's file
    as published (`dgii/`). None when the repository's specs folder is not
    next to the modules."""
    module = os.path.dirname(file_path("l10n_do_ecf/__manifest__.py"))
    folder = os.path.join(os.path.dirname(module), "specs", "l10n_do_ecf", "xsd")
    for sub in ("patched", "dgii"):
        path = os.path.join(folder, sub, XSD_FILES[key])
        if os.path.exists(path):
            return path
    return None


class EcfChargeCommon(SaleChargeCommon):
    """Company A "Muebles Coral SRL" (RNC 199000072) on the Dominican chart
    issues e-CF in DGII's pre-certification environment, as in
    `l10n_do_ecf`'s tests, with the chart's ITBIS 18 % on "Mesa de comedor"
    and on the product of charges without order."""

    @classmethod
    def _request_handler(cls, s, r, **kw):
        # DGII and buyers are served by `l10n_do_ecf`'s fake.
        if urlsplit(r.url).hostname in (*DGII_HOSTS, BUYER_HOST):
            return FAKE.handle(r)
        return super()._request_handler(s, r, **kw)

    @classmethod
    @SaleChargeCommon.setup_country("do")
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
        # As `l10n_do_ecf`'s tests: no revocation list is fetched.
        cls.startClassPatcher(
            patch.object(
                type(cls.env["l10n_do_ecf.revocation.source"]),
                "_check_path",
                _all_lists_clear,
            )
        )
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf"], ["es_DO"], overwrite=True
        )
        data, cls.certificate_key, cls.x509 = make_certificate(
            serial_number="199000072", common_name="Muebles Coral SRL"
        )
        cls.fake.issuer_certificates.append(cls.x509)
        certificate = cls.env["certificate.certificate"].create(
            {
                "name": "Certificado de prueba",
                "content": base64.b64encode(data),
                "pkcs12_password": PASSWORD,
                "company_id": cls.company.id,
            }
        )
        cls.company.write(
            {
                "street": "Calle Ficticia 1",
                "city": "Santo Domingo",
                "state_id": cls.env.ref("base.state_DO_01").id,
                "l10n_do_ecf_certificate_id": certificate.id,
                "l10n_do_ecf_start_date": "2026-01-01",
            }
        )
        cls.company.l10n_do_ecf_enabled = True
        # The chart's ITBIS 18 %, which carries the e-CF billing indicator.
        ref = cls.env["account.chart.template"].with_company(cls.company).ref
        cls.itbis = ref("tax_18_sale")
        cls.mesa.taxes_id = [Command.set(cls.itbis.ids)]
        cls.charge_product.taxes_id = [Command.set(cls.itbis.ids)]
        cls.brisa.with_context(no_vat_validation=True).vat = BRISA_RNC
        for code in ("31", "32"):
            cls.env["l10n_do_ecf.range"].create(
                {
                    "company_id": cls.company.id,
                    "environment": "testecf",
                    "document_type_id": cls.env.ref(
                        f"l10n_do_ecf.document_type_{code}"
                    ).id,
                    "first_number": 1,
                    "last_number": 1000,
                    "expiry_date": "2027-12-31",
                    "authorization_date": "2026-01-01",
                }
            )

    def setUp(self):
        super().setUp()
        self.fake.reset()

    # ------------------------------------------------------------------ e-CF

    def assertDgiiValid(self, tree, key):
        """The e-CF follows DGII's XSD: the module's copy and the spec's."""
        self.assertEqual(xmltools.validate(tree, key), [])
        path = dgii_xsd_path(key)
        if path:
            with open(path, "rb") as xsd_file:
                schema = etree.XMLSchema(etree.parse(xsd_file))
            self.assertTrue(schema.validate(tree), str(schema.error_log))

    def xml_tree(self, move):
        """The stored signed e-CF of `move`; its signature verifies with the
        company's certificate (libxmlsec1)."""
        document = move.l10n_do_ecf_document_ids.sorted("id")[-1]
        data = base64.b64decode(document.xml_attachment_id.datas)
        self.assertTrue(xmlsec_tools.verify_any(data, [self.x509]))
        return etree.fromstring(data)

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
                f"empty element {element.tag}",
            )

    @staticmethod
    def items(tree):
        return tree.findall("DetallesItems/Item")

    @staticmethod
    def entries(tree):
        return tree.findall(ENTRY)

    def post_ecf_error(self, invoice):
        """What `l10n_do_ecf` says when `invoice` is posted, in Spanish; the
        invoice stays as it was."""
        with self.assertRaises(UserError) as caught, self.env.cr.savepoint():
            invoice.with_context(lang="es_DO", l10n_do_ecf_no_send=True).action_post()
        self.env.invalidate_all()
        error = caught.exception
        return str(error.args[0]) if error.args else str(error)
