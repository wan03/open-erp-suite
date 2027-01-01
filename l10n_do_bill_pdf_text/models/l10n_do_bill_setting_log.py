from odoo import api, fields, models
from odoo.exceptions import UserError

from ..const import LOG_SETTINGS


class L10nDoBillSettingLog(models.Model):
    """R50.2: every change of a legal setting or a rule value (R43); nobody
    edits or deletes it."""

    _name = "l10n_do_bill.setting_log"
    _description = "History of the bill reading settings"
    _order = "changed_at desc, id desc"
    _rec_name = "setting"

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True, ondelete="restrict"
    )
    setting = fields.Selection(LOG_SETTINGS, required=True, readonly=True)
    old_value = fields.Char(readonly=True)
    new_value = fields.Char(readonly=True)
    user_id = fields.Many2one("res.users", string="Changed by", readonly=True)
    changed_at = fields.Datetime(
        string="Changed at", readonly=True, default=fields.Datetime.now
    )

    @api.model
    def _l10n_do_bill_log(self, changes):
        """changes: (company, setting, old value, new value)"""
        self.sudo().create(
            [
                {
                    "company_id": company.id,
                    "setting": key,
                    "old_value": old or False,
                    "new_value": new or False,
                    "user_id": self.env.user.id,
                }
                for company, key, old, new in changes
            ]
        )

    def write(self, vals):
        # R50.2: nobody edits a history line (an empty write changes nothing).
        if self:
            raise UserError(
                self.env._("The history of the bill reading settings is kept.")
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(self.env._("The history of the bill reading settings is kept."))
