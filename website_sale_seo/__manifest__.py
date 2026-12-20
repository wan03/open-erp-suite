# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "eCommerce SEO: shop structured data, sitemap dates, image loading",
    "summary": "Richer product offers for search engines, sitemap dates, "
    "faster shop images and shared caching of public product images",
    "version": "19.0.1.0.0",
    "category": "Website/Website",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "website_sale",
        "website_seo_structured_data",
    ],
    "data": [
        "views/res_config_settings_views.xml",
        "views/templates.xml",
    ],
    "installable": True,
}
