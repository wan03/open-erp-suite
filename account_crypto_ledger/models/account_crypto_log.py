# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError


class AccountCryptoLog(models.Model):
    """One row per event; rows are never changed nor deleted (spec R35,
    R66). Connector modules add kinds and fill the request columns."""

    _name = "account.crypto.log"
    _description = "Crypto asset log"
    _order = "time desc, id desc"

    time = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    user_id = fields.Many2one(
        "res.users", required=True, default=lambda self: self.env.user, readonly=True
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        readonly=True,
    )
    kind = fields.Selection(
        [
            ("setting_change", "Setting change"),
            ("movement_posted", "Movement posted"),
            ("movement_cancelled", "Movement cancelled"),
            ("error", "Error"),
        ],
        required=True,
        readonly=True,
    )
    res_model = fields.Char(string="Model", readonly=True)
    res_id = fields.Many2oneReference(model_field="res_model", readonly=True)
    summary = fields.Char(required=True, readonly=True)
    details = fields.Json(readonly=True)
    request_method = fields.Char(readonly=True)
    request_path = fields.Char(readonly=True)
    request_params = fields.Json(string="Parameters", readonly=True)
    http_status = fields.Integer(string="HTTP status", readonly=True)
    duration = fields.Float(string="Duration (s)", readonly=True)

    def write(self, vals):
        if self:
            raise UserError(self.env._("Crypto log rows cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(self.env._("Crypto log rows cannot be deleted."))

    @api.model
    def _crypto_log(
        self, kind, summary, record=None, company=None, details=None, **request
    ):
        return self.sudo().create(
            {
                "kind": kind,
                "summary": summary,
                "res_model": record._name if record else False,
                "res_id": record.id if record else False,
                "company_id": (company or self.env.company).id,
                "user_id": self.env.user.id,
                "details": details or {},
                **request,
            }
        )
