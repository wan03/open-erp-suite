# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import StructuredDataCommon


@tagged("post_install", "-at_install")
class TestSettings(StructuredDataCommon, TransactionCase):
    """R40 and R48: the per-website business details."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.setup_storefront_data()

    def test_r40_defaults(self):
        """R40: Organization and "returns not stated" by default, no hours."""
        website = self.env["website"].create({"name": "New site"})
        self.assertEqual(website.seo_business_type, "Organization")
        self.assertEqual(website.seo_return_policy, "none")
        self.assertFalse(website.seo_opening_hours_ids)
        self.assertFalse(website.seo_price_range)

    def test_r40_business_types(self):
        """R40: the business types are the fifteen schema.org type names."""
        selection = self.env["website"]._fields["seo_business_type"].selection
        self.assertEqual(
            [key for key, _label in selection],
            [
                "Organization",
                "OnlineStore",
                "LocalBusiness",
                "Store",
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
            ],
        )

    def test_at25_closing_before_opening_refused(self):
        """AT-25 (R40): Monday 18:00-09:00 is refused with the spec's message."""
        with self.assertRaisesRegex(
            ValidationError, "Closing time must be after opening time."
        ):
            self.w1.write(
                {
                    "seo_opening_hours_ids": [
                        (0, 0, {"day_of_week": "0", "opens": 18.0, "closes": 9.0})
                    ]
                }
            )

    def test_r40_equal_times_refused(self):
        """R40: opens must be strictly earlier than closes."""
        with self.assertRaisesRegex(
            ValidationError, "Closing time must be after opening time."
        ):
            self.env["website.business.hours"].create(
                {
                    "website_id": self.w1.id,
                    "day_of_week": "0",
                    "opens": 9.0,
                    "closes": 9.0,
                }
            )

    def test_r40_times_within_a_day(self):
        """R40: times are HH:MM of one day, from 00:00 to 24:00."""
        for opens, closes in ((-1.0, 9.0), (9.0, 24.5)):
            with self.assertRaises(ValidationError):
                self.env["website.business.hours"].create(
                    {
                        "website_id": self.w1.id,
                        "day_of_week": "0",
                        "opens": opens,
                        "closes": closes,
                    }
                )

    def test_r40_several_lines_per_day(self):
        """R40: a day may have several lines."""
        self.w1.write(
            {
                "seo_opening_hours_ids": [
                    (0, 0, {"day_of_week": "0", "opens": 8.0, "closes": 12.0}),
                    (0, 0, {"day_of_week": "0", "opens": 14.0, "closes": 18.0}),
                ]
            }
        )
        self.assertEqual(len(self.w1.seo_opening_hours_ids), 2)

    def test_at25_price_range_too_long_refused(self):
        """AT-25 (R40): a price range of 31 characters is refused; 30 is kept."""
        self.w1.seo_price_range = "R" * 30
        self.assertEqual(self.w1.seo_price_range, "R" * 30)
        with self.assertRaisesRegex(ValidationError, "at most 30 characters"):
            self.w1.seo_price_range = "R" * 31

    def test_r40_return_days_range(self):
        """R40: "within N days" takes N from 1 to 365."""
        for days in (0, 366):
            with self.assertRaises(ValidationError):
                self.w1.write(
                    {
                        "seo_return_policy": "finite",
                        "seo_return_days": days,
                        "seo_return_fees": "free",
                    }
                )
        for days in (1, 365):
            self.w1.write(
                {
                    "seo_return_policy": "finite",
                    "seo_return_days": days,
                    "seo_return_fees": "free",
                }
            )
            self.assertEqual(self.w1.seo_return_days, days)

    def test_r40_finite_window_needs_return_shipping(self):
        """R40: a finite return window also needs who pays return shipping."""
        with self.assertRaises(ValidationError):
            self.w1.write(
                {
                    "seo_return_policy": "finite",
                    "seo_return_days": 30,
                    "seo_return_fees": False,
                }
            )

    def test_r40_settings_are_per_website(self):
        """R40, R46: the settings screen edits the chosen website only."""
        settings = self.env["res.config.settings"].create({"website_id": self.w1.id})
        settings.write(
            {
                "website_seo_business_type": "Restaurant",
                "website_seo_price_range": "RD$",
                "website_seo_return_policy": "not_permitted",
            }
        )
        settings.execute()
        self.assertEqual(self.w1.seo_business_type, "Restaurant")
        self.assertEqual(self.w1.seo_price_range, "RD$")
        self.assertEqual(self.w1.seo_return_policy, "not_permitted")
        self.assertEqual(self.w2.seo_business_type, "Organization")
        self.assertFalse(self.w2.seo_price_range)
        settings = self.env["res.config.settings"].create(
            {
                "website_id": self.w1.id,
                "website_seo_return_policy": "finite",
                "website_seo_return_days": 30,
                "website_seo_return_fees": "customer",
            }
        )
        settings.execute()
        self.assertEqual(self.w1.seo_return_policy, "finite")
        self.assertEqual(self.w1.seo_return_days, 30)
        self.assertEqual(self.w1.seo_return_fees, "customer")
        settings = self.env["res.config.settings"].create({"website_id": self.w1.id})
        self.assertEqual(settings.website_seo_return_policy, "finite")
        self.assertEqual(settings.website_seo_return_days, 30)
        self.assertEqual(settings.website_seo_return_fees, "customer")
        action = settings.action_website_seo_opening_hours()
        self.assertEqual(action["res_model"], "website.business.hours")
        self.assertIn(("website_id", "=", self.w1.id), action["domain"])
        self.assertEqual(action["context"]["default_website_id"], self.w1.id)

    def test_r48_designer_edits(self):
        """R48: website designers edit the settings, hours and returns."""
        designer = new_test_user(
            self.env,
            login="seo_designer",
            groups="base.group_user,website.group_website_designer",
            company_ids=[(6, 0, [self.company_do.id])],
            company_id=self.company_do.id,
        )
        website = self.w1.with_user(designer)
        website.write(
            {
                "seo_business_type": "Store",
                "seo_return_policy": "unlimited",
                "seo_opening_hours_ids": [
                    (0, 0, {"day_of_week": "6", "opens": 10.0, "closes": 14.0})
                ],
            }
        )
        hours = website.seo_opening_hours_ids
        hours.closes = 15.0
        self.assertEqual(self.w1.seo_opening_hours_ids.closes, 15.0)
        hours.unlink()
        self.assertFalse(self.w1.seo_opening_hours_ids)

    def test_r48_others_read_only(self):
        """R48: other internal users read the settings and hours, and cannot
        change them; the public user has no direct access to the hours."""
        self.setup_store_settings()
        employee = new_test_user(
            self.env,
            login="seo_employee",
            groups="base.group_user",
            company_ids=[(6, 0, [self.company_do.id])],
            company_id=self.company_do.id,
        )
        hours_model = self.env["website.business.hours"].with_user(employee)
        hours = hours_model.search([("website_id", "=", self.w1.id)])
        self.assertEqual(len(hours), 6)
        self.assertEqual(hours[0].opens, 8.0)
        self.assertEqual(self.w1.with_user(employee).seo_business_type, "Store")
        with self.assertRaises(AccessError):
            hours[0].closes = 20.0
        with self.assertRaises(AccessError):
            hours_model.create(
                {
                    "website_id": self.w1.id,
                    "day_of_week": "6",
                    "opens": 9.0,
                    "closes": 10.0,
                }
            )
        with self.assertRaises(AccessError):
            self.w1.with_user(employee).seo_business_type = "Organization"
        public = self.env.ref("base.public_user")
        with self.assertRaises(AccessError):
            self.env["website.business.hours"].with_user(public).search_read(
                [], ["opens"]
            )
