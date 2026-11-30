# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Data of specs/website_storefront.md, "Acceptance tests". All of it is fictional."""

import base64

# A 1x1 PNG, generated for these tests.
PNG_1PX = base64.b64encode(
    bytes.fromhex(
        "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
        "1f15c4890000000d4944415478da63f8cfc0f01f0005000201a5a1"
        "c5d70000000049454e44ae426082"
    )
)


class StructuredDataCommon:
    """Company DO with website W1, Company US with website W2."""

    @classmethod
    def setup_storefront_data(cls):
        env = cls.env
        cls.country_do = env.ref("base.do")
        cls.country_us = env.ref("base.us")
        cls.state_dn = env.ref("base.state_DO_01")
        env["res.lang"]._activate_lang("es_DO")
        cls.lang_en = env.ref("base.lang_en")
        cls.lang_es_do = env["res.lang"]._lang_get("es_DO")
        cls.company_do = env["res.company"].create(
            {
                "name": "Ejemplo Comercial SRL",
                "country_id": cls.country_do.id,
                "vat": "130000001",
                "phone": "+1 809 555 0100",
                "email": "ventas@ejemplo.test",
                "street": "Calle Ficticia 10",
                "city": "Santo Domingo",
                "state_id": cls.state_dn.id,
            }
        )
        cls.company_us = env["res.company"].create(
            {"name": "Example Inc", "country_id": cls.country_us.id}
        )
        cls.w1 = env["website"].create(
            {
                "name": "Tienda Ejemplo",
                "company_id": cls.company_do.id,
                "language_ids": [(6, 0, [cls.lang_en.id, cls.lang_es_do.id])],
                "default_lang_id": cls.lang_en.id,
                "logo": PNG_1PX,
                "social_twitter": False,
                "social_facebook": False,
                "social_github": False,
                "social_linkedin": False,
                "social_youtube": False,
                "social_instagram": False,
                "social_tiktok": False,
                "social_discord": False,
            }
        )
        cls.w2 = env["website"].create(
            {
                "name": "Example Shop",
                "company_id": cls.company_us.id,
                "social_twitter": False,
                "social_facebook": False,
                "social_github": False,
                "social_linkedin": False,
                "social_youtube": False,
                "social_instagram": False,
                "social_tiktok": False,
                "social_discord": False,
            }
        )

    @classmethod
    def setup_store_settings(cls):
        """The W1 settings of acceptance test 26."""
        cls.w1.write(
            {
                "seo_business_type": "Store",
                "seo_price_range": "RD$$",
                "seo_return_policy": "finite",
                "seo_return_days": 30,
                "seo_return_fees": "customer",
                "social_facebook": "https://facebook.com/ejemplo",
                "social_instagram": "https://instagram.com/ejemplo",
                "seo_opening_hours_ids": [
                    (0, 0, {"day_of_week": day, "opens": 8.0, "closes": 18.0})
                    for day in "01234"
                ]
                + [(0, 0, {"day_of_week": "5", "opens": 9.0, "closes": 13.0})],
            }
        )
        cls.company_do.partner_id.write(
            {"partner_latitude": 18.4861, "partner_longitude": -69.9312}
        )
