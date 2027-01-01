# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models

from .. import const


class PaymentProviderDecisionWizardLine(models.TransientModel):
    _inherit = "payment.provider.decision.wizard.line"

    def action_choose(self):
        """R111 (M22): when a DGII choice replaces an earlier one for the same
        journal, say that reports already filed are not changed."""
        self.ensure_one()
        wizard = self.wizard_id
        if wizard.topic != const.DGII_TOPIC:
            return super().action_choose()
        provider = wizard.provider_id
        replaces = bool(provider._l10n_do_binance_dgii_decision())
        action = super().action_choose()
        if not replaces:
            return action
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                # M22
                "message": self.env._(
                    "The new choice applies from now on. Reports already filed are "
                    "not changed."
                ),
                "type": "info",
                "sticky": False,
                "next": action,
            },
        }
