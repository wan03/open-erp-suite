# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import models


class DmsFile(models.Model):
    _inherit = "dms.file"

    def unlink(self):
        """Files of a deleted record's folder stay with the folder (issue
        #309, see `dms.field.mixin.unlink`)."""
        to_delete = self
        if self.env.context.get("dms_field_keep_folders"):
            kept = self.directory_id._kept_on_record_unlink()
            to_delete = self.filtered(lambda item: item.directory_id not in kept)
        return super(DmsFile, to_delete).unlink()
