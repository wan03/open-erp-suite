from odoo import api, fields, models
from odoo.exceptions import UserError

from ..const import SETTING_NAMES


class L10nDoEcfImportSettingLog(models.Model):
    """R36.2: every change of a legal setting; nobody edits or deletes it."""

    _name = "l10n_do_ecf.import.setting_log"
    _description = "History of the e-CF import settings"
    _order = "changed_at desc, id desc"
    _rec_name = "setting"

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True, ondelete="restrict"
    )
    setting = fields.Selection(SETTING_NAMES, required=True, readonly=True)
    old_value = fields.Char(readonly=True)
    new_value = fields.Char(readonly=True)
    user_id = fields.Many2one("res.users", string="Changed by", readonly=True)
    changed_at = fields.Datetime(
        string="Changed at", readonly=True, default=fields.Datetime.now
    )

    def write(self, vals):
        # R36.2: nobody edits a history line (an empty write changes nothing).
        if self:
            raise UserError(
                self.env._("The history of the e-CF import settings is kept.")
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(self.env._("The history of the e-CF import settings is kept."))
