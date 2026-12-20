# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re

from odoo.fields import Command
from odoo.tests import tagged

from .common import WebsiteSaleSeoCase, make_png

GRID_IMG = '//img[contains(concat(" ", @class, " "), " oe_product_image_img ")]'
CAROUSEL_IMG = (
    '//*[@id="o-carousel-product"]//div[contains(@class, "carousel-item")]'
    '//img[contains(@class, "product_detail_img")]'
)


def tile_name(img):
    """Name of the product whose shop tile holds ``img``."""
    return img.xpath("ancestor::a[1]/@title")[0]


@tagged("post_install", "-at_install")
class TestImageLoading(WebsiteSaleSeoCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Eight published products in one category, in a known order.
        cls.grid_products = cls.p1 | cls.p2
        for index in range(6):
            cls.grid_products |= cls.env["product.template"].create(
                {
                    "name": f"Producto {index + 3}",
                    "list_price": 10.0 + index,
                    "is_published": True,
                    "image_1920": make_png((index * 30, 90, 120)),
                    "public_categ_ids": [Command.set(cls.category.ids)],
                    "website_sequence": 10 + index,
                }
            )
        cls.p3.public_categ_ids = [Command.clear()]
        slug = cls.env["ir.http"]._slug(cls.category)
        cls.category_url = f"/shop/category/{slug}"
        cls.env.ref("website_sale.products_list_view").active = False

    def grid_images(self, url=None):
        images = self.get_tree(url or self.category_url).xpath(GRID_IMG)
        self.assertEqual(len(images), 8)
        return images

    def test_r56_first_images_eager(self):
        """R56, test 38: the first 4 grid images are eager, the first has priority."""
        self.assertEqual(self.website.shop_images_loaded_first, 4)
        images = self.grid_images()
        self.assertEqual(
            [img.get("loading") for img in images], ["eager"] * 4 + ["lazy"] * 4
        )
        self.assertEqual(
            [img.get("fetchpriority") for img in images], ["high"] + [None] * 7
        )
        # Page order follows the products' order.
        self.assertEqual(tile_name(images[0]), self.p1.name)

    def test_r56_setting_zero(self):
        """R56, test 38: with the setting at 0, all images are lazy."""
        self.website.shop_images_loaded_first = 0
        images = self.grid_images()
        self.assertEqual({img.get("loading") for img in images}, {"lazy"})
        self.assertFalse([img for img in images if img.get("fetchpriority")])

    def test_r56_setting_range(self):
        """R56: "Images loaded first" accepts 0 to 12."""
        from odoo.exceptions import ValidationError

        self.website.shop_images_loaded_first = 12
        for value in (-1, 13):
            with self.assertRaises(ValidationError):
                self.website.shop_images_loaded_first = value
                self.env.flush_all()

    def test_r56_list_layout_unchanged(self):
        """R56, R59: list layout keeps Community's image attributes."""
        self.env.ref("website_sale.products_list_view").active = True
        images = self.grid_images()
        self.assertEqual({img.get("loading") for img in images}, {"lazy"})
        for img in images:
            self.assertIn("/image_1024/", img.get("src"))
            self.assertIsNone(img.get("srcset"))
            self.assertIsNone(img.get("fetchpriority"))

    def test_r56_shop_page(self):
        """R56: /shop gets the same loading order as category pages."""
        images = self.get_tree("/shop").xpath(GRID_IMG)
        self.assertGreaterEqual(len(images), 4)
        self.assertEqual(images[0].get("fetchpriority"), "high")
        self.assertEqual([img.get("loading") for img in images[:4]], ["eager"] * 4)

    def test_r57_product_page_main_image(self):
        """R57, test 39: the first carousel image is eager, the others stay lazy."""
        self.p1.product_template_image_ids = [
            Command.create(
                {"name": "Vista lateral", "image_1920": make_png((1, 2, 3))}
            ),
            Command.create(
                {"name": "Vista trasera", "image_1920": make_png((4, 5, 6))}
            ),
        ]
        tree = self.get_tree(self.p1.website_url)
        carousel = tree.xpath(CAROUSEL_IMG)
        self.assertEqual(len(carousel), 3)
        self.assertEqual(carousel[0].get("loading"), "eager")
        self.assertEqual(carousel[0].get("fetchpriority"), "high")
        for img in carousel[1:]:
            self.assertEqual(img.get("loading"), "lazy")
            self.assertIsNone(img.get("fetchpriority"))
        # Thumbnails and every other image of the page stay lazy, apart from
        # the header logo (R58).
        others = [
            img
            for img in tree.xpath("//img")
            if img not in carousel and not img.xpath("ancestor::header")
        ]
        self.assertTrue(others)
        for img in others:
            self.assertEqual(img.get("loading"), "lazy", img.get("src"))
        # The product page keeps its image URLs (R59).
        self.assertIn("/image_1024/", carousel[0].get("src"))

    def test_r57_single_image(self):
        """R57: a product with one image has that image eager."""
        tree = self.get_tree(self.p1.website_url)
        images = tree.xpath('//img[contains(@class, "product_detail_img")]')
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0].get("loading"), "eager")
        self.assertEqual(images[0].get("fetchpriority"), "high")

    def test_r58_logos(self):
        """R58, test 39: the header logo is eager, the footer logo lazy."""
        self.env.ref("website.template_footer_centered").active = True
        tree = self.get_tree(self.p1.website_url)
        header_logos = tree.xpath('//header//a[contains(@class, "navbar-brand")]//img')
        self.assertTrue(header_logos)
        for img in header_logos:
            self.assertIn("/website/", img.get("src"))
            self.assertEqual(img.get("loading"), "eager")
        footer_logos = tree.xpath('//footer//*[contains(@class, "o_footer_logo")]//img')
        self.assertTrue(footer_logos)
        for img in footer_logos:
            self.assertEqual(img.get("loading"), "lazy")

    def test_r59_srcset_and_sizes(self):
        """R59, test 40: grid images use image_512, a srcset and sizes."""
        self.p2.website_size_x = 2
        images = self.grid_images()
        by_name = {tile_name(img): img for img in images}
        img = by_name[self.p1.name]
        src = img.get("src")
        self.assertIn("/image_512/", src)
        holder = re.search(r"^/web/image/([\w.]+/\d+)/", src).group(1)
        unique = re.search(r"unique=([^&]+)", src).group(1)
        entries = [entry.strip().split(" ") for entry in img.get("srcset").split(",")]
        self.assertEqual([width for _url, width in entries], ["256w", "512w", "1024w"])
        for (url, _width), field in zip(
            entries, ("image_256", "image_512", "image_1024"), strict=True
        ):
            self.assertIn(f"/web/image/{holder}/{field}/", url)
            self.assertIn(f"unique={unique}", url)
        self.assertEqual(
            img.get("sizes"), "(min-width: 992px) calc(100vw * 1 / 4), 50vw"
        )
        self.assertEqual(
            by_name[self.p2.name].get("sizes"),
            "(min-width: 992px) calc(100vw * 2 / 4), 50vw",
        )

    def test_r59_srcset_follows_cdn(self):
        """R59: with a CDN, the srcset URLs use the CDN as src does."""
        self.website.write(
            {"cdn_activated": True, "cdn_url": "https://cdn.ejemplo.test"}
        )
        img = self.grid_images()[0]
        self.assertTrue(
            img.get("src").startswith("https://cdn.ejemplo.test/web/image/")
        )
        urls = [entry.strip().split(" ")[0] for entry in img.get("srcset").split(",")]
        self.assertEqual(len(urls), 3)
        for url in urls:
            self.assertTrue(url.startswith("https://cdn.ejemplo.test/web/image/"), url)

    def test_r59_width_capped(self):
        """R59: the grid width is capped at the products per row."""
        self.website.shop_ppr = 2
        self.p2.website_size_x = 4
        images = self.grid_images()
        sizes = {img.get("sizes") for img in images}
        self.assertEqual(
            sizes,
            {
                "(min-width: 992px) calc(100vw * 1 / 2), 50vw",
                "(min-width: 992px) calc(100vw * 2 / 2), 50vw",
            },
        )

    def test_r64_edit_mode(self):
        """R64, test 43: in edit mode the images keep Community's attributes."""
        self.authenticate("admin", "admin")
        images = self.grid_images(self.category_url + "?enable_editor=1")
        for img in images:
            self.assertIsNone(img.get("fetchpriority"))
            self.assertIsNone(img.get("srcset"))
            self.assertIn("/image_1024/", img.get("src"))
            self.assertEqual(img.get("loading"), "lazy")
        tree = self.get_tree(self.p1.website_url + "?enable_editor=1")
        for img in tree.xpath('//img[contains(@class, "product_detail_img")]'):
            self.assertIsNone(img.get("fetchpriority"))
            self.assertEqual(img.get("loading"), "lazy")
