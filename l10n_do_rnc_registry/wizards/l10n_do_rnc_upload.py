import base64
import binascii

from odoo import fields, models
from odoo.exceptions import UserError


class L10nDoRncUpload(models.TransientModel):
    """R48: load DGII's list from a file the administrator downloaded."""

    _name = "l10n_do_rnc.upload"
    _description = "Upload the DGII taxpayer list"

    file = fields.Binary(required=True, attachment=False)
    file_name = fields.Char()

    def action_upload(self):
        self.ensure_one()
        Run = self.env["l10n_do_rnc.import"]
        Run._check_manager()
        name = (self.file_name or "").strip()
        if not name.lower().endswith((".zip", ".csv", ".txt")):
            raise UserError(
                self.env._(
                    "Upload DGII's ZIP file, or the .csv or .txt list inside it."
                )
            )
        try:
            data = base64.b64decode(self.file or b"")
        except (binascii.Error, ValueError) as error:
            raise UserError(self.env._("The file could not be read.")) from error
        if not data:
            raise UserError(self.env._("The file is empty."))
        run = Run._start_run("upload", user=self.env.user, file_name=name)
        run = run.sudo()
        run.attachment_id = run._attach(data, name)
        run.message_subscribe(partner_ids=self.env.user.partner_id.ids)
        Run._trigger_job()
        return {
            "type": "ir.actions.act_window",
            "res_model": "l10n_do_rnc.import",
            "res_id": run.id,
            "view_mode": "form",
            "target": "current",
        }
