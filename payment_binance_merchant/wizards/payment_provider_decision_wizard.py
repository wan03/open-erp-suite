# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import fields, models


class PaymentProviderDecisionWizard(models.TransientModel):
    """R16: the small form that records a setup decision."""

    _name = "payment.provider.decision.wizard"
    _description = "Setup Decision Form"

    provider_id = fields.Many2one(
        comodel_name="payment.provider", required=True, readonly=True
    )
    topic = fields.Char(required=True, readonly=True)
    topic_title = fields.Char(string="Question", readonly=True)
    line_ids = fields.One2many(
        string="Options",
        comodel_name="payment.provider.decision.wizard.line",
        inverse_name="wizard_id",
        readonly=True,
    )


class PaymentProviderDecisionWizardLine(models.TransientModel):
    _name = "payment.provider.decision.wizard.line"
    _description = "Setup Decision Option"
    _order = "sequence, id"

    wizard_id = fields.Many2one(
        comodel_name="payment.provider.decision.wizard",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer()
    option = fields.Char(string="Option Key", required=True, readonly=True)
    label = fields.Char(string="Option", readonly=True)
    sources = fields.Text(readonly=True)

    def action_choose(self):
        """R15, R16: record the chosen option."""
        self.ensure_one()
        wizard = self.wizard_id
        self.env["payment.provider.decision"]._record(
            wizard.provider_id, wizard.topic, self.option
        )
        return {"type": "ir.actions.act_window_close"}
