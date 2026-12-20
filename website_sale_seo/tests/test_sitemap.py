# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from unittest.mock import patch

from lxml import etree

from odoo.fields import Command
from odoo.tests import tagged

from odoo.addons.website.models.website import Website as WebsiteBase

from .common import WebsiteSaleSeoCase

NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


@tagged("post_install", "-at_install")
class TestSitemap(WebsiteSaleSeoCase):
    def get_sitemap(self):
        """Return {path: lastmod or None} of /sitemap.xml, its 12 h cache cleared."""
        self.env["ir.attachment"].sudo().search(
            [("url", "=like", "/sitemap-%"), ("type", "=", "binary")]
        ).unlink()
        response = self.url_open("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        root = etree.fromstring(response.content)
        entries = {}
        base = self.base_url()
        for url in root.xpath("//s:url", namespaces=NS):
            loc = url.xpath("s:loc/text()", namespaces=NS)[0]
            lastmod = url.xpath("s:lastmod/text()", namespaces=NS)
            entries[loc.removeprefix(base)] = lastmod[0] if lastmod else None
        return entries

    def set_write_date(self, records, value):
        self.env.flush_all()
        self.env.cr.execute(
            f"UPDATE {records._table} SET write_date = %s WHERE id IN %s",  # noqa: S608 pylint: disable=sql-injection
            (value, tuple(records.ids)),
        )
        records.invalidate_recordset(["write_date"])

    def test_r54_product_lastmod(self):
        """R54, test 36: a product's lastmod is its latest template or variant date."""
        self.p1.name = "Silla Ejemplo Plus"
        self.set_write_date(self.p1, "2026-11-30 15:00:00")
        self.set_write_date(self.p1.product_variant_ids, "2026-11-02 10:00:00")
        # P2: the variant was written after the template.
        self.set_write_date(self.p2, "2026-10-01 08:00:00")
        self.set_write_date(self.p2.product_variant_ids, "2026-11-15 23:30:00")
        entries = self.get_sitemap()
        self.assertEqual(entries[self.p1.website_url], "2026-11-30")
        self.assertEqual(entries[self.p2.website_url], "2026-11-15")
        published = self.env["product.template"].search(
            self.website.sale_product_domain()
        )
        product_paths = {p.website_url for p in published}
        listed = product_paths & set(entries)
        self.assertIn(self.p3.website_url, listed)
        for path in listed:
            self.assertTrue(entries[path], f"{path} has no lastmod")

    def test_r54_archived_variant_ignored(self):
        """R54: only the published (active) variants count."""
        self.env.ref("base.group_user").implied_ids += self.env.ref(
            "product.group_product_variant"
        )
        attribute = self.env["product.attribute"].create(
            {
                "name": "Acabado",
                "create_variant": "always",
                "value_ids": [
                    Command.create({"name": "Roble"}),
                    Command.create({"name": "Pino"}),
                ],
            }
        )
        self.p1.attribute_line_ids = [
            Command.create(
                {
                    "attribute_id": attribute.id,
                    "value_ids": [Command.set(attribute.value_ids.ids)],
                }
            )
        ]
        active, archived = self.p1.product_variant_ids
        archived.active = False
        self.set_write_date(self.p1, "2026-11-01 12:00:00")
        self.set_write_date(active, "2026-11-03 12:00:00")
        self.set_write_date(archived, "2026-11-29 12:00:00")
        entries = self.get_sitemap()
        self.assertEqual(entries[self.p1.website_url], "2026-11-03")

    def test_r54_category_lastmod(self):
        """R54: a category URL carries the category's write date."""
        self.set_write_date(self.category, "2026-11-20 06:00:00")
        entries = self.get_sitemap()
        slug = self.env["ir.http"]._slug(self.category)
        self.assertEqual(entries[f"/shop/category/{slug}"], "2026-11-20")

    def test_r55_website_info_left_out(self):
        """R55, test 37: /website/info is not in the sitemap; other entries stay."""
        self.env.ref("website.website_info").active = True
        self.env.ref("website.show_website_info").active = True
        self.assertEqual(self.url_open("/website/info").status_code, 200)
        entries = self.get_sitemap()
        self.assertNotIn("/website/info", entries)
        self.assertIn("/shop", entries)
        self.assertIn("/", entries)

    def test_r55_blog_feeds_left_out(self):
        """R55, test 37: blog feed URLs are not in the sitemap.

        website_blog is not a dependency, so its routes are faked by adding feed
        entries to what Community enumerates.
        """
        original = WebsiteBase._enumerate_pages

        def enumerate_with_feeds(website, query_string=None, force=False):
            yield from original(website, query_string=query_string, force=force)
            yield {"loc": "/blog/noticias-1"}
            yield {"loc": "/blog/noticias-1/feed"}
            yield {"loc": "/blog/ofertas-2/feed"}

        with patch.object(WebsiteBase, "_enumerate_pages", enumerate_with_feeds):
            entries = self.get_sitemap()
        self.assertIn("/blog/noticias-1", entries)
        self.assertFalse([path for path in entries if path.endswith("/feed")])

    def test_r55_link_search_unchanged(self):
        """R55: only the sitemap is filtered; the editor's page search is not."""
        self.env.ref("website.website_info").active = True
        self.env.ref("website.show_website_info").active = True
        locs = [
            page["loc"]
            for page in self.website._enumerate_pages(
                query_string="/website/info", force=True
            )
        ]
        self.assertIn("/website/info", locs)
