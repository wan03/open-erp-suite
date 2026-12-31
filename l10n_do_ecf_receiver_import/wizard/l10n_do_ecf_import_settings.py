from odoo import api, fields, models

from ..const import (
    CURRENCY_RATE_VALUES,
    DGII_REJECTED_VALUES,
    SETTING_FIELDS,
    TYPE32_VALUES,
)

FIELDS = {
    "enabled": "l10n_do_ecf_imp_enabled",
    "daily_limit": "l10n_do_ecf_imp_daily_limit",
    "type32": "l10n_do_ecf_imp_type32",
    "currency_rate": "l10n_do_ecf_imp_currency_rate",
    "dgii_rejected": "l10n_do_ecf_imp_dgii_rejected",
}


class L10nDoEcfImportSettings(models.TransientModel):
    """R2-R4, R35-R39: the import's settings form. Invoicing users read it;
    only accounting managers save it."""

    _name = "l10n_do_ecf.import.settings"
    _description = "Supplier e-CF import settings"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    enabled = fields.Boolean(string="Import suppliers' e-CF from files and e-mail")
    daily_limit = fields.Integer(string="Files per day from e-mail")
    type32 = fields.Selection(
        TYPE32_VALUES, string="Consumer invoices (type 32) from suppliers"
    )
    currency_rate = fields.Selection(
        CURRENCY_RATE_VALUES, string="Exchange rate of e-CF in another currency"
    )
    dgii_rejected = fields.Selection(
        DGII_REJECTED_VALUES, string="e-CF rejected by DGII"
    )
    type32_info = fields.Char(compute="_compute_info", string="Type 32 choice")
    currency_rate_info = fields.Char(
        compute="_compute_info", string="Exchange rate choice"
    )
    dgii_rejected_info = fields.Char(
        compute="_compute_info", string="Rejected e-CF choice"
    )
    can_edit = fields.Boolean(compute="_compute_info")
    # R36.2: accounting managers read the history; invoicing users read the
    # settings without it (R4).
    history_ids = fields.Many2many(
        "l10n_do_ecf.import.setting_log",
        compute="_compute_history_ids",
        string="History",
        groups="account.group_account_manager",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        company = self.env["res.company"].browse(
            values.get("company_id") or self.env.company.id
        )
        for name, field in FIELDS.items():
            if name in fields_list:
                values[name] = company[field]
        return values

    @api.onchange("company_id")
    def _onchange_company_id(self):
        for name, field in FIELDS.items():
            self[name] = self.company_id[field]

    @api.depends("company_id")
    @api.depends_context("lang", "uid")
    def _compute_info(self):
        manager = self.env.user.has_group("account.group_account_manager")
        for wizard in self:
            company = wizard.company_id.sudo()
            for key, field in SETTING_FIELDS.items():
                wizard[f"{key}_info"] = wizard._choice_text(company, field)
            wizard.can_edit = manager

    @api.depends("company_id")
    def _compute_history_ids(self):
        Log = self.env["l10n_do_ecf.import.setting_log"]
        for wizard in self:
            wizard.history_ids = Log.search([("company_id", "=", wizard.company_id.id)])

    def _choice_text(self, company, field):
        """R36.1, R39: who chose the value and when."""
        if not company[field]:
            return self.env._("Not chosen yet")
        user = company[f"{field}_by_id"]
        moment = company[f"{field}_at"]
        date = (
            fields.Datetime.context_timestamp(self, moment).strftime("%d-%m-%Y %H:%M")
            if moment
            else ""
        )
        if not user:
            who = self.env._("module default (Ley 32-23, Art. 20)")
            return f"{who} {date}".strip()
        return self.env._(
            "Chosen by %(user)s on %(date)s", user=user.name, date=date
        )

    def action_save(self):
        """R4: accounting managers only (an access error otherwise)."""
        self.ensure_one()
        company = self.company_id
        values = {
            field: self[name]
            for name, field in FIELDS.items()
            if self[name] != company[field]
        }
        if values:
            company._l10n_do_ecf_imp_set(values)
        return {"type": "ir.actions.act_window_close"}

    @api.model
    def _action_open(self):
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Supplier e-CF import"),
            "res_model": self._name,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
        }
