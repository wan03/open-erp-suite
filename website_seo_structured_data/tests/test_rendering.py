# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import json

from lxml import html

from odoo.tests import HttpCase, tagged

from .common import StructuredDataCommon

LD_JSON = "application/ld+json"
# The template that renders this module's blocks (R41-R47).
OWN_TEMPLATE = "website_seo_structured_data.layout"
EVIL_NAME = 'Tienda "Ñ" & Co </script><script>x()</script>'


@tagged("post_install", "-at_install")
class TestRendering(StructuredDataCommon, HttpCase):
    """R41-R47 as served by the website, over HTTP. No call leaves the test
    server."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.setup_storefront_data()
        # Each website answers on its own host name of the test server.
        websites = cls.env["website"].search([])
        for website in websites:
            website.domain = f"inactive-{website.id}.test"
        cls.w1.domain = f"http://127.0.0.1:{cls.http_port()}"
        cls.w2.domain = f"http://localhost:{cls.http_port()}"

    def _get(self, website, path):
        # The server reads through its own cursor: write pending changes first.
        self.env.flush_all()
        response = self.url_open(website.domain + path)
        self.assertEqual(response.status_code, 200, path)
        return response.text

    def _blocks(self, page):
        """Parsed JSON of every structured-data block in the page `<head>`."""
        tree = html.fromstring(page)
        self.assertFalse(
            tree.xpath(f"//body//script[@type='{LD_JSON}']"),
            "R47: blocks are in the head",
        )
        return [
            json.loads(script.text)
            for script in tree.xpath(f"/html/head/script[@type='{LD_JSON}']")
        ]

    def _get_without_module(self, website, path):
        """The page as rendered without this module's template: what Community
        and the other installed modules put there. With `website_sale`, for
        example, every page carries a minimal Organization block (spec A.2),
        which `website_sale_seo` removes (R50), not this module."""
        template = self.env.ref(OWN_TEMPLATE)
        template.active = False
        try:
            return self._get(website, path)
        finally:
            template.active = True

    def _own_blocks(self, website, path):
        """The page, and the blocks in its `<head>` that come from this module
        (R43: "no block from this module"): every block of the page except
        those the page has without this module's template."""
        page = self._get(website, path)
        blocks = self._blocks(page)
        others = self._blocks(self._get_without_module(website, path))
        for block in others:
            self.assertIn(block, blocks, "the module removes no other block")
            blocks.remove(block)
        return page, blocks

    def _canonical(self, page):
        tree = html.fromstring(page)
        return tree.xpath("/html/head/link[@rel='canonical']/@href")[0]

    def test_at26_home_page_store_block(self):
        """AT-26 (R41, R44, R47): the home page head has exactly one Store block
        with the business data, in the HTML sent by the server."""
        self.setup_store_settings()
        page, blocks = self._own_blocks(self.w1, "/")
        stores = [block for block in blocks if block.get("@type") == "Store"]
        self.assertEqual(len(stores), 1)
        store = stores[0]
        base_url = self.w1.domain
        logo = f"{base_url}/web/image/website/{self.w1.id}/logo"
        self.assertEqual(store["name"], "Ejemplo Comercial SRL")
        self.assertEqual(store["url"], self._canonical(page))
        self.assertTrue(store["url"].startswith(base_url))
        self.assertEqual(store["logo"], logo)
        self.assertEqual(store["image"], logo)
        self.assertEqual(store["telephone"], "+1 809 555 0100")
        self.assertEqual(store["email"], "ventas@ejemplo.test")
        self.assertEqual(
            store["address"],
            {
                "@type": "PostalAddress",
                "streetAddress": "Calle Ficticia 10",
                "addressLocality": "Santo Domingo",
                "addressRegion": "Distrito Nacional",
                "addressCountry": "DO",
            },
        )
        self.assertEqual(store["taxID"], "130000001")
        self.assertEqual(
            store["sameAs"],
            ["https://facebook.com/ejemplo", "https://instagram.com/ejemplo"],
        )
        hours = store["openingHoursSpecification"]
        self.assertEqual(len(hours), 2)
        self.assertEqual(
            [
                (len(entry["dayOfWeek"]), entry["opens"], entry["closes"])
                for entry in hours
            ],
            [(5, "08:00", "18:00"), (1, "09:00", "13:00")],
        )
        self.assertEqual(hours[1]["dayOfWeek"], ["https://schema.org/Saturday"])
        self.assertEqual(store["priceRange"], "RD$$")
        self.assertEqual(store["geo"]["latitude"], 18.4861)
        self.assertEqual(store["geo"]["longitude"], -69.9312)
        self.assertEqual(
            store["hasMerchantReturnPolicy"],
            {
                "@type": "MerchantReturnPolicy",
                "applicableCountry": "DO",
                "returnPolicyCategory": (
                    "https://schema.org/MerchantReturnFiniteReturnWindow"
                ),
                "merchantReturnDays": 30,
                "returnFees": "https://schema.org/ReturnFeesCustomerResponsibility",
            },
        )

    def test_at28_website_block_per_language(self):
        """AT-28 (R41, R42): one WebSite block whose url is the home page's
        canonical URL, with the language prefix on the es_DO home page."""
        page, blocks = self._own_blocks(self.w1, "/")
        sites = [b for b in blocks if b.get("@type") == "WebSite"]
        self.assertEqual(len(sites), 1)
        self.assertEqual(sites[0]["name"], "Tienda Ejemplo")
        self.assertEqual(sites[0]["url"], self._canonical(page))

        prefix = f"/{self.lang_es_do.url_code}"
        page_es, blocks_es = self._own_blocks(self.w1, prefix)
        canonical_es = self._canonical(page_es)
        self.assertIn(prefix, canonical_es)
        sites_es = [b for b in blocks_es if b.get("@type") == "WebSite"]
        self.assertEqual(len(sites_es), 1)
        self.assertEqual(sites_es[0]["url"], canonical_es)
        business_es = [b for b in blocks_es if b.get("@type") == "Organization"]
        self.assertEqual(len(business_es), 1)
        self.assertEqual(business_es[0]["url"], canonical_es)

    def test_r41_homepage_url(self):
        """R41: the page set as the website's homepage URL carries the blocks
        too, and so does `/`."""
        self.w1.homepage_url = "/contactus"
        for path in ("/", "/contactus"):
            types = [b.get("@type") for b in self._own_blocks(self.w1, path)[1]]
            self.assertEqual(sorted(types), ["Organization", "WebSite"], path)

    def test_at29_other_pages_have_no_block(self):
        """AT-29 (R43): /contactus has no block from this module."""
        self.setup_store_settings()
        self.assertEqual(self._own_blocks(self.w1, "/contactus")[1], [])

    def test_at30_script_safe(self):
        """AT-30 (R45): a company name with markup is escaped inside the JSON,
        parses back exactly, and adds no script tag."""
        plain = self._get(self.w1, "/")
        self.company_do.name = EVIL_NAME
        # Community keeps public pages in its "templates" cache for up to an hour
        # and a company rename does not clear it (as for the footer's company
        # data); clear it to see the new name now.
        self.env.registry.clear_cache("templates")
        page, blocks = self._own_blocks(self.w1, "/")
        self.assertIn("\\u003c/script\\u003e", page)
        self.assertIn("\\u0026", page)
        self.assertNotIn("x()</script>", page)
        self.assertNotIn("<script>x()", page)
        business = [b for b in blocks if b.get("@type") == "Organization"]
        self.assertEqual(len(business), 1)
        self.assertEqual(business[0]["name"], EVIL_NAME)
        self.assertEqual(page.count("<script"), plain.count("<script"))
        # One script tag per block (R45): as many as without the module's
        # template, plus one per block of this module.
        self.assertEqual(len(blocks), 2)
        without = self._get_without_module(self.w1, "/")
        self.assertEqual(page.count("<script"), without.count("<script") + 2)
        self.assertEqual(
            page.count(f'type="{LD_JSON}"'), without.count(f'type="{LD_JSON}"') + 2
        )

    def test_r41_hours_change_shows_at_once(self):
        """R40, R41: a change of opening hours is on the home page at once,
        although Community caches public pages."""
        self.w1.seo_business_type = "Store"

        # Not _own_blocks(): archiving the template would clear the cache this
        # test is about. No other module renders a Store block.
        def store_block():
            page = self._get(self.w1, "/")
            stores = [b for b in self._blocks(page) if b.get("@type") == "Store"]
            self.assertEqual(len(stores), 1)
            return stores[0]

        business = store_block()
        self.assertNotIn("openingHoursSpecification", business)
        self.env["website.business.hours"].create(
            {
                "website_id": self.w1.id,
                "day_of_week": "6",
                "opens": 9.0,
                "closes": 12.0,
            }
        )
        hours = store_block()["openingHoursSpecification"]
        self.assertEqual(hours[0]["dayOfWeek"], ["https://schema.org/Sunday"])
        self.w1.seo_opening_hours_ids.closes = 13.0
        hours = store_block()["openingHoursSpecification"]
        self.assertEqual(hours[0]["closes"], "13:00")
        self.w1.seo_opening_hours_ids.unlink()
        business = store_block()
        self.assertNotIn("openingHoursSpecification", business)

    def test_at31_second_website(self):
        """AT-31 (R46): W2 (Company US, Organization, no hours) shows Example
        Inc's data only."""
        self.setup_store_settings()
        page, blocks = self._own_blocks(self.w2, "/")
        self.assertNotIn("Ejemplo", page)
        business = [b for b in blocks if b.get("@type") == "Organization"]
        self.assertEqual(len(business), 1)
        self.assertEqual(business[0]["name"], "Example Inc")
        self.assertTrue(business[0]["url"].startswith(self.w2.domain))
        for key in (
            "openingHoursSpecification",
            "priceRange",
            "geo",
            "hasMerchantReturnPolicy",
            "taxID",
            "telephone",
            "address",
            "sameAs",
        ):
            self.assertNotIn(key, business[0])
        site = [b for b in blocks if b.get("@type") == "WebSite"]
        self.assertEqual(site[0]["name"], "Example Shop")
