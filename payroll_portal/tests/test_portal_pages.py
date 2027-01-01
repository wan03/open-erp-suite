# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 29-31, 33-35, 39 and 40 of specs/payroll_payment_batch.md
(R54-R63): what an employee reaches through the portal pages."""

import json
from datetime import datetime

from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import ANA, BRUNO, MANAGER, PayrollPortalData, PortalPageMixin


@tagged("post_install", "-at_install")
class TestPortalPages(PayrollPortalData, PortalPageMixin, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_portal()

    def _get(self, url, **kw):
        """A page as the browser ends up showing it: the website may first
        redirect to the address with the person's language."""
        return self.url_open(url, **kw)

    def test_29_list(self):
        """Test 29 (R54, R55): Ana's home card counts her 2 payslips; the list
        shows SLIP/101 then SLIP/091 with their period, type and payment, no
        company column and no amount."""
        self.authenticate(ANA, ANA)
        home = self._get("/my")
        self.assertEqual(home.status_code, 200)
        card = self._links(home, "/my/payslips")
        self.assertTrue(card)
        text = " ".join(card[0].text_content().split())
        self.assertIn("Volantes de pago", text)
        self.assertTrue(text.startswith("2 "), text)
        self.assertIn(
            "Sus volantes de pago confirmados, para ver y descargar",
            " ".join(home.text.split()),
        )
        page = self._get("/my/payslips")
        self.assertEqual(page.status_code, 200)
        headers, rows = self._table(page)
        self.assertEqual(headers, ["Número", "Período", "Tipo", "Pago"])
        self.assertEqual([row["Número"] for row in rows], ["SLIP/101", "SLIP/091"])
        self.assertEqual(rows[0]["Período"], "01/03/2026 – 31/03/2026")
        self.assertEqual(rows[0]["Tipo"], "Volante")
        self.assertEqual(rows[0]["Pago"], "Pendiente")
        self.assertIn("Volantes de pago", page.text)
        self.assertNotIn("60,000", page.text)
        self.assertNotIn("60.000", page.text)

    def test_29_pages_and_years(self):
        """R55: 20 payslips per page, newest period first; the year filter
        keeps the payslips whose period starts in that year."""
        for index in range(21):
            year, month = divmod(index, 12)
            self._payslip(self.ana, f"SLIP/A{index:02d}", 2024 + year, month + 1)
        self.authenticate(ANA, ANA)
        first = self._numbers(self._get("/my/payslips"))
        self.assertEqual(len(first), 20)
        self.assertEqual(first[:3], ["SLIP/101", "SLIP/091", "SLIP/A20"])
        second = self._numbers(self._get("/my/payslips/page/2"))
        self.assertEqual(second, ["SLIP/A02", "SLIP/A01", "SLIP/A00"])
        page = self._get("/my/payslips?year=2025")
        self.assertEqual(
            self._numbers(page), [f"SLIP/A{index:02d}" for index in range(20, 11, -1)]
        )
        self.assertIn("Año", page.text)
        self.assertIn("/my/payslips?year=2024", page.text)
        # A year that is not one of hers, or not a year, shows nothing of
        # anybody else and does not fail.
        self.assertEqual(self._numbers(self._get("/my/payslips?year=2019")), [])
        self.assertEqual(len(self._numbers(self._get("/my/payslips?year=x"))), 20)

    def test_30_not_found(self):
        """Test 30 (R59, R60): Bruno's payslip, Ana's draft and cancelled ones
        and an id with no record all answer 404, with or without an access
        token; an anonymous visitor is sent to the login page."""
        missing = self.env["hr.payslip"].search([], order="id desc", limit=1).id + 1000
        self.authenticate(ANA, ANA)
        for slip_id in (self.s102.id, self.s111.id, self.s095.id, missing, 2**40):
            for suffix in ("", "?access_token=abc", "/pdf", "/pdf?download=1"):
                with self.subTest(slip=slip_id, suffix=suffix):
                    response = self._get(f"/my/payslips/{slip_id}{suffix}")
                    self.assertEqual(response.status_code, 404)
                    self.assertNotIn("SLIP/", response.text)
        self.assertEqual(self._get(f"/my/payslips/{self.s101.id}").status_code, 200)
        self.logout()
        for url in ("/my/payslips", f"/my/payslips/{self.s101.id}/pdf"):
            response = self._get(url)
            self.assertIn("/web/login", response.url)
            self.assertNotIn("SLIP/101", response.text)

    # The refusals are expected; Community logs each as a warning.
    @mute_logger("odoo.http")
    def test_30_other_addresses(self):
        """R59-R61: the addresses one might guess for a payslip's document
        (Community's report route, a stored attachment, a record's field) do
        not give Ana anything of a payslip."""
        attachment = self.env["ir.attachment"].create(
            {
                "name": "Volante SLIP-101.pdf",
                "raw": b"Ana Ficticia Perez 60000",
                "res_model": "hr.payslip",
                "res_id": self.s101.id,
            }
        )
        self.authenticate(ANA, ANA)
        for url in (
            f"/report/pdf/payroll.report_payslip/{self.s101.id}",
            f"/report/html/payroll.report_payslip/{self.s101.id}",
            f"/web/content/{attachment.id}",
            f"/web/content/{attachment.id}?access_token=abc",
            f"/web/content/hr.payslip/{self.s101.id}/name",
        ):
            with self.subTest(url=url):
                response = self._get(url)
                self.assertNotEqual(response.status_code, 200)
                self.assertNotIn("SLIP/101", response.text)
                self.assertNotIn("60000", response.text)
                self.assertNotIn("60,000", response.text)

    def test_31_pdf(self):
        """Test 31 (R57, R58, R63): Ana downloads SLIP/101 without an
        attachment being stored; her first opening is recorded and later
        openings and the back-office print leave it as it was."""
        Attachment = self.env["ir.attachment"]
        stored = Attachment.search_count([("res_model", "=", "hr.payslip")])
        self.assertFalse(self.s101.sudo().payroll_portal_viewed_at)
        self.authenticate(ANA, ANA)
        response = self._get(f"/my/payslips/{self.s101.id}/pdf?download=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/pdf")
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertTrue(
            response.headers["Content-Disposition"].startswith("attachment")
        )
        self.assertEqual(self._filename(response), "Volante SLIP-101.pdf")
        # Tests render the report as HTML (Community does not call wkhtmltopdf
        # in tests); the content is the report's all the same.
        body = response.content.decode()
        self.assertIn("Ana Ficticia Pérez", body)
        self.assertIn("60,000.00", body)
        self.assertEqual(
            Attachment.search_count([("res_model", "=", "hr.payslip")]), stored
        )
        self.s101.invalidate_recordset()
        first = self.s101.sudo().payroll_portal_viewed_at
        self.assertTrue(first)
        # Move the first opening back, so that a rewrite would show.
        earlier = datetime(2026, 4, 1, 14, 0)
        self.env["payroll.portal.payslip.view"].search(
            [("payslip_id", "=", self.s101.id)]
        ).viewed_at = earlier
        inline = self._get(f"/my/payslips/{self.s101.id}/pdf")
        self.assertEqual(inline.status_code, 200)
        self.assertTrue(inline.headers["Content-Disposition"].startswith("inline"))
        self.env["ir.actions.report"].with_user(self.manager)._render_qweb_pdf(
            "payroll.action_report_payslip", self.s101.ids
        )
        self.s101.invalidate_recordset()
        self.assertEqual(self.s101.sudo().payroll_portal_viewed_at, earlier)
        self.assertEqual(
            Attachment.search_count([("res_model", "=", "hr.payslip")]), stored
        )
        # The page of the payslip embeds the PDF and offers the download.
        page = self._get(f"/my/payslips/{self.s101.id}")
        self.assertTrue(
            self._links(page, f"/my/payslips/{self.s101.id}/pdf", "iframe", "src")
        )
        button = self._links(page, f"/my/payslips/{self.s101.id}/pdf?download=1")
        self.assertEqual(" ".join(button[0].text_content().split()), "Descargar")

    # The refusals are expected; Community logs each as a warning.
    @mute_logger("odoo.http")
    def test_32_rpc(self):
        """Test 32 (R61): through JSON-RPC, Ana's portal user and Bruno's
        internal user get an access error on payslips and their lines."""
        for login in (ANA, BRUNO):
            self.authenticate(login, login)
            for model in ("hr.payslip", "hr.payslip.line"):
                with self.subTest(login=login, model=model):
                    response = self.url_open(
                        f"/web/dataset/call_kw/{model}/search_read",
                        data=json.dumps(
                            {
                                "jsonrpc": "2.0",
                                "method": "call",
                                "params": {
                                    "model": model,
                                    "method": "search_read",
                                    "args": [[]],
                                    "kwargs": {"fields": ["id"]},
                                },
                            }
                        ),
                        headers={"Content-Type": "application/json"},
                    )
                    error = response.json().get("error")
                    self.assertTrue(error)
                    self.assertEqual(
                        error["data"]["name"], "odoo.exceptions.AccessError"
                    )

    def test_33_refund(self):
        """Test 33 (R57): the refund of SLIP/091 is listed as Reverso, and the
        two payslips link to each other."""
        self.s091.with_user(self.manager).refund_sheet()
        refund = self.s091.refunded_id
        refund.number = "SLIP/092"
        self.authenticate(ANA, ANA)
        headers, rows = self._table(self._get("/my/payslips"))
        self.assertNotIn("Empresa", headers)
        self.assertEqual(
            [(row["Número"], row["Tipo"]) for row in rows],
            [("SLIP/101", "Volante"), ("SLIP/092", "Reverso"), ("SLIP/091", "Volante")],
        )
        page = self._get(f"/my/payslips/{refund.id}")
        link = self._links(page, f"/my/payslips/{self.s091.id}")
        self.assertTrue(link)
        self.assertIn(
            "Reverso de SLIP/091",
            " ".join(link[0].getparent().text_content().split()),
        )
        page = self._get(f"/my/payslips/{self.s091.id}")
        link = self._links(page, f"/my/payslips/{refund.id}")
        self.assertTrue(link)
        self.assertIn(
            "Reversado por SLIP/092",
            " ".join(link[0].getparent().text_content().split()),
        )

    def test_33_refund_made_in_other_company(self):
        """Issue #340: the payroll manager also works for "Otra Empresa SRL",
        which publishes payslips only when paid, and refunds SLIP/091 while
        that company is active. The refund belongs to Ana's company: it is
        numbered by it, published by its rule and listed without the Empresa
        column."""
        other = self._company("Otra Empresa SRL", code="O")
        other.payroll_portal_publish = "paid"
        Sequence = self.env["ir.sequence"]
        for company, prefix in ((self.company, "PAGOS/"), (other, "OTRA/")):
            Sequence.create(
                {
                    "name": f"Volantes de {company.name}",
                    "code": "salary.slip",
                    "prefix": prefix,
                    "padding": 3,
                    "company_id": company.id,
                }
            )
        self.manager.company_ids |= other
        self.manager.company_id = other
        self.s091.with_user(self.manager).with_context(
            allowed_company_ids=[other.id, self.company.id]
        ).refund_sheet()
        refund = self.s091.refunded_id
        self.assertEqual(refund.company_id, self.company)
        self.assertTrue((refund.number or "").startswith("PAGOS/"), refund.number)
        self.authenticate(ANA, ANA)
        headers, rows = self._table(self._get("/my/payslips"))
        self.assertNotIn("Empresa", headers)
        self.assertEqual(
            [(row["Número"], row["Tipo"]) for row in rows],
            [
                ("SLIP/101", "Volante"),
                (refund.number, "Reverso"),
                ("SLIP/091", "Volante"),
            ],
        )
        self.assertEqual(self._get(f"/my/payslips/{refund.id}").status_code, 200)
        pdf = self._get(f"/my/payslips/{refund.id}/pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(
            self._filename(pdf), f"Volante {refund.number.replace('/', '-')}.pdf"
        )

    def test_34_published_when_paid(self):
        """Test 34 (R56): with "Al pagarlo", SLIP/101 is hidden until it is
        paid."""
        self.company.payroll_portal_publish = "paid"
        self.authenticate(ANA, ANA)
        self.assertNotIn("SLIP/101", self._numbers(self._get("/my/payslips")))
        self.assertEqual(self._get(f"/my/payslips/{self.s101.id}").status_code, 404)
        self.s101.paid = True
        self.assertEqual(self._numbers(self._get("/my/payslips")), ["SLIP/101"])
        _headers, rows = self._table(self._get("/my/payslips"))
        self.assertEqual(rows[0]["Pago"], "Pagado")
        self.assertEqual(self._get(f"/my/payslips/{self.s101.id}").status_code, 200)

    def test_35_report_setting(self):
        """Test 35 (R58): choosing OCA's detailed payslip report changes the
        PDF Ana gets."""
        self.authenticate(ANA, ANA)
        url = f"/my/payslips/{self.s101.id}/pdf"
        default = self._get(url).content
        self.company.payroll_portal_report_id = self.env.ref(
            "payroll.payslip_details_report"
        )
        details = self._get(url).content
        self.assertEqual(self._get(url).status_code, 200)
        self.assertNotEqual(default, details)
        self.assertIn("Ana Ficticia Pérez", details.decode())

    def test_39_payroll_manager(self):
        """Test 39 (R62): the payroll manager's own list shows only the
        payslip of the employee record linked to them."""
        self.authenticate(MANAGER, MANAGER)
        self.assertEqual(self._numbers(self._get("/my/payslips")), ["SLIP/141"])
        self.assertEqual(self._get(f"/my/payslips/{self.s101.id}").status_code, 404)

    def test_40_two_companies(self):
        """Test 40 (R54, R55): Ana also works for "Prueba Dos SRL"; the list
        shows the Empresa column with both companies."""
        second = self._company("Prueba Dos SRL", code="D")
        self.ana_user.company_ids |= second
        ana_two = self._employee("Ana Ficticia Pérez", 20000.0, self.ana_user, second)
        self._payslip(ana_two, "SLIP/201", 2026, 3)
        self.authenticate(ANA, ANA)
        headers, rows = self._table(self._get("/my/payslips"))
        self.assertEqual(headers, ["Número", "Período", "Empresa", "Tipo", "Pago"])
        self.assertEqual(
            {(row["Número"], row["Empresa"]) for row in rows},
            {
                ("SLIP/201", "Prueba Dos SRL"),
                ("SLIP/101", "Prueba Pagos SRL"),
                ("SLIP/091", "Prueba Pagos SRL"),
            },
        )

    def test_shared_contact(self):
        """R54: another employee record whose work contact is Ana's contact,
        but which is not linked to her user, stays hidden from Ana."""
        iris = self._employee("Iris Compartida Luna", 30000.0)
        iris.work_contact_id = self.ana_user.partner_id
        self.assertEqual(self.ana.work_contact_id, iris.work_contact_id)
        shared = self._payslip(iris, "SLIP/151", 2026, 3)
        self.authenticate(ANA, ANA)
        self.assertEqual(
            self._numbers(self._get("/my/payslips")), ["SLIP/101", "SLIP/091"]
        )
        self.assertEqual(self._get(f"/my/payslips/{shared.id}").status_code, 404)
        self.assertEqual(self._get(f"/my/payslips/{shared.id}/pdf").status_code, 404)

    def test_nothing_yet(self):
        """R54, R55: a person with an employee record and no published
        payslip sees the card and a page that says there are none yet; a
        portal user who is no employee sees no card."""
        hugo_user = self._user(
            "hugo.portal@prueba.example", "Hugo Nuevo Díaz", "base.group_portal"
        )
        hugo = self._employee("Hugo Nuevo Díaz", 30000.0, hugo_user)
        self._payslip(hugo, "SLIP/161", 2026, 7, state="draft")
        nadie = self._user(
            "nadie.portal@prueba.example", "Nadie Ajeno", "base.group_portal"
        )
        self.authenticate(hugo_user.login, hugo_user.login)
        card = self._links(self._get("/my"), "/my/payslips")
        self.assertTrue(card)
        self.assertTrue(" ".join(card[0].text_content().split()).startswith("0 "))
        page = self._get("/my/payslips")
        self.assertEqual(self._numbers(page), [])
        self.assertIn("Todavía no tiene volantes de pago publicados.", page.text)
        self.authenticate(nadie.login, nadie.login)
        self.assertFalse(self._links(self._get("/my"), "/my/payslips"))
        page = self._get("/my/payslips")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Todavía no tiene volantes de pago publicados.", page.text)
