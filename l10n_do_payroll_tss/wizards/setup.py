# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R18: the settings of the TSS files on the payroll's setup page, each change
logged with who made it and when."""

from odoo import fields, models

from ..models.res_company import ENCODINGS, LINE_END_CHOICES

SETTINGS = {
    "tss_encoding": "l10n_do_tss_encoding",
    "tss_line_end": "l10n_do_tss_line_end",
}


class PayrollSetup(models.TransientModel):
    _inherit = "l10n_do.payroll.setup"

    tss_encoding = fields.Selection(ENCODINGS, string="Encoding")
    tss_line_end = fields.Selection(LINE_END_CHOICES, string="Line end")
    tss_log_ids = fields.Many2many(
        "l10n_do.payroll.tss.setting.log",
        string="Changes to the TSS file settings",
        compute="_compute_tss_log_ids",
    )

    def _compute_tss_log_ids(self):
        Log = self.env["l10n_do.payroll.tss.setting.log"]
        for setup in self:
            setup.tss_log_ids = Log.search(
                [("company_id", "=", setup.company_id.id)], limit=20
            )

    def action_open(self):
        action = super().action_open()
        setup = self.browse(action["res_id"])
        company = setup.company_id
        setup.write({wizard: company[field] for wizard, field in SETTINGS.items()})
        return action

    def action_apply(self):
        self.ensure_one()
        self._check_manager()
        company = self.company_id
        Log = self.env["l10n_do.payroll.tss.setting.log"].sudo()
        for wizard, field in SETTINGS.items():
            new = self[wizard]
            if not new or new == company[field]:
                continue
            Log.create(
                {
                    "company_id": company.id,
                    "setting": field,
                    "old_value": company[field],
                    "new_value": new,
                }
            )
            company.sudo()[field] = new
        return super().action_apply()
