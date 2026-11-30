# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.tools.json import scriptsafe as json_scriptsafe

from .website_business_hours import float_to_hhmm

SCHEMA = "https://schema.org"

# R40: schema.org type names. Organization and OnlineStore are not local
# businesses; every other type is LocalBusiness or one of its subtypes.
BUSINESS_TYPES = [
    ("Organization", "Organization"),
    ("OnlineStore", "Online store"),
    ("LocalBusiness", "Local business"),
    ("Store", "Store"),
    ("Restaurant", "Restaurant"),
    ("ProfessionalService", "Professional service"),
    ("HomeAndConstructionBusiness", "Home and construction business"),
    ("AutoRepair", "Auto repair"),
    ("BeautySalon", "Beauty salon"),
    ("MedicalClinic", "Medical clinic"),
    ("Dentist", "Dentist"),
    ("LegalService", "Legal service"),
    ("RealEstateAgent", "Real estate agent"),
    ("TravelAgency", "Travel agency"),
    ("LodgingBusiness", "Lodging business"),
]
NON_LOCAL_TYPES = ("Organization", "OnlineStore")

RETURN_POLICIES = [
    ("none", "Not stated"),
    ("finite", "Returns accepted within a number of days"),
    ("not_permitted", "No returns"),
    ("unlimited", "Returns accepted at any time"),
]
RETURN_CATEGORIES = {
    "finite": f"{SCHEMA}/MerchantReturnFiniteReturnWindow",
    "not_permitted": f"{SCHEMA}/MerchantReturnNotPermitted",
    "unlimited": f"{SCHEMA}/MerchantReturnUnlimitedWindow",
}
RETURN_FEES = [
    ("free", "Free"),
    ("customer", "Paid by the customer"),
]
RETURN_FEES_URLS = {
    "free": f"{SCHEMA}/FreeReturn",
    "customer": f"{SCHEMA}/ReturnFeesCustomerResponsibility",
}
DAY_URLS = [
    f"{SCHEMA}/{day}"
    for day in (
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    )
]
# R41: the order of sameAs.
SOCIAL_FIELDS = (
    "social_twitter",
    "social_facebook",
    "social_github",
    "social_linkedin",
    "social_youtube",
    "social_instagram",
    "social_tiktok",
    "social_discord",
)
# R40: at most 30 characters. Checked by a constraint, not with `size`, which
# would silently cut a longer value instead of refusing it.
PRICE_RANGE_SIZE = 30


def _compact(values):
    """R44: drop the keys whose value is empty (no "", None, [] or {})."""
    return {
        key: value
        for key, value in values.items()
        if value not in ("", None, False, [], {})
    }


