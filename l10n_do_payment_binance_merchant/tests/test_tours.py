# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import TOPIC, DominicanBinanceCommon


@tagged("post_install", "-at_install")
class TestTours(DominicanBinanceCommon, HttpCase):
    def test_tour_dominican_setup(self):
        """Tests 35 and 36 in the browser (R110-R112): the administrator of a
        Dominican company reads the notice and its six sources, is told to
        choose how the journal is reported to DGII, sees the three options with
        none chosen, chooses "Other forms of sale" and enables the provider."""
        admin = self.env.ref("base.user_admin")
        admin.write(
            {
                "company_ids": [Command.link(self.company_do.id)],
                "company_id": self.company_do.id,
            }
        )
        self.start_tour(
            f"/odoo/action-payment.action_payment_provider/{self.provider_do.id}",
            "l10n_do_payment_binance_merchant_setup_tour",
            login="admin",
        )
        self.assertEqual(self.provider_do.state, "enabled")
        self.assertEqual(self.journal_do.l10n_do_dgii_payment_method, "other")
        decision = self.provider_do.binance_decision_ids.filtered(
            lambda d: d.topic == TOPIC
        )
        self.assertEqual(decision.option, "other")
        self.assertEqual(decision.journal_id, self.journal_do)
        self.assertEqual(decision.user_id, admin)
