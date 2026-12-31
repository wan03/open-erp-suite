# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class AccountCryptoStatementExplainWizard(models.TransientModel):
    """ "Explicar" (spec R85): a mandatory note."""

    _name = "account.crypto.statement.explain.wizard"
    _description = "Explain a statement line"

    line_id = fields.Many2one(
        "account.crypto.statement.line",
        required=True,
        default=lambda self: self._default_line(),
    )
    note = fields.Text(required=True)

    @api.model
    def _default_line(self):
        if self.env.context.get("active_model") == "account.crypto.statement.line":
            return self.env.context.get("active_id")
        return False

    def action_apply(self):
        self.ensure_one()
        self.line_id._crypto_explain(self.note)
        return {"type": "ir.actions.act_window_close"}
