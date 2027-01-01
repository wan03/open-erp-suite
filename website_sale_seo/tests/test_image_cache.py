# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re
from unittest.mock import patch

from odoo.tests import new_test_user, tagged
from odoo.tools.misc import limited_field_access_token

from ..controllers.binary import WebsiteSaleSeoBinary
from .common import WebsiteSaleSeoCase, make_png

PUBLIC = "public, max-age=31536000, immutable"


@tagged("post_install", "-at_install")
class TestImageCache(WebsiteSaleSeoCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.ref("website_sale.products_list_view").active = False
        cls.portal_user = new_test_user(
            cls.env,
            login="cliente_portal",
            password="cliente_portal",
            groups="base.group_portal",
            name="Cliente Portal",
        )
        cls.other_website = cls.env["website"].create(
            {"name": "Otra Tienda", "company_id": cls.company.id}
        )

    def unique(self, record, field="image_1920"):
        src = self.env["website"].image_url(record, field)
        return re.search(r"unique=([^&]+)", src).group(1)

    def image_url(self, record, field):
        unique = self.unique(record)
        return f"/web/image/{record._name}/{record.id}/{field}?unique={unique}"

    def cache_control(self, url):
        response = self.url_open(url)
        self.assertEqual(response.status_code, 200, url)
        return response.headers.get("Cache-Control", "")

    def token_url(self, record, field, unique=True):
        """The image URL with a valid access_token, as Community signs it."""
        token = limited_field_access_token(record, field, scope="binary")
        url = f"/web/image/{record._name}/{record.id}/{field}?access_token={token}"
        if unique:
            url += f"&unique={self.unique(record)}"
        return url

    def module_off_cache_control(self, url):
        """The Cache-Control header Community sends when both module rules are off."""
        with (
            patch.object(
                WebsiteSaleSeoBinary,
                "_website_sale_seo_is_shared_image",
                autospec=True,
                return_value=False,
            ),
            patch.object(
                WebsiteSaleSeoBinary,
                "_website_sale_seo_must_stay_private",
                autospec=True,
                return_value=False,
            ) as rule,
        ):
            cache = self.cache_control(url)
        self.assertTrue(rule.called, url)
        return cache

    def assert_public(self, url):
        cache = self.cache_control(url)
        for directive in ("public", "max-age=31536000", "immutable"):
            self.assertIn(directive, cache, url)
        self.assertNotIn("private", cache, url)

    def community_cache_control(self, url):
        """The Cache-Control header Community alone sends for this URL.

        The module's rule is switched off, so the response is Community's whatever
        its version does for this URL.
        """
        with patch.object(
            WebsiteSaleSeoBinary,
            "_website_sale_seo_is_shared_image",
            autospec=True,
            return_value=False,
        ) as rule:
            cache = self.cache_control(url)
        self.assertTrue(rule.called, url)
        return cache

    def assert_community_headers(self, url):
        """The module's rule refuses the URL and leaves Community's headers."""
        original = WebsiteSaleSeoBinary._website_sale_seo_is_shared_image
        answers = []

        def spy(controller, *args):
            answers.append(original(controller, *args))
            return answers[-1]

        with patch.object(
            WebsiteSaleSeoBinary, "_website_sale_seo_is_shared_image", spy
        ):
            cache = self.cache_control(url)
        self.assertEqual(answers, [False], url)
        self.assertEqual(cache, self.community_cache_control(url), url)
        return cache

    def assert_not_public(self, url):
        cache = self.cache_control(url)
        self.assertNotIn("public", cache, url)
        return cache

    def assert_private(self, url):
        """R61: the response is private, whatever Community would send."""
        cache = self.assert_not_public(url)
        self.assertIn("private", cache, url)
        return cache

    def test_r60_grid_image_and_logo(self):
        """R60, test 41: the grid image URL and the logo URL are public."""
        slug = self.env["ir.http"]._slug(self.category)
        tree = self.get_tree(f"/shop/category/{slug}")
        srcs = [
            img.get("src")
            for img in tree.xpath('//img[contains(@class, "oe_product_image_img")]')
            if img.xpath("ancestor::a[1]/@title") == [self.p1.name]
        ]
        self.assertEqual(len(srcs), 1)
        self.assertIn("/image_512/", srcs[0])
        self.assertEqual(self.cache_control(srcs[0]), PUBLIC)
        logo = tree.xpath('//header//a[contains(@class, "navbar-brand")]//img')[0]
        self.assertIn("unique=", logo.get("src"))
        self.assertEqual(self.cache_control(logo.get("src")), PUBLIC)

    def test_r60_records_and_fields(self):
        """R60: every listed image field of every listed model can be public."""
        variant = self.p1.product_variant_id
        extra = self.env["product.image"].create(
            {
                "name": "Vista lateral",
                "image_1920": make_png((7, 8, 9)),
                "product_tmpl_id": self.p1.id,
            }
        )
        variant_image = self.env["product.image"].create(
            {
                "name": "Vista de la variante",
                "image_1920": make_png((9, 8, 7)),
                "product_variant_id": variant.id,
            }
        )
        self.category.image_1920 = make_png((3, 3, 3))
        self.website.favicon = make_png((5, 5, 5), size=(32, 32))
        for field in (
            "image_1920",
            "image_1024",
            "image_512",
            "image_256",
            "image_128",
        ):
            for record in (self.p1, variant, extra, variant_image, self.category):
                self.assert_public(self.image_url(record, field))
        for field in ("logo", "favicon"):
            self.assert_public(self.image_url(self.website, field))
        # A URL with a size suffix and a filename is still the same field.
        unique = self.unique(self.p1)
        self.assert_public(
            f"/web/image/product.template/{self.p1.id}/image_512/300x300/silla?unique={unique}"
        )

    def test_r61_unpublished(self):
        """R61, test 42: an unpublished product's URL is private."""
        url = self.image_url(self.p1, "image_512")
        self.assert_public(url)
        self.p1.is_published = False
        self.assert_private(url)
        self.assert_private(self.image_url(self.p1.product_variant_id, "image_512"))
        extra = self.env["product.image"].create(
            {
                "name": "Vista lateral",
                "image_1920": make_png((7, 8, 9)),
                "product_tmpl_id": self.p1.id,
            }
        )
        self.assert_private(self.image_url(extra, "image_512"))
        # Without unique or with nocache, R60 does not apply, but R61 still does.
        self.assert_private(f"/web/image/product.template/{self.p1.id}/image_512")
        self.assert_private(f"{url}&nocache=1")

    def test_r61_logged_in(self):
        """R61, test 42: a logged-in portal user gets private responses."""
        url = self.image_url(self.p1, "image_512")
        self.authenticate("cliente_portal", "cliente_portal")
        cache = self.assert_not_public(url)
        self.assertIn("private", cache)

    def test_r61_no_unique(self):
        """R61, test 42: without unique, Community's headers are kept."""
        cache = self.assert_not_public(
            f"/web/image/product.template/{self.p1.id}/image_512"
        )
        self.assertNotIn("immutable", cache)

    def test_r61_other_website(self):
        """R61: a record of another website, or that website's logo, stays private."""
        self.p2.website_id = self.other_website
        self.assert_private(self.image_url(self.p2, "image_512"))
        self.other_website.logo = make_png((1, 1, 1))
        self.assert_private(self.image_url(self.other_website, "logo"))
        self.category.website_id = self.other_website
        self.category.image_1920 = make_png((3, 3, 3))
        self.assert_private(self.image_url(self.category, "image_512"))

    def test_r61_logged_in_every_listed_image(self):
        """R61: a logged-in user gets private responses for R60's other images."""
        self.authenticate("cliente_portal", "cliente_portal")
        for record, field in (
            (self.p1.product_variant_id, "image_256"),
            (self.website, "logo"),
        ):
            self.assert_private(self.image_url(record, field))

    def test_r61_other_fields(self):
        """R60: fields outside the list keep Community's headers.

        The module leaves these responses exactly as Community sends them. Whether
        Community itself marks them public depends on its version, so the test
        compares with Community's own answer rather than with a fixed header.
        """
        partner = self.company.partner_id
        partner.image_1920 = make_png((2, 2, 2))
        self.assert_community_headers(self.image_url(partner, "image_512"))
        variant = self.p1.product_variant_id
        variant.write({"image_variant_1920": make_png((2, 4, 6))})
        for field in ("image_variant_1920", "image_variant_512"):
            self.assert_community_headers(self.image_url(variant, field))

    def test_r61_access_token_unpublished(self):
        """R61 (#175): an unpublished product's image stays private with a token.

        The token is valid, so the real image is sent rather than the placeholder.
        With ``unique``, Community alone would mark the response public for a year.
        """
        self.p1.is_published = False
        # The self-order screens of the point of sale show their products'
        # images to everyone: this product is not on them.
        if "self_order_available" in self.p1._fields:
            self.p1.self_order_available = False
        placeholder = self.url_open(self.image_url(self.p1, "image_512")).content
        for url in (
            self.token_url(self.p1, "image_512"),
            self.token_url(self.p1.product_variant_id, "image_256"),
        ):
            self.assertNotEqual(self.url_open(url).content, placeholder, url)
            community = self.module_off_cache_control(url)
            for directive in ("public", "max-age=31536000"):
                self.assertIn(directive, community, url)
            self.assert_private(url)
        # Without unique, R60 does not apply, but R61 still does.
        url = self.token_url(self.p1, "image_512", unique=False)
        self.assertNotEqual(self.url_open(url).content, placeholder, url)
        self.assert_private(url)

    def test_r61_access_token_logged_in_and_other_website(self):
        """R61 (#175): a token does not make public what R61 keeps private."""
        self.p2.website_id = self.other_website
        self.assert_private(self.token_url(self.p2, "image_512"))
        self.authenticate("cliente_portal", "cliente_portal")
        self.assert_private(self.token_url(self.p1, "image_512"))
        self.assert_private(self.token_url(self.website, "logo"))

    def test_r60_access_token_published(self):
        """R60 (#175): outside R61's cases, a token keeps the usual headers."""
        # With unique, R60 applies as it does without a token.
        url = self.token_url(self.p1, "image_512")
        self.assertEqual(self.cache_control(url), PUBLIC)
        # Without unique, R60 does not apply and Community's headers are kept.
        url = self.token_url(self.p1, "image_512", unique=False)
        self.assertEqual(self.cache_control(url), self.module_off_cache_control(url))
