from odoo import api, fields, models
from odoo.exceptions import UserError

from ..const import ENVIRONMENTS


class L10nDoEcfEnvironmentWizard(models.TransientModel):
    """R91: confirm an environment change, naming the old and new environment."""

    _name = "l10n_do_ecf.environment.wizard"
    _description = "Change the e-CF environment"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    old_environment = fields.Selection(
        related="company_id.l10n_do_ecf_environment", string="Current"
    )
    new_environment = fields.Selection(ENVIRONMENTS, required=True, string="New")
    confirmation = fields.Char(compute="_compute_confirmation")

    @api.depends("old_environment", "new_environment")
    def _compute_confirmation(self):
        labels = dict(ENVIRONMENTS)
        for wizard in self:
            wizard.confirmation = self.env._(
                "The company will move from %(old)s to %(new)s. Number ranges, tokens "
                "and documents of one environment are never used in another.",
                old=labels.get(wizard.old_environment, ""),
                new=labels.get(wizard.new_environment, ""),
            )

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group("account.group_account_manager"):
            raise UserError(
                self.env._("Only accounting managers can change the DGII environment.")
            )
        company = self.company_id
        if self.new_environment == company.l10n_do_ecf_environment:
            return {"type": "ir.actions.act_window_close"}
        pending = (
            self.env["l10n_do_ecf.document"]
            .sudo()
            .search_count(
                [
                    ("company_id", "=", company.id),
                    ("state", "in", ("to_send", "sent", "send_failed")),
                ]
            )
        )
        if pending:
            raise UserError(
                self.env._(
                    "%s e-CF documents are still waiting for DGII. Wait until they "
                    "reach a final state before changing environment.",
                    pending,
                )
            )
        self.env["l10n_do_ecf.environment.log"].sudo().create(
            {
                "company_id": company.id,
                "old_environment": company.l10n_do_ecf_environment,
                "new_environment": self.new_environment,
            }
        )
        company.sudo().with_context(l10n_do_ecf_environment_change=True).write(
            {"l10n_do_ecf_environment": self.new_environment}
        )
        return {"type": "ir.actions.act_window_close"}
