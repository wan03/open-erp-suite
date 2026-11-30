# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestTour(HttpCase):
    """Acceptance tests 25 and 26 (settings part) as a browser journey
    (standards/testing.md)."""

    def test_at25_at26_settings_journey(self):
        """AT-25, AT-26 (R40): set the business details in the website settings
        and add opening hours; a line closing before it opens is refused."""
        website = self.env["website"].search(
            [("company_id", "=", self.env.ref("base.main_company").id)], limit=1
        )
        website.seo_opening_hours_ids.unlink()
        # The refused line is logged by the server as a warning: it is expected.
        with mute_logger("odoo.http"):
            self.start_tour(
                "/odoo/action-website.action_website_configuration",
                "website_seo_structured_data_settings_tour",
                login="admin",
            )
        self.assertEqual(website.seo_business_type, "Store")
        self.assertEqual(website.seo_price_range, "RD$$")
        self.assertEqual(website.seo_return_policy, "finite")
        self.assertEqual(website.seo_return_days, 30)
        self.assertEqual(website.seo_return_fees, "customer")
        hours = website.seo_opening_hours_ids
        self.assertEqual(len(hours), 1)
        self.assertEqual(
            (hours.day_of_week, hours.opens, hours.closes), ("0", 8.0, 18.0)
        )
