from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .common import DataSetM


@tagged("post_install_l10n", "post_install", "-at_install")
class TestTour(DataSetM, HttpCase):
    """Acceptance test 24 as a browser journey (standards/testing.md)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.accountant = new_test_user(
            cls.env,
            login="contable_it1_tour",
            groups="account.group_account_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )

    def test_24_accountant_checks_an_it1(self):
        """Test 24 (R5-R7): create, compute, read a box, open its sources and the
        warnings, print."""
        self.start_tour(
            "/odoo", "l10n_do_dgii_returns_it1_tour", login="contable_it1_tour"
        )
        ret = self.env["l10n_do_dgii.return"].search(
            [("kind", "=", "it1"), ("period", "=", "202608")]
        )
        self.assertEqual(ret.state, "computed")
        self.assertEqual(ret.create_uid, self.accountant)
        self.assertAlmostEqual(self.box(ret, "it1_34").amount, 2828.57, 2)
