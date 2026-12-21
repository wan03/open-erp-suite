from urllib.parse import urlsplit

from lxml import html

from odoo import Command, fields, http
from odoo.tests import tagged

from .common import STEP_URL, SUBMIT_URL, WebsiteSaleDoCommon, css

INVALID_ID = "Enter a valid RNC (9 digits) or cédula (11 digits)."
RECONFIRM = "Please confirm your fiscal receipt details again."
THRESHOLD_NOTE = "Purchases of RD$250,000.00 or more need the buyer's name and ID."


@tagged("post_install_l10n", "post_install", "-at_install")
class TestFiscalReceiptStep(WebsiteSaleDoCommon):
    """Spec B.1, "Asking for the fiscal receipt" (R15-R22) and R29, R31, R32."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ana = cls._create_customer("Ana Prueba", "ana@cliente.test")

    def _step_tree(self, url=STEP_URL):
        response = self._get(url)
        self.assertEqual(response.status_code, 200, response.text[:500])
        return html.fromstring(response.text)

    def _checked_kind(self, tree):
        checked = css(tree, "input[name=receipt_kind][checked]")
        self.assertEqual(len(checked), 1)
        return checked[0].get("value")

    def _main_button_href(self, url="/shop/checkout"):
        tree = html.fromstring(self._get(url).text)
        buttons = css(tree, "a[name=website_sale_main_button]")
        self.assertTrue(buttons)
        return urlsplit(buttons[0].get("href")).path

    # ------------------------------------------------------------------
    # R15, R16, R31
    # ------------------------------------------------------------------

    def test_r15_r16_step_after_address(self):
        """R15, R16, acceptance test 6: after the address step comes the fiscal
        receipt step, with the consumer invoice pre-selected."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        self.assertEqual(self._main_button_href(), STEP_URL)
        step = self.website._get_checkout_step(STEP_URL)
        self.assertEqual(step.sequence, 400)
        self.assertTrue(step.is_published)
        tree = self._step_tree()
        self.assertEqual(self._checked_kind(tree), "32")
        text = " ".join(tree.text_content().split())
        self.assertIn("Fiscal receipt", text)
        self.assertIn("Consumer invoice (e-CF 32)", text)
        self.assertIn(
            "Tax credit invoice (e-CF 31), for businesses and taxpayers who deduct "
            "ITBIS",
            text,
        )
        # The progress bar lists the step.
        self.assertIn("Fiscal receipt", css(tree, ".o_wizard")[0].text_content())

    def test_r31_step_needs_cart_and_address(self):
        """R31, acceptance test 6: an empty cart goes back to the cart, a cart
        without an address to the checkout."""
        self._open_session(None)
        self.assertRedirectsTo(self._get(STEP_URL), "/shop/cart")
        empty = self._create_cart(self.ana, [])
        self._open_session(empty)
        self.assertRedirectsTo(self._get(STEP_URL), "/shop/cart")
        anonymous = self._create_cart(self.public_partner, [(self.product_chair, 1)])
        self._open_session(anonymous)
        self.assertRedirectsTo(self._get(STEP_URL), "/shop/checkout")

    def test_r15_skipped_for_foreign_billing(self):
        """R15, acceptance test 7: a billing country other than DO skips the step;
        the order keeps no receipt kind."""
        john = self._create_customer(
            "John Example", "john@example.test", country=self.country_us
        )
        order = self._create_cart(john, [(self.product_chair, 1)])
        self._open_session(order)
        self.assertEqual(self._main_button_href(), "/shop/payment")
        self.assertRedirectsTo(self._get(STEP_URL), "/shop/payment")
        self.assertEqual(self._get("/shop/payment").status_code, 200)
        self.assertFalse(order.l10n_do_ecf_receipt_kind)

    def test_r15_kind_cleared_when_billing_leaves_do(self):
        """R15, R22: a kind chosen for a DO billing address is dropped when the
        billing address moves abroad, so that l10n_do_ecf R7 decides the type."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        self.assertRedirectsTo(self._submit(receipt_kind="32"), "/shop/payment")
        self.assertEqual(order.l10n_do_ecf_receipt_kind, "32")
        john = self._create_customer(
            "John Example", "john@example.test", country=self.country_us
        )
        order.partner_invoice_id = john
        self.assertEqual(self._get("/shop/payment").status_code, 200)
        self.assertFalse(order.l10n_do_ecf_receipt_kind)

    def test_r15_r26_not_an_ecf_website(self):
        """R15, R26, acceptance test 8: without e-CF the route answers 404 and the
        checkout has no such step."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        self.assertEqual(self._get(STEP_URL).status_code, 200)
        self.company.l10n_do_ecf_enabled = False
        self.assertEqual(self._get(STEP_URL).status_code, 404)
        self.assertEqual(self._submit(receipt_kind="32").status_code, 404)
        self.assertEqual(self._main_button_href(), "/shop/payment")
        tree = html.fromstring(self._get("/shop/checkout").text)
        self.assertNotIn("Fiscal receipt", css(tree, ".o_wizard")[0].text_content())
        self.assertEqual(self._get("/shop/payment").status_code, 200)

    # ------------------------------------------------------------------
    # R17
    # ------------------------------------------------------------------

    def test_r17_tax_credit_validation(self):
        """R17, acceptance test 9: the ID keeps digits only and must be a valid RNC
        or cédula; the legal name is required, 150 characters at most."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        cases = [
            ("199007002", "Ferretería Ejemplo SRL", INVALID_ID),
            ("13000000A", "Ferretería Ejemplo SRL", INVALID_ID),
            ("", "Ferretería Ejemplo SRL", INVALID_ID),
            ("199007001", "", "Enter the legal name (1 to 150 characters)."),
            ("199007001", "   ", "Enter the legal name (1 to 150 characters)."),
            ("199007001", "x" * 151, "Enter the legal name (1 to 150 characters)."),
        ]
        for vat, name, message in cases:
            with self.subTest(vat=vat, name=name):
                response = self._submit(
                    receipt_kind="31", credit_vat=vat, credit_name=name
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn(message, response.text)
                tree = html.fromstring(response.text)
                self.assertEqual(self._checked_kind(tree), "31")
                self.assertFalse(order.l10n_do_ecf_receipt_kind)
        self.assertRedirectsTo(
            self._submit(
                receipt_kind="31",
                credit_vat="1-99-00700-1",
                credit_name="Ferretería Ejemplo SRL",
            ),
            "/shop/payment",
        )
        self.assertEqual(order.l10n_do_ecf_receipt_vat, "199007001")
        self.assertEqual(order.l10n_do_ecf_receipt_name, "Ferretería Ejemplo SRL")

        order_2 = self._create_cart(
            self._create_customer("Eva Prueba", "eva@cliente.test"),
            [(self.product_chair, 1)],
        )
        self._open_session(order_2)
        self.assertRedirectsTo(
            self._submit(
                receipt_kind="31", credit_vat="9994999999-1", credit_name="Eva Prueba"
            ),
            "/shop/payment",
        )
        self.assertEqual(order_2.l10n_do_ecf_receipt_vat, "99949999991")
        order_3 = self._create_cart(
            self._create_customer("Leo Prueba", "leo@cliente.test"),
            [(self.product_chair, 1)],
        )
        self._open_session(order_3)
        self.assertRedirectsTo(
            self._submit(
                receipt_kind="31", credit_vat="199007001", credit_name="x" * 150
            ),
            "/shop/payment",
        )

    def test_r17_prefill_from_billing_company_name(self):
        """R17: without an ID on the billing address, the legal name is prefilled
        with the billing company name."""
        self.ana.company_name = "Ferretería Ejemplo SRL"
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        tree = self._step_tree()
        name_input = css(tree, "input[name=credit_name]")[0]
        self.assertEqual(name_input.get("value"), "Ferretería Ejemplo SRL")
        self.assertIsNone(name_input.get("readonly"))

    def test_r16_unknown_kind_refused(self):
        """R16: only the two kinds are accepted."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        response = self._submit(receipt_kind="46")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Choose the fiscal receipt you need.", response.text)
        self.assertFalse(order.l10n_do_ecf_receipt_kind)

    # ------------------------------------------------------------------
    # R19, R21
    # ------------------------------------------------------------------

    def test_r19_case_2_new_company_partner(self):
        """R19 case 2, R21, R30, acceptance test 10: a new company partner carries
        the RNC; it becomes the invoice address and the buyer's parent."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Ferretería Ejemplo SRL")
        company = order.partner_invoice_id
        self.assertEqual(company.name, "Ferretería Ejemplo SRL")
        self.assertTrue(company.is_company)
        self.assertEqual(company.vat, "199007001")
        self.assertEqual(company.l10n_do_ecf_fiscal_category, "taxpayer")
        for fname in ("street", "city", "state_id", "country_id", "email", "phone"):
            self.assertEqual(company[fname], self.ana[fname], fname)
        self.assertEqual(company.company_id, self.company)
        self.assertEqual(self.ana.parent_id, company)
        self.assertEqual(order.l10n_do_ecf_receipt_kind, "31")
        self.assertEqual(order.l10n_do_ecf_receipt_vat, "199007001")
        self.assertEqual(order.l10n_do_ecf_receipt_name, "Ferretería Ejemplo SRL")
        self.assertEqual(order.l10n_do_ecf_receipt_partner_id, company)
        # Back on the step, the confirmed kind and ID are shown (R16, R19 case 1).
        tree = self._step_tree()
        self.assertEqual(self._checked_kind(tree), "31")
        self.assertEqual(
            css(tree, "input[name=credit_vat]")[0].get("value"), "199007001"
        )

    def test_r19_buyer_with_posted_invoices_keeps_parent(self):
        """R19 case 2: a buyer with posted invoices does not get a new parent."""
        invoice = self.make_invoice(partner=self.ana, date=fields.Date.today())
        self.assertEqual(invoice.state, "posted")
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Ferretería Ejemplo SRL")
        self.assertFalse(self.ana.parent_id)
        self.assertEqual(order.partner_invoice_id.name, "Ferretería Ejemplo SRL")

    def test_r19_case_1_existing_company(self):
        """R19 case 1, acceptance test 11: a portal user whose company has the RNC:
        tax credit pre-selected, name read-only, no new partner."""
        client = self.env["res.partner"].create(
            {
                "name": "Cliente Fijo SRL",
                "is_company": True,
                "vat": "199007001",
                "country_id": self.country_do.id,
                "street": "Avenida Ficticia 20",
                "city": "Santiago",
                "state_id": self.env.ref("base.state_DO_01").id,
                "zip": "51000",
                "email": "compras@clientefijo.test",
                "phone": "+1 809 555 0123",
            }
        )
        user = self.env["res.users"].create(
            {
                "name": "Pedro Cliente",
                "login": "pedro.cliente",
                "password": "pedro.cliente",
                "email": "pedro@clientefijo.test",
                "group_ids": [Command.set([self.env.ref("base.group_portal").id])],
                "company_id": self.company.id,
                "company_ids": [Command.set(self.company.ids)],
            }
        )
        user.partner_id.write(
            {
                "parent_id": client.id,
                "street": "Avenida Ficticia 20",
                "city": "Santiago",
                "zip": "51000",
                "state_id": self.env.ref("base.state_DO_01").id,
                "country_id": self.country_do.id,
                "phone": "+1 809 555 0124",
            }
        )
        self.assertEqual(client.l10n_do_ecf_fiscal_category, "taxpayer")
        order = self._create_cart(user.partner_id, [(self.product_chair, 1)])
        self._open_session(order, user=user)
        partners_before = self.env["res.partner"].search_count([])
        tree = self._step_tree()
        self.assertEqual(self._checked_kind(tree), "31")
        self.assertEqual(
            css(tree, "input[name=credit_vat]")[0].get("value"), "199007001"
        )
        name_input = css(tree, "input[name=credit_name]")[0]
        self.assertEqual(name_input.get("value"), "Cliente Fijo SRL")
        self.assertIsNotNone(name_input.get("readonly"))
        self.assertIn("To change it, contact us.", tree.text_content())

        self._confirm_tax_credit(order, "199007001", "Otro Nombre SRL", user=user)
        self.assertEqual(self.env["res.partner"].search_count([]), partners_before)
        self.assertEqual(order.partner_invoice_id.commercial_partner_id, client)
        self.assertEqual(client.name, "Cliente Fijo SRL")
        self.assertEqual(order.l10n_do_ecf_receipt_name, "Cliente Fijo SRL")

    def test_r19_3_never_matches_existing_partners(self):
        """R19.3, acceptance test 12: a guest who gives an RNC that other partners
        carry gets a partner of their own."""
        existing = self.env["res.partner"].create(
            {
                "name": "Ferretería Ejemplo SRL",
                "is_company": True,
                "vat": "199007001",
                "country_id": self.country_do.id,
            }
        )
        client = self.env["res.partner"].create(
            {
                "name": "Cliente Fijo SRL",
                "is_company": True,
                "vat": "199007001",
                "country_id": self.country_do.id,
            }
        )
        guest = self._create_customer("Rosa Prueba", "rosa@cliente.test")
        order = self._create_cart(guest, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Otra Empresa SRL")
        new = order.partner_invoice_id
        self.assertNotIn(new, existing + client)
        self.assertEqual(new.name, "Otra Empresa SRL")
        self.assertEqual(existing.name, "Ferretería Ejemplo SRL")
        self.assertEqual(client.name, "Cliente Fijo SRL")
        self.assertNotIn(
            order.partner_invoice_id.commercial_partner_id, existing + client
        )
        self.assertNotIn(order.partner_id.commercial_partner_id, existing + client)

    # ------------------------------------------------------------------
    # R18, R20
    # ------------------------------------------------------------------

    def test_r18_r20_consumer_above_threshold(self):
        """R18, R20, acceptance test 13: from RD$250,000.00 the consumer invoice
        needs the buyer's ID and name; the ID goes to the buyer as final consumer."""
        luis = self._create_customer("Luis Prueba", "luis@cliente.test")
        order = self._create_cart(luis, [(self.product_table, 1)])
        self.assertAlmostEqual(order.amount_untaxed - order.amount_delivery, 300000.0)
        self._open_session(order)
        tree = self._step_tree()
        self.assertEqual(self._checked_kind(tree), "32")
        self.assertTrue(css(tree, "input[name=consumer_vat][required]"))
        self.assertTrue(css(tree, "input[name=consumer_name][required]"))
        self.assertIn(THRESHOLD_NOTE, tree.text_content())

        response = self._submit(receipt_kind="32", consumer_vat="", consumer_name="")
        self.assertEqual(response.status_code, 200)
        self.assertIn(INVALID_ID, response.text)
        self.assertFalse(order.l10n_do_ecf_receipt_kind)
        response = self._submit(
            receipt_kind="32", consumer_vat="99949999991", consumer_name=""
        )
        self.assertIn(
            "Enter the full name or legal name (1 to 150 characters).", response.text
        )

        self.assertRedirectsTo(
            self._submit(
                receipt_kind="32",
                consumer_vat="99949999991",
                consumer_name="Luis Prueba",
            ),
            "/shop/payment",
        )
        self.assertEqual(luis.vat, "99949999991")
        self.assertEqual(luis.l10n_do_ecf_fiscal_category, "final_consumer")
        self.assertEqual(order.l10n_do_ecf_receipt_kind, "32")
        self.assertEqual(order.l10n_do_ecf_receipt_vat, "99949999991")
        self.assertEqual(order.l10n_do_ecf_receipt_name, "Luis Prueba")
        self.assertEqual(order.partner_invoice_id, luis)

    def test_r20_buyer_with_valid_id(self):
        """R20: a buyer who already has a valid ID keeps it (shown read-only), and
        their name is read-only once they have posted invoices."""
        luis = self._create_customer(
            "Luis Prueba", "luis@cliente.test", vat="99949999991"
        )
        luis.l10n_do_ecf_fiscal_category = "final_consumer"
        self.make_invoice(partner=luis, date=fields.Date.today())
        order = self._create_cart(luis, [(self.product_table, 1)])
        self._open_session(order)
        tree = self._step_tree()
        vat_input = css(tree, "input[name=consumer_vat]")[0]
        self.assertEqual(vat_input.get("value"), "99949999991")
        self.assertIsNotNone(vat_input.get("readonly"))
        name_input = css(tree, "input[name=consumer_name]")[0]
        self.assertEqual(name_input.get("value"), "Luis Prueba")
        self.assertIsNotNone(name_input.get("readonly"))
        self.assertRedirectsTo(
            self._submit(
                receipt_kind="32", consumer_vat="199007001", consumer_name="Otro"
            ),
            "/shop/payment",
        )
        self.assertEqual(luis.vat, "99949999991")
        self.assertEqual(luis.name, "Luis Prueba")
        self.assertEqual(order.l10n_do_ecf_receipt_vat, "99949999991")
        self.assertEqual(order.l10n_do_ecf_receipt_name, "Luis Prueba")

    def test_r20_name_replaced_without_posted_invoices(self):
        """R20: the name entered replaces the buyer's name when they have no posted
        invoice."""
        luis = self._create_customer("Luis", "luis@cliente.test")
        order = self._create_cart(luis, [(self.product_table, 1)])
        self._open_session(order)
        self._submit(
            receipt_kind="32", consumer_vat="99949999991", consumer_name="Luis Prueba"
        )
        self.assertEqual(luis.name, "Luis Prueba")

    def test_r18_consumer_below_threshold(self):
        """R18, acceptance test 14: below the threshold nothing more is asked."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        tree = self._step_tree()
        self.assertFalse(css(tree, "input[name=consumer_vat]"))
        self.assertNotIn(THRESHOLD_NOTE, tree.text_content())
        self.assertRedirectsTo(self._submit(receipt_kind="32"), "/shop/payment")
        self.assertEqual(order.l10n_do_ecf_receipt_kind, "32")
        self.assertFalse(order.l10n_do_ecf_receipt_vat)
        self.assertFalse(self.ana.vat)
        self.assertEqual(self._get("/shop/payment").status_code, 200)

    def test_r18_threshold_in_dop(self):
        """R18, acceptance test 15: a USD order is compared in DOP at the company's
        rate (1 USD = 60 DOP)."""
        self.env["res.currency.rate"].create(
            {
                "currency_id": self.usd.id,
                "company_id": self.company.id,
                "name": "2020-01-01",
                "rate": 1 / 60,
            }
        )
        pricelist = self.env["product.pricelist"].create(
            {
                "name": "USD",
                "currency_id": self.usd.id,
                "company_id": self.company.id,
            }
        )

        def usd_order(amount):
            return self.env["sale.order"].create(
                {
                    "partner_id": self.ana.id,
                    "website_id": self.website.id,
                    "pricelist_id": pricelist.id,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": self.product_consult.id,
                                "price_unit": amount,
                            }
                        )
                    ],
                }
            )

        above = usd_order(4200.0)
        self.assertEqual(above.currency_id, self.usd)
        self.assertAlmostEqual(above._l10n_do_ecf_ws_total_dop(), 252000.0)
        self.assertTrue(above._l10n_do_ecf_ws_needs_buyer_id())
        below = usd_order(4100.0)
        self.assertAlmostEqual(below._l10n_do_ecf_ws_total_dop(), 246000.0)
        self.assertFalse(below._l10n_do_ecf_ws_needs_buyer_id())
        self._open_session(above)
        self.assertTrue(css(self._step_tree(), "input[name=consumer_vat]"))
        self._open_session(below)
        self.assertFalse(css(self._step_tree(), "input[name=consumer_vat]"))

    # ------------------------------------------------------------------
    # R22
    # ------------------------------------------------------------------

    def test_r22_other_billing_address(self):
        """R22, acceptance test 16: another billing address after the step sends the
        customer back to it; the transaction route creates nothing."""
        provider = self._create_test_provider()
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Ferretería Ejemplo SRL")
        other = self._create_customer(
            "Ana Prueba", "ana@cliente.test", street="Calle Otra 7", parent_id=False
        )
        order.partner_invoice_id = other
        response = self._get("/shop/payment")
        self.assertRedirectsTo(response, STEP_URL)
        page = self.url_open(response.headers["Location"]).text
        self.assertIn(RECONFIRM, page)
        result = self._transaction_route(order, provider)
        self.assertEqual(urlsplit(result["redirect"]).path, STEP_URL)
        self.assertEqual(result["state"], "error")
        self.assertEqual(result["state_message"], RECONFIRM)
        self.assertFalse(order.transaction_ids)

    def test_r22_no_kind(self):
        """R22 case 1: an order of an e-CF website with a DO billing country and no
        kind cannot be paid."""
        provider = self._create_test_provider()
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        self.assertRedirectsTo(self._get("/shop/payment"), STEP_URL)
        result = self._transaction_route(order, provider)
        self.assertEqual(urlsplit(result["redirect"]).path, STEP_URL)
        self.assertFalse(order.transaction_ids)

    def test_r22_quantity_raised_above_threshold(self):
        """R22 case 3, acceptance test 17: a consumer order raised to RD$295,000.00
        after the step goes back to the step, which now asks for the ID."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        self.assertRedirectsTo(self._submit(receipt_kind="32"), "/shop/payment")
        self.assertEqual(self._get("/shop/payment").status_code, 200)
        order.order_line.filtered(
            lambda line: line.product_id == self.product_chair
        ).product_uom_qty = 250
        self.assertAlmostEqual(order.amount_total - order.amount_delivery, 295000.0)
        response = self._get("/shop/payment")
        self.assertRedirectsTo(response, STEP_URL)
        tree = html.fromstring(self.url_open(response.headers["Location"]).text)
        self.assertTrue(css(tree, "input[name=consumer_vat][required]"))
        self.assertIn(RECONFIRM, tree.text_content())

    def test_r22_valid_order_creates_transaction(self):
        """R22: a confirmed order passes the transaction route."""
        provider = self._create_test_provider()
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._confirm_tax_credit(order, "199007001", "Ferretería Ejemplo SRL")
        result = self._transaction_route(order, provider)
        self.assertNotIn("redirect", result)
        self.assertEqual(len(order.transaction_ids), 1)

    # ------------------------------------------------------------------
    # R29, R32
    # ------------------------------------------------------------------

    def test_r29_posted_order_id_ignored(self):
        """R29, acceptance test 23: the step works on the visitor's own cart only."""
        other = self._create_cart(
            self._create_customer("Otro Cliente", "otro@cliente.test"),
            [(self.product_chair, 1)],
        )
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        response = self._submit(
            receipt_kind="31",
            credit_vat="199007001",
            credit_name="Ferretería Ejemplo SRL",
            order_id=str(other.id),
            sale_order_id=str(other.id),
            id=str(other.id),
        )
        self.assertRedirectsTo(response, "/shop/payment")
        self.assertEqual(order.l10n_do_ecf_receipt_kind, "31")
        self.assertFalse(other.l10n_do_ecf_receipt_kind)
        self.assertFalse(other.l10n_do_ecf_receipt_vat)
        self.assertEqual(other.partner_invoice_id.name, "Otro Cliente")

    def test_r29_get_does_not_write(self):
        """R29: the step's page does not change the order; GET on the submit URL is
        refused."""
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        self._get(STEP_URL + "?receipt_kind=31&credit_vat=199007001&credit_name=X")
        self.assertFalse(order.l10n_do_ecf_receipt_kind)
        self.assertNotEqual(self._get(SUBMIT_URL).status_code, 303)
        self.assertFalse(order.l10n_do_ecf_receipt_kind)

    def test_r32_spanish(self):
        """R2, R32: the step and its messages are in Spanish for es_DO, es_419 and
        es_ES visitors."""
        langs = self.lang_es_do
        for code in ("es_419", "es_ES"):
            self.env["res.lang"]._activate_lang(code)
            langs |= self.env["res.lang"]._lang_get(code)
        self.website.language_ids |= langs
        self.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf_website_sale"], langs.mapped("code"), overwrite=True
        )
        order = self._create_cart(self.ana, [(self.product_chair, 1)])
        self._open_session(order)
        for lang in langs:
            with self.subTest(lang=lang.code):
                tree = self._step_tree(f"/{lang.url_code}{STEP_URL}")
                text = " ".join(tree.text_content().split())
                self.assertIn("Comprobante fiscal", text)
                self.assertIn("Factura de consumo (e-CF 32)", text)
                self.assertIn(
                    "Factura de crédito fiscal (e-CF 31), para empresas y "
                    "contribuyentes que deducen ITBIS",
                    text,
                )
                self.assertIn("RNC o cédula", text)
                self.assertIn("Razón social", text)
                response = self.url_open(
                    f"/{lang.url_code}{SUBMIT_URL}",
                    data={
                        "receipt_kind": "31",
                        "credit_vat": "199007002",
                        "credit_name": "X",
                        "csrf_token": self._csrf(),
                    },
                    allow_redirects=False,
                )
                self.assertIn(
                    "Introduzca un RNC (9 dígitos) o cédula (11 dígitos) válido.",
                    response.text,
                )

    def _csrf(self):
        return http.Request.csrf_token(self)
