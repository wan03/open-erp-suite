# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models
from odoo.exceptions import UserError

from .. import const


class PaymentProviderDecision(models.Model):
    _inherit = "payment.provider.decision"

    # R110 (Data: "journal_id, set by S5"): the journal the DGII choice is for.
    journal_id = fields.Many2one(
        comodel_name="account.journal", readonly=True, ondelete="restrict"
    )

    @api.model
    def _record(self, provider, topic_key, option_key, **extra):
        """R110: a DGII choice is made for the provider's current journal, and
        writes that journal's DGII payment method."""
        if topic_key != const.DGII_TOPIC or not self.env.user.has_group(
            "base.group_system"
        ):
            return super()._record(provider, topic_key, option_key, **extra)
        journal = provider.sudo().journal_id
        if not journal:
            raise UserError(
                self.env._(
                    "Set the provider's payment journal before you choose how it is "
                    "reported to DGII."
                )
            )
        extra.setdefault("journal_id", journal.id)
        decision = super()._record(provider, topic_key, option_key, **extra)
        # The option keys are the journal's selection values (R41).
        journal.sudo().l10n_do_dgii_payment_method = decision.option
        provider.invalidate_recordset(
            ["l10n_do_binance_dgii_decided", "l10n_do_binance_dgii_choice"]
        )
        return decision

    @api.model
    def _record_scope_domain(self, values):
        """R111: a DGII choice replaces only the earlier choice for the same
        journal (the provider and the topic are already matched)."""
        domain = super()._record_scope_domain(values)
        if values.get("topic") == const.DGII_TOPIC:
            domain = [*domain, ("journal_id", "=", values.get("journal_id") or False)]
        return domain
