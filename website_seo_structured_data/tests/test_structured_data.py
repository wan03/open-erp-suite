# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import TransactionCase, tagged

from .common import StructuredDataCommon

HOME = "https://tienda.example.test/"


def _walk(value):
    """Every value of a parsed JSON document, nested ones included."""
    yield value
    if isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


@tagged("post_install", "-at_install")
class TestStructuredData(StructuredDataCommon, TransactionCase):
    """R41, R42, R44, R46: the content of the blocks, built from the website and
    its company."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.setup_storefront_data()

    def _blocks(self, website, home_url=HOME):
        blocks = website._seo_structured_data_blocks(home_url)
        self.assertEqual(len(blocks), 2)
        business, site = blocks
        for value in _walk(blocks):
            self.assertNotIn(value, ("", None, [], {}), "R44: no empty values")
        return business, site

    def test_r41_store(self):
        """AT-26 (R41, R44): every property of the Store block."""
        self.setup_store_settings()
        business, _site = self._blocks(self.w1)
        logo = f"{self.w1.get_base_url()}/web/image/website/{self.w1.id}/logo"
        self.assertEqual(
            business,
            {
                "@context": "https://schema.org",
                "@type": "Store",
                "name": "Ejemplo Comercial SRL",
                "url": HOME,
                "logo": logo,
                "image": logo,
                "telephone": "+1 809 555 0100",
                "email": "ventas@ejemplo.test",
                "address": {
                    "@type": "PostalAddress",
                    "streetAddress": "Calle Ficticia 10",
                    "addressLocality": "Santo Domingo",
                    "addressRegion": "Distrito Nacional",
                    "addressCountry": "DO",
                },
                "taxID": "130000001",
                "sameAs": [
                    "https://facebook.com/ejemplo",
                    "https://instagram.com/ejemplo",
                ],
                "openingHoursSpecification": [
                    {
                        "@type": "OpeningHoursSpecification",
                        "dayOfWeek": [
                            "https://schema.org/Monday",
                            "https://schema.org/Tuesday",
                            "https://schema.org/Wednesday",
                            "https://schema.org/Thursday",
                            "https://schema.org/Friday",
                        ],
                        "opens": "08:00",
                        "closes": "18:00",
                    },
                    {
                        "@type": "OpeningHoursSpecification",
                        "dayOfWeek": ["https://schema.org/Saturday"],
                        "opens": "09:00",
                        "closes": "13:00",
                    },
                ],
                "priceRange": "RD$$",
                "geo": {
                    "@type": "GeoCoordinates",
                    "latitude": 18.4861,
                    "longitude": -69.9312,
                },
                "hasMerchantReturnPolicy": {
                    "@type": "MerchantReturnPolicy",
                    "applicableCountry": "DO",
                    "returnPolicyCategory": (
                        "https://schema.org/MerchantReturnFiniteReturnWindow"
                    ),
                    "merchantReturnDays": 30,
                    "returnFees": "https://schema.org/ReturnFeesCustomerResponsibility",
                },
            },
        )

    def test_r41_address_parts(self):
        """R41: street and street2 joined by ", "; zip as postalCode."""
        self.company_do.write({"street2": "Local 3", "zip": "10101"})
        business, _site = self._blocks(self.w1)
        self.assertEqual(
            business["address"],
            {
                "@type": "PostalAddress",
                "streetAddress": "Calle Ficticia 10, Local 3",
                "addressLocality": "Santo Domingo",
                "addressRegion": "Distrito Nacional",
                "postalCode": "10101",
                "addressCountry": "DO",
            },
        )

    def test_r41_no_address_without_street_and_city(self):
        """R41: no address at all if the company has no street and no city."""
        self.company_do.write({"street": False, "city": False})
        business, _site = self._blocks(self.w1)
        self.assertNotIn("address", business)
        self.company_do.write({"city": "Santiago"})
        business, _site = self._blocks(self.w1)
        self.assertEqual(business["address"]["addressLocality"], "Santiago")
        self.assertNotIn("streetAddress", business["address"])

    def test_r41_tax_id_digits_only_for_do(self):
        """R41: taxID is digits only for DO companies, as entered otherwise."""
        self.company_do.vat = "1-30-00000-1"
        business, _site = self._blocks(self.w1)
        self.assertEqual(business["taxID"], "130000001")
        self.company_us.vat = "12-3456789"
        business, _site = self._blocks(self.w2)
        self.assertEqual(business["taxID"], "12-3456789")

    def test_r41_social_links_order(self):
        """R41: sameAs lists the non-empty social links in the spec's order."""
        self.w1.write(
            {
                "social_discord": "https://discord.example.test/e",
                "social_tiktok": "https://tiktok.example.test/e",
                "social_instagram": "https://instagram.example.test/e",
                "social_youtube": "https://youtube.example.test/e",
                "social_linkedin": "https://linkedin.example.test/e",
                "social_github": "https://github.example.test/e",
                "social_facebook": "https://facebook.example.test/e",
                "social_twitter": "https://x.example.test/e",
            }
        )
        business, _site = self._blocks(self.w1)
        self.assertEqual(
            business["sameAs"],
            [
                "https://x.example.test/e",
                "https://facebook.example.test/e",
                "https://github.example.test/e",
                "https://linkedin.example.test/e",
                "https://youtube.example.test/e",
                "https://instagram.example.test/e",
                "https://tiktok.example.test/e",
                "https://discord.example.test/e",
            ],
        )

    def test_r41_no_logo(self):
        """R41: no logo or image when the website has no logo."""
        self.w1.logo = False
        business, _site = self._blocks(self.w1)
        self.assertNotIn("logo", business)
        self.assertNotIn("image", business)

    def test_at27_organization_has_no_local_properties(self):
        """AT-27 (R41): an Organization block has no hours, price range or geo,
        even when they are set."""
        self.setup_store_settings()
        self.w1.seo_business_type = "Organization"
        business, _site = self._blocks(self.w1)
        self.assertEqual(business["@type"], "Organization")
        for key in ("openingHoursSpecification", "priceRange", "geo"):
            self.assertNotIn(key, business)
        self.assertIn("hasMerchantReturnPolicy", business)
        self.w1.seo_business_type = "OnlineStore"
        business, _site = self._blocks(self.w1)
        for key in ("openingHoursSpecification", "priceRange", "geo"):
            self.assertNotIn(key, business)

    def test_r41_local_types(self):
        """R41: every local type gets the LocalBusiness properties."""
        self.setup_store_settings()
        for business_type in (
            "LocalBusiness",
            "Restaurant",
            "ProfessionalService",
            "HomeAndConstructionBusiness",
            "AutoRepair",
            "BeautySalon",
            "MedicalClinic",
            "Dentist",
            "LegalService",
            "RealEstateAgent",
            "TravelAgency",
            "LodgingBusiness",
        ):
            self.w1.seo_business_type = business_type
            business, _site = self._blocks(self.w1)
            self.assertEqual(business["@type"], business_type)
            self.assertIn("openingHoursSpecification", business)
            self.assertEqual(business["priceRange"], "RD$$")
            self.assertIn("geo", business)

    def test_r41_hours_grouped_by_times(self):
        """R41: one entry per distinct (opens, closes) pair; several lines on
        one day; minutes as HH:MM."""
        self.w1.write(
            {
                "seo_business_type": "Restaurant",
                "seo_opening_hours_ids": [
                    (0, 0, {"day_of_week": "6", "opens": 12.0, "closes": 15.5}),
                    (0, 0, {"day_of_week": "0", "opens": 12.0, "closes": 15.5}),
                    (0, 0, {"day_of_week": "0", "opens": 19.25, "closes": 23.75}),
                    (0, 0, {"day_of_week": "4", "opens": 19.25, "closes": 23.75}),
                ],
            }
        )
        business, _site = self._blocks(self.w1)
        self.assertEqual(
            business["openingHoursSpecification"],
            [
                {
                    "@type": "OpeningHoursSpecification",
                    "dayOfWeek": [
                        "https://schema.org/Monday",
                        "https://schema.org/Sunday",
                    ],
                    "opens": "12:00",
                    "closes": "15:30",
                },
                {
                    "@type": "OpeningHoursSpecification",
                    "dayOfWeek": [
                        "https://schema.org/Monday",
                        "https://schema.org/Friday",
                    ],
                    "opens": "19:15",
                    "closes": "23:45",
                },
            ],
        )

    def test_r41_geo(self):
        """R41: geo needs both coordinates non-zero, rounded to 6 decimals."""
        self.w1.seo_business_type = "Store"
        partner = self.company_do.partner_id
        partner.write({"partner_latitude": 18.4861236, "partner_longitude": 0.0})
        business, _site = self._blocks(self.w1)
        self.assertNotIn("geo", business)
        partner.write({"partner_longitude": -69.9312344})
        business, _site = self._blocks(self.w1)
        self.assertEqual(
            business["geo"],
            {"@type": "GeoCoordinates", "latitude": 18.486124, "longitude": -69.931234},
        )

    def test_r41_return_policies(self):
        """R41: the merchant return policy for each kind of returns."""
        business, _site = self._blocks(self.w1)
        self.assertNotIn("hasMerchantReturnPolicy", business)
        self.w1.write(
            {
                "seo_return_policy": "finite",
                "seo_return_days": 15,
                "seo_return_fees": "free",
            }
        )
        business, _site = self._blocks(self.w1)
        self.assertEqual(
            business["hasMerchantReturnPolicy"],
            {
                "@type": "MerchantReturnPolicy",
                "applicableCountry": "DO",
                "returnPolicyCategory": (
                    "https://schema.org/MerchantReturnFiniteReturnWindow"
                ),
                "merchantReturnDays": 15,
                "returnFees": "https://schema.org/FreeReturn",
            },
        )
        self.w1.write({"seo_return_policy": "not_permitted"})
        business, _site = self._blocks(self.w1)
        self.assertEqual(
            business["hasMerchantReturnPolicy"],
            {
                "@type": "MerchantReturnPolicy",
                "applicableCountry": "DO",
                "returnPolicyCategory": "https://schema.org/MerchantReturnNotPermitted",
            },
        )
        self.w1.write({"seo_return_policy": "unlimited"})
        business, _site = self._blocks(self.w1)
        self.assertEqual(
            business["hasMerchantReturnPolicy"],
            {
                "@type": "MerchantReturnPolicy",
                "applicableCountry": "DO",
                "returnPolicyCategory": (
                    "https://schema.org/MerchantReturnUnlimitedWindow"
                ),
            },
        )

    def test_r44_bare_company(self):
        """R44: a company with nothing but a name gives a block without empty
        properties."""
        bare = self.env["res.company"].create({"name": "Solo Nombre"})
        website = self.env["website"].create(
            {
                "name": "Bare",
                "company_id": bare.id,
                "logo": False,
                "social_twitter": False,
                "social_facebook": False,
                "social_github": False,
                "social_linkedin": False,
                "social_youtube": False,
                "social_instagram": False,
                "social_tiktok": False,
                "social_discord": False,
                "seo_business_type": "LocalBusiness",
                "seo_return_policy": "unlimited",
            }
        )
        business, site = self._blocks(website)
        self.assertEqual(
            business,
            {
                "@context": "https://schema.org",
                "@type": "LocalBusiness",
                "name": "Solo Nombre",
                "url": HOME,
                "hasMerchantReturnPolicy": {
                    "@type": "MerchantReturnPolicy",
                    "returnPolicyCategory": (
                        "https://schema.org/MerchantReturnUnlimitedWindow"
                    ),
                },
            },
        )
        self.assertEqual(
            site,
            {
                "@context": "https://schema.org",
                "@type": "WebSite",
                "name": "Bare",
                "url": HOME,
            },
        )

    def test_r42_website_block(self):
        """R42: the WebSite block has the website name and home URL, no search
        action."""
        _business, site = self._blocks(self.w1)
        self.assertEqual(
            site,
            {
                "@context": "https://schema.org",
                "@type": "WebSite",
                "name": "Tienda Ejemplo",
                "url": HOME,
            },
        )

    def test_at31_each_website_its_own_data(self):
        """AT-31 (R46): W2 shows Example Inc's data only."""
        self.setup_store_settings()
        business, site = self._blocks(self.w2, "https://example.test/")
        self.assertEqual(
            business,
            {
                "@context": "https://schema.org",
                "@type": "Organization",
                "name": "Example Inc",
                "url": "https://example.test/",
                "logo": f"{self.w2.get_base_url()}/web/image/website/"
                f"{self.w2.id}/logo",
                "image": f"{self.w2.get_base_url()}/web/image/website/"
                f"{self.w2.id}/logo",
            },
        )
        self.assertEqual(site["name"], "Example Shop")
