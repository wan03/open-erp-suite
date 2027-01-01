# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R105: the hold setting on every payment provider (acceptance test 86)."""

from unittest.mock import patch

from odoo.tests import tagged

from ..hooks import post_init_hook
from .common import HoldCommon


@tagged("post_install", "-at_install")
class TestProviderSetting(HoldCommon):
    def test_86_default_values(self):
        """Test 86 (R105): a new provider holds bookings 0 hours; the
        module's default function gives 24 for the code `btcpayserver`
        (compared as text, without the BTCPay module) and 0 otherwise."""
        provider = self.env["payment.provider"].create(
            {"name": "Fictional new provider", "code": "none"}
        )
        self.assertEqual(provider.booking_hold_hours, 0)
        Provider = self.env["payment.provider"]
        self.assertEqual(Provider._get_default_booking_hold_hours("btcpayserver"), 24)
        self.assertEqual(Provider._get_default_booking_hold_hours("none"), 0)
        self.assertEqual(Provider._get_default_booking_hold_hours(False), 0)

    def test_r105_create_asks_the_default_function(self):
        """R105: a provider created without a value takes the default of
        its code; a value given at creation is kept."""
        Provider = self.env["payment.provider"]
        calls = []

        def fake_default(self_, code):
            calls.append(code)
            return 24 if code == "none" else 0

        with patch.object(
            type(Provider), "_get_default_booking_hold_hours", fake_default
        ):
            given_default = Provider.create({"name": "Fictional A", "code": "none"})
            given_value = Provider.create(
                {"name": "Fictional B", "code": "none", "booking_hold_hours": 5}
            )
        self.assertIn("none", calls)
        self.assertEqual(given_default.booking_hold_hours, 24)
        self.assertEqual(given_value.booking_hold_hours, 5)

    def test_r105_install_sets_btcpay_providers(self):
        """R105: on install, a provider whose code is `btcpayserver` gets 24
        hours and the others keep 0. The BTCPay module is not installed
        here, so the code is written in the table directly."""
        btcpay = self.env["payment.provider"].create(
            {"name": "Fictional BTCPay", "code": "none"}
        )
        btcpay.flush_recordset()
        self.env.cr.execute(
            "UPDATE payment_provider SET code = 'btcpayserver', "
            "booking_hold_hours = 0 WHERE id = %s",
            (btcpay.id,),
        )
        self.env.invalidate_all()
        post_init_hook(self.env)
        self.env.invalidate_all()
        self.assertEqual(self._hold_in_table(btcpay), 24)
        self.assertEqual(self._hold_in_table(self.provider), 0)

    def _hold_in_table(self, provider):
        self.env.cr.execute(
            "SELECT booking_hold_hours FROM payment_provider WHERE id = %s",
            (provider.id,),
        )
        return self.env.cr.fetchone()[0]
