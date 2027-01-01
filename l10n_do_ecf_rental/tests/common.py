# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fictional data of acceptance test 28 (T28) of
specs/rental_deposit_late_fee.md.

The data of T0 (rental_return, rental_late_fee and rental_deposit) on company
C-DO: the Dominican chart (``l10n_do``), currency DOP, and ``l10n_do_ecf``
configured as in its own tests: fictional RNC 199000101, a self-signed test
certificate made at test time, pre-certification ranges, and the fake DGII
server of l10n_do_ecf's tests, so nothing leaves the process. The customer
is "Constructora Ficticia SRL", RNC 199009002, and S-GEN carries the chart's
18 % ITBIS (``tax_18_sale``).
"""

import base64
from unittest.mock import patch
from urllib.parse import urlsplit

from lxml import etree

from odoo import Command
from odoo.tests import freeze_time

from odoo.addons.l10n_do_ecf.tests import xmlsec_tools
from odoo.addons.l10n_do_ecf.tests.certificates import PASSWORD, make_certificate
from odoo.addons.l10n_do_ecf.tests.common import FAKE, _all_lists_clear
from odoo.addons.l10n_do_ecf.tests.fake_dgii import BUYER_HOST, DGII_HOSTS
from odoo.addons.l10n_do_ecf.tools import xmltools
from odoo.addons.rental_deposit.tests.common import RentalDepositCommon
from odoo.addons.rental_late_fee.tests.common import RentalLateFeeCommon
from odoo.addons.rental_return.tests.common import local

__all__ = ["EcfRentalCommon", "local"]

ID_DOC = "Encabezado/IdDoc"
TOTALS = "Encabezado/Totales"
ITEM = "DetallesItems/Item"
REFERENCE = "InformacionReferencia"
ENTRY = "DescuentosORecargos/DescuentoORecargo"


class EcfRentalCommon(RentalLateFeeCommon, RentalDepositCommon):
    """T0 and T28: C-DO, the policies LP-DAY and LP-HOUR, the deposit rules
    of GEN and AND, the deposit account, and e-CF on."""

    @classmethod
    def _request_handler(cls, s, r, **kw):
        # Spec "Integrations": DGII through l10n_do_ecf's fake server only.
        if urlsplit(r.url).hostname in (*DGII_HOSTS, BUYER_HOST):
            return FAKE.handle(r)
        return super()._request_handler(s, r, **kw)

    @classmethod
    def setUpClass(cls):
        FAKE.reset()
        cls.test_certificates = []
        super().setUpClass()
        company = cls.company
        ref = cls.env["account.chart.template"].with_company(company).ref
        cls.tax_18 = ref("tax_18_sale")
        cls.s_gen.taxes_id = cls.tax_18
        cls.gen.taxes_id = cls.tax_18
        cls.constructora = cls.env["res.partner"].create(
            {
                "name": "Constructora Ficticia SRL",
                "vat": "199009002",
                "country_id": cls.env.ref("base.do").id,
                "is_company": True,
                "email": "constructora@example.com",
                "company_id": company.id,
            }
        )
        cls.doc_types = {
            code: cls.env.ref(f"l10n_do_ecf.document_type_{code}")
            for code in ("31", "32", "34")
        }
        for code in cls.doc_types:
            cls.env["l10n_do_ecf.range"].create(
                {
                    "company_id": company.id,
                    "environment": "testecf",
                    "document_type_id": cls.doc_types[code].id,
                    "first_number": 1,
                    "last_number": 100,
                    "expiry_date": "2028-12-31",
                    "authorization_date": "2026-01-01",
                }
            )

    def setUp(self):
        super().setUp()
        FAKE.reset()

    @classmethod
    def _create_rental_company(cls, name, currency):
        """C-DO: the Dominican chart, DOP, and e-CF on (l10n_do_ecf's
        tests)."""
        cls.startClassPatcher(
            patch(
                "odoo.addons.l10n_do_ecf.models.l10n_do_ecf_document."
                "L10nDoEcfDocument._sleep",
                lambda self, seconds: None,
            )
        )
        cls.startClassPatcher(
            patch.object(
                type(cls.env["l10n_do_ecf.revocation.source"]),
                "_check_path",
                _all_lists_clear,
            )
        )
        company = cls.env["res.company"].create(
            {
                "name": name,
                "currency_id": currency.id,
                "country_id": cls.env.ref("base.do").id,
            }
        )
        company.partner_id.tz = "America/Santo_Domingo"
        company.rental_tz = "America/Santo_Domingo"
        cls.env["account.chart.template"].try_loading(
            "do", company=company, install_demo=False
        )
        data, _key, cert = make_certificate()
        cls.test_certificates.append(cert)
        FAKE.issuer_certificates.append(cert)
        certificate = cls.env["certificate.certificate"].create(
            {
                "name": "Certificado de prueba",
                "content": base64.b64encode(data),
                "pkcs12_password": PASSWORD,
                "company_id": company.id,
            }
        )
        company.with_context(no_vat_validation=True).write(
            {
                "vat": "199000101",
                "street": "Calle Ficticia 1",
                "city": "Santo Domingo",
                "state_id": cls.env.ref("base.state_DO_01").id,
                "phone": "809-555-0100",
                "email": "facturas@alquileres-ficticios.example",
                "l10n_do_ecf_certificate_id": certificate.id,
                "l10n_do_ecf_start_date": "2026-01-01",
            }
        )
        company.l10n_do_ecf_enabled = True
        return company

    # ------------------------------------------------------------------
    # Rentals
    # ------------------------------------------------------------------

    def _ra_do(self, partner=None, register=True):
        """RA for the Dominican customer: SO-A confirmed on 2027-02-25, its
        deposit of 10,000.00 received in "Caja" on 2027-02-28, delivered on
        2027-03-01 09:00."""
        order = self._so_a(partner=partner or self.constructora)
        if register:
            self._register(order.rental_deposit_id)
        self._deliver(order, "2027-03-01 09:00")
        return order, self._rental(order)

    def _invoice_charges(self, charges, at):
        """U-MGR confirms ``charges`` still to review, invoices them, and
        the invoice is posted at ``at`` (local), its e-CF built and signed
        but not sent."""
        with freeze_time(local(at)):
            charges.filtered(lambda c: c.state == "draft").with_user(
                self.user_mgr
            ).action_confirm()
            charges.with_user(self.user_mgr).action_invoice()
            invoice = charges.invoice_line_id.move_id
            self.assertEqual(len(invoice), 1)
            self._post(invoice)
        return invoice

    def _post(self, move):
        move.with_context(l10n_do_ecf_no_send=True).action_post()
        return move

    # ------------------------------------------------------------------
    # e-CF
    # ------------------------------------------------------------------

    def _ecf(self, move):
        """The signed e-CF of ``move``: its signature verifies with the test
        certificate and it validates against the XSD of its type."""
        document = move.l10n_do_ecf_document_ids.sorted("id")[-1]
        data = base64.b64decode(document.xml_attachment_id.datas)
        self.assertTrue(
            xmlsec_tools.verify_any(data, self.test_certificates),
            "The e-CF must be signed with the company's certificate",
        )
        tree = etree.fromstring(data)
        self.assertEqual(
            xmltools.validate(tree, tree.findtext(f"{ID_DOC}/TipoeCF")), []
        )
        return tree

    def assertXmlValues(self, tree, expected):
        for path, value in expected.items():
            nodes = tree.findall(path)
            if value is None:
                self.assertFalse(nodes, f"{path} must be absent")
            else:
                self.assertTrue(nodes, f"{path} is missing")
                self.assertEqual(nodes[0].text, value, path)

    def _items(self, tree, *tags):
        return [
            tuple(item.findtext(tag) for tag in tags) for item in tree.findall(ITEM)
        ]

    def _lines_by_account(self, move):
        """{(account code, partner): (debit, credit)} of a posted move."""
        result = {}
        for line in move.line_ids:
            key = (line.account_id.code, line.partner_id)
            debit, credit = result.get(key, (0.0, 0.0))
            result[key] = (
                round(debit + line.debit, 2),
                round(credit + line.credit, 2),
            )
        return result

    def _fiscal_moves(self):
        return self.env["account.move"].search(
            [
                ("company_id", "=", self.company.id),
                ("move_type", "in", ("out_invoice", "out_refund")),
                ("state", "=", "posted"),
            ]
        )

    @classmethod
    def _set_charge_product_tax(cls, kind, taxes):
        product = cls.company[f"rental_charge_product_{kind}_id"]
        product.taxes_id = [Command.set(taxes.ids)]
        return product
