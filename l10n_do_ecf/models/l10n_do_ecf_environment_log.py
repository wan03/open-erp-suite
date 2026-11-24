from odoo import fields, models

from ..const import ENVIRONMENTS


class L10nDoEcfEnvironmentLog(models.Model):
    _name = "l10n_do_ecf.environment.log"
    _description = "e-CF environment change"
    _order = "create_date desc, id desc"

    company_id = fields.Many2one("res.company", required=True, ondelete="cascade")
    old_environment = fields.Selection(ENVIRONMENTS, readonly=True)
    new_environment = fields.Selection(ENVIRONMENTS, readonly=True)
    user_id = fields.Many2one(
        "res.users", default=lambda self: self.env.user, readonly=True
    )
    change_date = fields.Datetime(default=fields.Datetime.now, readonly=True)
