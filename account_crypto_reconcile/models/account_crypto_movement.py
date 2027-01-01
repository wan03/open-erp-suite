# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class _Probe(Exception):
    """Raised to roll a savepoint back after a successful trial."""


class AccountCryptoMovement(models.Model):
    _inherit = "account.crypto.movement"

    crypto_statement_line_ids = fields.One2many(
        "account.crypto.statement.line", "movement_id", string="Statement lines"
    )
    crypto_statement_id = fields.Many2one(
        "account.crypto.statement",
        string="Reconciled in",
        compute="_compute_crypto_statement_id",
        help="The reconciled statement whose line matches this movement.",
    )

    @api.depends(
        "crypto_statement_line_ids.match_state",
        "crypto_statement_line_ids.statement_id.state",
    )
    def _compute_crypto_statement_id(self):
        for movement in self:
            lines = movement.crypto_statement_line_ids.filtered(
                lambda line: line.match_state == "matched"
                and line.statement_id.state == "done"
            )
            movement.crypto_statement_id = lines.statement_id.sorted(
                "date_to", reverse=True
            )[:1]

    def _crypto_refs_text(self):
        text = super()._crypto_refs_text()
        source = (self.external_refs or {}).get("source")
        if source:
            text = ";".join(part for part in (text, f"source={source}") if part)
        return text

    def _crypto_check_cancellable(self):
        """Raise M1's error when the movement cannot be cancelled now (R21),
        without cancelling it: the cancellation is tried in a savepoint that
        is always rolled back."""
        self.ensure_one()
        cancellable = False
        try:
            with self.env.cr.savepoint():
                self._crypto_cancel()
                raise _Probe()
        except _Probe:
            cancellable = True
        finally:
            self.env.invalidate_all()
        return cancellable