class Website(models.Model):
    _inherit = "website"

    seo_business_type = fields.Selection(
        BUSINESS_TYPES,
        string="Business type",
        required=True,
        default="Organization",
    )
    seo_opening_hours_ids = fields.One2many(
        "website.business.hours", "website_id", string="Opening hours"
    )
    seo_price_range = fields.Char(
        string="Price range",
        help="For example RD$$. Search engines show it for local businesses only.",
    )
    seo_return_policy = fields.Selection(
        RETURN_POLICIES, string="Returns", required=True, default="none"
    )
    seo_return_days = fields.Integer(string="Return window (days)")
    seo_return_fees = fields.Selection(RETURN_FEES, string="Return shipping")

    @api.constrains("seo_price_range")
    def _check_seo_price_range(self):
        for website in self:
            if len(website.seo_price_range or "") > PRICE_RANGE_SIZE:
                raise ValidationError(
                    self.env._(
                        "The price range can have at most %(size)s characters.",
                        size=PRICE_RANGE_SIZE,
                    )
                )

    @api.constrains("seo_return_policy", "seo_return_days", "seo_return_fees")
    def _check_seo_returns(self):
        for website in self.filtered(lambda w: w.seo_return_policy == "finite"):
            if not 1 <= website.seo_return_days <= 365:
                raise ValidationError(
                    self.env._("The return window must be from 1 to 365 days.")
                )
            if not website.seo_return_fees:
                raise ValidationError(
                    self.env._(
                        "Say who pays the return shipping when returns are "
                        "accepted within a number of days."
                    )
                )

    # ------------------------------------------------------------------
    # Structured data (R41-R47)
    # ------------------------------------------------------------------

    def _seo_is_local_business(self):
        self.ensure_one()
        return self.seo_business_type not in NON_LOCAL_TYPES

    def _seo_logo_url(self):
        self.ensure_one()
        if not self.logo:
            return None
        return f"{self.get_base_url()}/web/image/website/{self.id}/logo"

    def _seo_postal_address(self, company):
        """R41: the company's PostalAddress, or None without street and city."""
        if not (company.street or company.city):
            return None
        street = ", ".join(part for part in (company.street, company.street2) if part)
        address = _compact(
            {
                "streetAddress": street,
                "addressLocality": company.city,
                "addressRegion": company.state_id.name,
                "postalCode": company.zip,
                "addressCountry": company.country_id.code,
            }
        )
        return {"@type": "PostalAddress", **address}

    def _seo_tax_id(self, company):
        """R41: the company's vat, digits only for DO companies."""
        vat = company.vat or ""
        if company.country_id.code == "DO":
            vat = re.sub(r"\D", "", vat)
        return vat.strip()

    def _seo_opening_hours(self):
        """R41: one entry per distinct (opens, closes) pair, with its days."""
        self.ensure_one()
        groups = {}
        for line in self.seo_opening_hours_ids.sorted(
            lambda line: (line.day_of_week, line.opens, line.closes)
        ):
            times = (float_to_hhmm(line.opens), float_to_hhmm(line.closes))
            days = groups.setdefault(times, [])
            day = int(line.day_of_week)
            if day not in days:
                days.append(day)
        return [
            {
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": [DAY_URLS[day] for day in sorted(days)],
                "opens": opens,
                "closes": closes,
            }
            for (opens, closes), days in groups.items()
        ]

    def _seo_geo(self, partner):
        """R41: GeoCoordinates when both coordinates are non-zero."""
        if not (partner.partner_latitude and partner.partner_longitude):
            return None
        return {
            "@type": "GeoCoordinates",
            "latitude": round(partner.partner_latitude, 6),
            "longitude": round(partner.partner_longitude, 6),
        }

    def _seo_return_policy(self, company):
        """R41: the MerchantReturnPolicy, when returns are stated."""
        self.ensure_one()
        if self.seo_return_policy not in RETURN_CATEGORIES:
            return None
        policy = {
            "applicableCountry": company.country_id.code,
            "returnPolicyCategory": RETURN_CATEGORIES[self.seo_return_policy],
        }
        if self.seo_return_policy == "finite":
            # R40: days and return shipping belong to the finite window only.
            policy["merchantReturnDays"] = self.seo_return_days
            policy["returnFees"] = RETURN_FEES_URLS.get(self.seo_return_fees)
        return {"@type": "MerchantReturnPolicy", **_compact(policy)}

    def _seo_business_block(self, home_url):
        """R41: the business block, from the website and its company (R46)."""
        self.ensure_one()
        website = self.sudo()
        company = website.company_id
        logo = website._seo_logo_url()
        values = {
            "name": company.name,
            "url": home_url,
            "logo": logo,
            "image": logo,
            "telephone": company.phone,
            "email": company.email,
            "address": website._seo_postal_address(company),
            "taxID": website._seo_tax_id(company),
            "sameAs": [website[name] for name in SOCIAL_FIELDS if website[name]],
        }
        if website._seo_is_local_business():
            values.update(
                {
                    "openingHoursSpecification": website._seo_opening_hours(),
                    "priceRange": website.seo_price_range,
                    "geo": website._seo_geo(company.partner_id),
                }
            )
        values["hasMerchantReturnPolicy"] = website._seo_return_policy(company)
        return {
            "@context": SCHEMA,
            "@type": website.seo_business_type,
            **_compact(values),
        }

    def _seo_website_block(self, home_url):
        """R42: the WebSite block, without a search action."""
        self.ensure_one()
        return {
            "@context": SCHEMA,
            "@type": "WebSite",
            **_compact({"name": self.sudo().name, "url": home_url}),
        }

    def _seo_structured_data_blocks(self, home_url):
        """The home page's blocks (R41, R42) as dictionaries."""
        self.ensure_one()
        return [self._seo_business_block(home_url), self._seo_website_block(home_url)]

    def _seo_is_home_page_request(self):
        """R41, R43: whether the current request shows this website's home
        page: `/` or the website's homepage URL, in any language."""
        self.ensure_one()
        if not request or getattr(request, "website", None) != self:
            return False
        path = request.httprequest.path
        homepage_url = self._get_cached("homepage_url")
        return path == "/" or bool(homepage_url and path == homepage_url)

    def _seo_home_url(self):
        """R41: the canonical URL of the home page in the request's language."""
        self.ensure_one()
        return self.env["ir.http"]._url_localized(
            url="/", lang_code=request.lang.code, canonical_domain=self.get_base_url()
        )

    def _seo_structured_data_scripts(self):
        """The serialised blocks for the `<head>` of the current page (R45,
        R47): one script-safe JSON string per block, none off the home page."""
        self.ensure_one()
        if not self._seo_is_home_page_request():
            return []
        return [
            json_scriptsafe.dumps(block, ensure_ascii=False, indent=2)
            for block in self._seo_structured_data_blocks(self._seo_home_url())
        ]
