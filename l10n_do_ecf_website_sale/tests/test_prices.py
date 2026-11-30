from lxml import html

from odoo import Command
from odoo.http import root
from odoo.tests import tagged
from odoo.tools import file_open

from ..hooks import post_init_hook
from .common import WebsiteSaleDoCommon, css

NOTICE = "Prices do not include ITBIS."


@tagged("post_install_l10n", "post_install", "-at_install")
class TestPrices(WebsiteSaleDoCommon):
    """Spec B.1, "Prices and ITBIS" (R10-R14) and R28."""

    def _summary_rows(self, page, selector="div.o_cart_total"):
        """(name, amount) of each visible row of the first order summary."""
        tree = html.fromstring(page)
        table = css(tree, selector)[0]
        rows = []
        for row in css(table, "tr"):
            if "d-none" in (row.get("class") or "").split():
                continue
            cells = [" ".join(td.text_content().split()) for td in css(row, "td")]
            if len(cells) >= 2:
                rows.append((cells[0], cells[-1]))
        return rows

    def assertRow(self, rows, name, amount):
        matching = [value for label, value in rows if label == name]
        self.assertEqual(len(matching), 1, f"one row {name!r} expected in {rows}")
        self.assertIn(amount, matching[0])

    # ------------------------------------------------------------------
    # R10
    # ------------------------------------------------------------------

    def test_r10_tax_included_by_default(self):
        """R10, acceptance test 1: DO websites default to tax included, on install,
        on creation and on a change of company; the user may still switch."""
        self.assertEqual(self.website.show_line_subtotals_tax_selection, "tax_included")
        self.assertEqual(
            self.website_us.show_line_subtotals_tax_selection, "tax_excluded"
        )
        # On install: websites that existed before get the default from the hook.
        self.env.cr.execute(
            "UPDATE website SET show_line_subtotals_tax_selection = 'tax_excluded'"
            " WHERE id IN %s",
            [(self.website.id, self.website_us.id)],
        )
        self.env.invalidate_all()
        post_init_hook(self.env)
        self.assertEqual(self.website.show_line_subtotals_tax_selection, "tax_included")
        self.assertEqual(
            self.website_us.show_line_subtotals_tax_selection, "tax_excluded"
        )
        website_3 = self.env["website"].create(
            {"name": "Tienda Tres", "company_id": self.company.id}
        )
        self.assertEqual(website_3.show_line_subtotals_tax_selection, "tax_included")
        self.website.show_line_subtotals_tax_selection = "tax_excluded"
        self.env.flush_all()
        self.website.name = "Tienda Ejemplo (renombrada)"
        self.assertEqual(self.website.show_line_subtotals_tax_selection, "tax_excluded")
        # A website moved to a DO company gets the default too.
        self.website_us.company_id = self.company
        self.assertEqual(
            self.website_us.show_line_subtotals_tax_selection, "tax_included"
        )

    def test_r10_product_price_with_itbis(self):
        """R10, acceptance test 2: the product page shows RD$1,180.00 for P1."""
        response = self._get(self.product_chair.website_url)
        self.assertEqual(response.status_code, 200)
        tree = html.fromstring(response.text)
        prices = css(tree, "div[name=product_price] .oe_price")
        self.assertTrue(prices)
        self.assertIn("1,180.00", prices[0].text_content())

    # ------------------------------------------------------------------
    # R11
    # ------------------------------------------------------------------

    def test_r11_notice_when_tax_excluded(self):
        """R11, acceptance test 3: the "not included" notice on the product page,
        /shop and the cart, only when prices exclude ITBIS."""
        customer = self._create_customer("Ana Prueba", "ana@cliente.test")
        order = self._create_cart(customer, [(self.product_chair, 1)])
        self._open_session(order)

        self.website.show_line_subtotals_tax_selection = "tax_excluded"
        product_page = self._get(self.product_chair.website_url).text
        self.assertEqual(product_page.count(NOTICE), 1)
        tree = html.fromstring(product_page)
        self.assertEqual(
            len(css(tree, "div[name=product_price] .o_l10n_do_ecf_itbis_notice")),
            1,
        )
        shop_page = self._get("/shop").text
        self.assertEqual(shop_page.count(NOTICE), 1)
        tree = html.fromstring(shop_page)
        grid = css(tree, ".o_wsale_products_grid_table_wrapper")[0]
        notice = css(tree, ".o_l10n_do_ecf_itbis_notice")[0]
        self.assertLess(notice.sourceline, grid.sourceline, "above the grid")
        cart_page = self._get("/shop/cart").text
        self.assertEqual(cart_page.count(NOTICE), 1)
        tree = html.fromstring(cart_page)
        self.assertEqual(
            len(
                css(tree, "tr[name=o_order_total_untaxed] .o_l10n_do_ecf_itbis_notice")
            ),
            1,
        )

        self.website.show_line_subtotals_tax_selection = "tax_included"
        for url in (self.product_chair.website_url, "/shop", "/shop/cart"):
            self.assertNotIn(NOTICE, self._get(url).text, url)

        # Websites that are not DO websites never show it.
        self.assertEqual(
            self.website_us.show_line_subtotals_tax_selection, "tax_excluded"
        )
        self.assertFalse(self.website_us._l10n_do_ecf_ws_show_itbis_notice())
        self._use_website(self.website_us)
        self.assertNotIn(NOTICE, self._get("/shop").text)

    # ------------------------------------------------------------------
    # R12, R28
    # ------------------------------------------------------------------

    def test_r12_r28_rows_per_tax_group(self):
        """R12, R28, acceptance test 4: one row per tax group, the delivery and the
        total, on the cart and the payment step; no "Taxes" row."""
        customer = self._create_customer("Ana Prueba", "ana@cliente.test")
        order = self._create_cart(customer, [(self.product_chair, 2)])
        order.write(
            {
                "l10n_do_ecf_receipt_kind": "32",
                "l10n_do_ecf_receipt_partner_id": order.partner_invoice_id.id,
            }
        )
        self._open_session(order)
        for url in ("/shop/cart", "/shop/payment"):
            response = self._get(url)
            self.assertEqual(response.status_code, 200, url)
            rows = self._summary_rows(response.text)
            self.assertRow(rows, "ITBIS", "360.00")
            self.assertRow(rows, "Delivery", "200.00")
            self.assertRow(rows, "Total", "2,560.00")
            self.assertNotIn("Taxes", [label for label, _value in rows], url)
            # The Community row stays in the page, hidden, for the delivery script.
            tree = html.fromstring(response.text)
            hidden = css(tree, "div.o_cart_total tr[name=o_order_total_taxes]")
            self.assertTrue(hidden)
            self.assertIn("d-none", hidden[0].get("class"))

        order.order_line = [Command.create({"product_id": self.product_tip.id})]
        rows = self._summary_rows(self._get("/shop/payment").text)
        self.assertRow(rows, "ITBIS", "360.00")
        self.assertRow(rows, "Propina", "10.00")
        self.assertRow(rows, "Total", "2,670.00")

    def test_r12_delivery_update_values(self):
        """R12: changing the delivery method returns the tax group rows, so that the
        summary is redrawn with the new amounts."""
        customer = self._create_customer("Ana Prueba", "ana@cliente.test")
        order = self._create_cart(customer, [(self.product_chair, 2)])
        self._open_session(order)
        result = self.make_jsonrpc_request(
            "/shop/set_delivery_method", {"dm_id": str(self.carrier.id)}
        )
        rows_html = result["l10n_do_ecf_website_sale.tax_group_rows"]
        self.assertIn("ITBIS", rows_html)
        self.assertIn("360.00", rows_html)

    def test_r12_no_tax_shows_itbis_zero(self):
        """R12: an order without tax shows one row "ITBIS" with 0.00, also on the
        confirmation and portal pages."""
        untaxed = self._create_shop_product(
            "Producto exento", 500.0, self.env["account.tax"], kind="service"
        )
        customer = self._create_customer("Ana Prueba", "ana@cliente.test")
        order = self._create_cart(customer, [(untaxed, 1)])
        order.write(
            {
                "l10n_do_ecf_receipt_kind": "32",
                "l10n_do_ecf_receipt_partner_id": order.partner_invoice_id.id,
            }
        )
        session = self._open_session(order)
        rows = self._summary_rows(self._get("/shop/payment").text)
        self.assertRow(rows, "ITBIS", "0.00")
        self.assertRow(rows, "Total", "500.00")

        order.action_confirm()
        session["sale_last_order_id"] = order.id
        root.session_store.save(session)
        rows = self._summary_rows(self._get("/shop/confirmation").text)
        self.assertRow(rows, "ITBIS", "0.00")
        portal = self._get(
            f"/my/orders/{order.id}?access_token={order._portal_ensure_token()}"
        )
        self.assertEqual(portal.status_code, 200)
        tree = html.fromstring(portal.text)
        table = css(tree, "table[name=sale_order_totals_table]")[0]
        self.assertIn("ITBIS", table.text_content())
        self.assertIn("0.00", table.text_content())

    def test_r12_portal_rows_per_tax_group(self):
        """R12: the confirmation and portal pages show the ITBIS and Propina
        groups."""
        customer = self._create_customer("Ana Prueba", "ana@cliente.test")
        order = self._create_cart(
            customer, [(self.product_chair, 2), (self.product_tip, 1)]
        )
        order.action_confirm()
        session = self._open_session(None)
        session["sale_last_order_id"] = order.id
        root.session_store.save(session)
        rows = self._summary_rows(self._get("/shop/confirmation").text)
        self.assertRow(rows, "ITBIS", "360.00")
        self.assertRow(rows, "Propina", "10.00")
        self.assertNotIn("Taxes", [label for label, _value in rows])
        # The portal page uses Community's tax totals, already one row per group.
        portal = self._get(
            f"/my/orders/{order.id}?access_token={order._portal_ensure_token()}"
        )
        tree = html.fromstring(portal.text)
        text = " ".join(
            css(tree, "table[name=sale_order_totals_table]")[0].text_content().split()
        )
        self.assertIn("ITBIS", text)
        self.assertIn("360.00", text)
        self.assertIn("Propina", text)
        self.assertIn("10.00", text)
        self.assertNotIn("Taxes", text)

    def test_r12_other_websites_unchanged(self):
        """R12: websites that are not DO websites keep Community's "Taxes" row."""
        ana = self._create_customer("Ana Prueba", "ana@cliente.test")
        self._open_session(self._create_cart(ana, [(self.product_chair, 1)]))
        rows = self._summary_rows(self._get("/shop/cart").text)
        self.assertNotIn("Taxes", [label for label, _value in rows])
        self._use_website(self.website_us)
        customer = self._create_customer(
            "John Example",
            "john@example.test",
            country=self.country_us,
            company_id=self.company_us.id,
        )
        order = self._create_cart(
            customer, [(self.product_chair, 1)], website=self.website_us, carrier=False
        )
        self._open_session(order)
        rows = self._summary_rows(self._get("/shop/cart").text)
        self.assertIn("Taxes", [label for label, _value in rows])
        self.assertFalse(
            css(
                html.fromstring(self._get("/shop/cart").text),
                "tbody[name=l10n_do_ecf_tax_groups]",
            )
        )

    # ------------------------------------------------------------------
    # R13, R14
    # ------------------------------------------------------------------

    def test_r14_currency_warning(self):
        """R14, acceptance test 5: a warning in Website settings when the default
        pricelist of a DO website is not in DOP."""
        self.env.ref("base.group_user").write(
            {
                "implied_ids": [
                    Command.link(self.env.ref("product.group_product_pricelist").id)
                ]
            }
        )
        pricelist = self.env["product.pricelist"].create(
            {
                "name": "Precios tienda",
                "currency_id": self.dop.id,
                "website_id": self.website.id,
                "company_id": self.company.id,
                "selectable": True,
            }
        )
        self.public_partner.with_company(
            self.company
        ).property_product_pricelist = pricelist
        settings = self.env["res.config.settings"].create(
            {"website_id": self.website.id}
        )
        self.assertFalse(settings.l10n_do_ecf_price_currency_warning)

        pricelist.currency_id = self.usd
        settings = self.env["res.config.settings"].create(
            {"website_id": self.website.id}
        )
        self.assertEqual(
            settings.l10n_do_ecf_price_currency_warning,
            "Dominican law requires prices in pesos (RD$). "
            "This website's prices are in USD.",
        )
        # Websites that are not DO websites get no warning.
        settings = self.env["res.config.settings"].create(
            {"website_id": self.website_us.id}
        )
        self.assertFalse(settings.l10n_do_ecf_price_currency_warning)

    def test_r13_r33_usage_documents_setup(self):
        """R13, R33: USAGE.md explains tax included prices, wire transfers to
        Dominican accounts and the optional alternative-price module."""
        with file_open("l10n_do_ecf_website_sale/readme/USAGE.md") as usage:
            text = " ".join(usage.read().split())
        self.assertIn("website_sale_b2x_alt_price", text)
        self.assertIn("payment_custom", text)
        self.assertIn("Tax Included", text)
