# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""specs/contract_recurring_revenue.md R13, R49, R50 (acceptance tests 7 and 8)."""

from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from .common import D, RevenueDataMixin


@tagged("post_install", "-at_install")
class TestRevenueAccess(RevenueDataMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_revenue_data()
        cls._create_main_scenario()
        cls.otra = cls.env["res.company"].create(
            {
                "name": "Otra Empresa SRL",
                "currency_id": cls.dop.id,
                "country_id": cls.country_do.id,
                "vat": "199000072",
            }
        )
        cls.c11 = cls._contract(
            "C11",
            cls.alfa,
            [cls._line(cls.plan_basico, "2026-01-01")],
            company=cls.otra,
        )
        cls.company._contract_revenue_compute(D("2026-04-15"))
        cls.otra._contract_revenue_compute(D("2026-04-15"))
        user_vals = {
            "company_id": cls.company.id,
            "company_ids": [(6, 0, cls.company.ids)],
        }
        cls.billing_user = new_test_user(
            cls.env,
            "crr_billing",
            groups="base.group_user,account.group_account_invoice",
            **user_vals,
        )
        cls.manager = new_test_user(
            cls.env,
            "crr_manager",
            groups="base.group_user,account.group_account_manager",
            **user_vals,
        )

    def test_01_billing_user_reads_but_cannot_change_rows(self):
        """R13, R49 (acceptance test 7): billing users read rows and the summary;
        nobody writes, creates or deletes them."""
        Rows = self.env["contract.revenue.month"].with_user(self.billing_user)
        rows = Rows.search([])
        self.assertEqual(len(rows), 19)
        self.assertTrue(
            self.env["contract.revenue.summary"].with_user(self.billing_user).search([])
        )
        for user in (self.billing_user, self.manager):
            row = rows[0].with_user(user)
            with self.assertRaises(AccessError):
                row.write({"closing_mrr": 1.0})
            with self.assertRaises(AccessError):
                row.unlink()
            with self.assertRaises(AccessError):
                Rows.with_user(user).create(
                    {
                        "contract_id": self.c1.id,
                        "company_id": self.company.id,
                        "month": D("2026-06-01"),
                    }
                )

    def test_02_recompute_needs_account_manager(self):
        """R49 (acceptance test 8): a billing user's recompute raises an access
        error; an account manager's runs."""
        Summary = self.env["contract.revenue.summary"]
        with self.assertRaises(AccessError):
            Summary.with_user(self.billing_user).action_recompute()
        self.c1.contract_line_ids.price_unit = 1800.0
        with freeze_time("2026-04-15"):
            Summary.with_user(self.manager).action_recompute()
        # The manager's recompute runs as of today and reaches the C1 change.
        jan = self._row(self.c1, "2026-01-01")
        self.assertEqual(jan.closing_mrr, 3600.0)
        self.assertTrue(self.company.contract_revenue_computed_at)

    def test_03_companies_are_kept_apart(self):
        """R50 (acceptance test 8): a user of Nube Caribe only does not see the rows
        or summary lines of Otra Empresa."""
        self.assertTrue(self._rows(company=self.otra))
        self.assertTrue(self._summary("2026-01-01", company=self.otra))
        Rows = self.env["contract.revenue.month"].with_user(self.billing_user)
        self.assertFalse(Rows.search([("contract_id", "=", self.c11.id)]))
        self.assertEqual(Rows.search([]).company_id, self.company)
        Summary = self.env["contract.revenue.summary"].with_user(self.billing_user)
        self.assertFalse(Summary.search([("company_id", "=", self.otra.id)]))
        self.assertEqual(Summary.search([]).company_id, self.company)
        # Each company is computed in its own currency and kept separately.
        self.assertEqual(len(self._rows(company=self.otra)), 4)
        self.assertEqual(
            self._summary("2026-01-01", company=self.otra).closing_mrr, 1500.0
        )
        self.assertEqual(self._summary("2026-01-01").closing_mrr, 9000.0)

    def test_04_freeze_date_setting_for_managers(self):
        """R12, R49: only account managers see the freeze date setting."""
        Settings = self.env["res.config.settings"]
        admin_only = new_test_user(
            self.env,
            "crr_settings_admin",
            groups="base.group_user,base.group_system,account.group_account_invoice",
        )
        self.assertNotIn(
            "contract_revenue_freeze_date",
            Settings.with_user(admin_only).fields_get(),
        )
        admin_manager = new_test_user(
            self.env,
            "crr_settings_manager",
            groups="base.group_user,base.group_system,account.group_account_manager",
        )
        self.assertIn(
            "contract_revenue_freeze_date",
            Settings.with_user(admin_manager).fields_get(),
        )
