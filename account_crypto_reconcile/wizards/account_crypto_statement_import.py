# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import base64

from odoo import api, fields, models


class AccountCryptoStatementImportWizard(models.TransientModel):
    """ "Importar archivo" (spec R82)."""

    _name = "account.crypto.statement.import.wizard"
    _description = "Import a source file"

    statement_id = fields.Many2one(
        "account.crypto.statement",
        required=True,
        default=lambda self: self._default_statement(),
    )
    company_id = fields.Many2one(related="statement_id.company_id")
    template_id = fields.Many2one(
        "account.crypto.statement.template",
        string="Column template",
        required=True,
        domain="[('company_id', 'in', (False, company_id))]",
        compute="_compute_template_id",
        store=True,
        readonly=False,
    )
    data_file = fields.Binary(string="File", required=True, attachment=False)
    filename = fields.Char()

    @api.model
    def _default_statement(self):
        if self.env.context.get("active_model") == "account.crypto.statement":
            return self.env.context.get("active_id")
        return False

    @api.depends("statement_id")
    def _compute_template_id(self):
        Template = self.env["account.crypto.statement.template"]
        for wizard in self:
            if wizard.template_id:
                continue
            template = wizard.statement_id.template_id
            if not template:
                templates = Template.search(
                    [("company_id", "in", (False, wizard.company_id.id))], limit=2
                )
                template = templates if len(templates) == 1 else Template
            wizard.template_id = template

    def action_import(self):
        self.ensure_one()
        report = self.statement_id._crypto_import_file(
            base64.b64decode(self.data_file), self.template_id
        )
        return self.statement_id._crypto_report_action(report)
