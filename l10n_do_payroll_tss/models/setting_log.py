# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R18: each change to the settings of the TSS files, with who and when."""

from odoo import api, fields, models

SETTINGS = [
    ("l10n_do_tss_encoding", "Encoding"),
    ("l10n_do_tss_line_end", "Line end"),
]


class TssSettingLog(models.Model):
    _name = "l10n_do.payroll.tss.setting.log"
    _description = "Change to the settings of the TSS files"
    _order = "create_date desc, id desc"

    company_id = fields.Many2one("res.company", required=True, index=True)
    setting = fields.Selection(SETTINGS, required=True)
    old_value = fields.Char(string="Value before")
    new_value = fields.Char(string="Value after")
    old_label = fields.Char(string="Before", compute="_compute_labels")
    new_label = fields.Char(string="After", compute="_compute_labels")
    user_id = fields.Many2one(
        "res.users",
        string="Changed by",
        required=True,
        default=lambda self: self.env.user,
    )
    date = fields.Datetime(
        string="Changed on", required=True, default=fields.Datetime.now
    )

    @api.depends("setting", "old_value", "new_value")
    def _compute_labels(self):
        fields_ = self.env["res.company"]._fields
        for log in self:
            labels = (
                dict(fields_[log.setting]._description_selection(self.env))
                if log.setting
                else {}
            )
            log.old_label = labels.get(log.old_value, log.old_value)
            log.new_label = labels.get(log.new_value, log.new_value)
