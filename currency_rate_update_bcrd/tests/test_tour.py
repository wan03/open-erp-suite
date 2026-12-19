# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 16 of specs/currency_rate_update_bcrd.md as a browser tour
(R48, standards/testing.md)."""

from datetime import date

from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import BcrdCommon


@tagged("post_install", "-at_install")
class TestTour(BcrdCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The manager creates the BCRD provider during the tour.
        cls.provider.unlink()
        cls.other_provider = cls.Provider.create(
            {
                "service": "none",
                "company_id": cls.company.id,
                "currency_ids": [Command.set(cls.usd.ids)],
            }
        )
        # OCA lets only administrators create providers: the manager of the
        # journey is an accounting manager who is also an administrator.
        cls.manager = new_test_user(
            cls.env,
            login="gerente_bcrd",
            groups="base.group_user,account.group_account_manager,base.group_system",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
            tz=False,
            lang="en_US",
        )

    def test_16_manager_sets_up_bcrd(self):
        """R40, R41, R42, R48 (test 16): create the provider, see its settings
        and note only for BCRD, load 2026-11-05 to 2026-11-06 with OCA's
        wizard, and find the rate in USD's rate list."""
        self.start_tour("/odoo", "currency_rate_update_bcrd_tour", login="gerente_bcrd")
        provider = self.Provider.search(
            [("service", "=", "bcrd"), ("company_id", "=", self.company.id)]
        )
        self.assertEqual(len(provider), 1)
        self.assertEqual(provider.currency_ids, self.usd | self.eur)
        self.assertEqual(provider.bcrd_date_rule, "applicable")
        self.assertEqual(provider.bcrd_usd_side, "buy")
        self.assertEqual(provider.create_uid, self.manager)
        self.assertEqual(self.other_provider.service, "ECB")
        record = self.record(self.usd, date(2026, 11, 6))
        # OCA 19.0 shows the provider on the rate form, not in the list.
        self.assertEqual(record.provider_id, provider)
        self.assertAlmostEqual(record.inverse_company_rate, 58.1, places=9)
