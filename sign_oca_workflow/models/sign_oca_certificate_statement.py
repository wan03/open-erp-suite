# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models
from odoo.exceptions import UserError

from . import shipped_texts
from .internal import internal


class SignOcaCertificateStatement(models.Model):
    """R110: the statement printed on completion certificates, versioned."""

    _name = "sign.oca.certificate.statement"
    _inherit = "sign.oca.versioned.text.mixin"
    _description = "Certificate statement"

    def _frozen_error(self):
        return UserError(
            self.env._(
                "A statement in force or retired cannot be changed; create a new "
                "version."
            )
        )

    def _after_activation(self, previous):
        """R107: every activation is a recorded decision."""
        self.env["sign.oca.workflow.legal.decision"].sudo().create(
            {
                "company_id": self.company_id.id,
                "setting": "statement",
                "old_value": str(previous[:1].version) if previous else "",
                "new_value": str(self.version),
                "source_text": False,
                "user_id": self.env.user.id,
                "note": self.env.context.get("sign_workflow_decision_note") or False,
            }
        )
        self.env["res.company"].invalidate_model(["sign_workflow_statement_id"])
        return True

    def _compute_display_name(self):
        for statement in self:
            statement.display_name = self.env._(
                "Statement v%(version)s", version=statement.version
            )

    @api.model
    def _sign_workflow_create_shipped(self, company):
        """R110: version 1, active at installation (open question Q3)."""
        statement = (
            self.sudo()
            .with_company(company)
            .create({"company_id": company.id, "body": shipped_texts.STATEMENT_BODY})
        )
        internal(statement).action_activate()
        return statement
