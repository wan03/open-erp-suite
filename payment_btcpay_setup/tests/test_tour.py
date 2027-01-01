# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Acceptance test 104 (R96, R98) and the choice form (R78), in a real
browser."""

from odoo.tests import new_test_user, tagged

from .common import BTCPaySetupHttpCommon


@tagged("post_install", "-at_install")
class TestTour(BTCPaySetupHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tour_admin = new_test_user(
            cls.env,
            login="admin_es",
            name="Administradora",
            password="admin_es",
            groups="base.group_user,base.group_system,account.group_account_manager",
            tz="America/Santo_Domingo",
            lang="es_DO",
        )

    def test_104_connection_test_and_guide(self):
        """Test 104 (R96, R98): as admin, open B1, run the connection test, see
        the twelve rows, open the guide and see its first heading."""
        self.start_tour(
            f"/odoo/action-payment.action_payment_provider/{self.b1.id}",
            "payment_btcpay_setup_provider",
            login="admin_es",
        )
        self.b1.invalidate_recordset()
        self.assertEqual(len(self.b1.btcpay_check_ids), 12)
        self.assertEqual(self.b1.btcpay_checked_by_id, self.tour_admin)

    def test_78_choice_form(self):
        """R76, R78: as admin, make the notice choice from the menu; no option
        is selected at first and the sources are shown."""
        self.start_tour(
            "/odoo/action-payment_btcpay_setup.action_payment_btcpay_policy_choice",
            "payment_btcpay_setup_choice",
            login="admin_es",
        )
        current = self.Choice._current_choices(self.c1)
        self.assertEqual(current["crypto_notice"].option, "hide")
        self.assertEqual(current["crypto_notice"].user_id, self.tour_admin)
