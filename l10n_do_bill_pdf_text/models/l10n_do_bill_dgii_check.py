"""R49: a person's record of a DGII validity check, kept on the bill."""

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..const import DGII_RESULTS, MAX_NOTE


class L10nDoBillDgiiCheck(models.Model):
    _name = "l10n_do_bill.dgii_check"
    _description = "DGII validity check of a vendor bill"
    _order = "move_id, checked_at desc, id desc"
    _rec_name = "result"

    move_id = fields.Many2one(
        "account.move", string="Bill", required=True, index=True, readonly=True
    )
    company_id = fields.Many2one(related="move_id.company_id", store=True)
    result = fields.Selection(DGII_RESULTS, required=True, readonly=True)
    note = fields.Text(readonly=True)
    url = fields.Char(string="Link shown", readonly=True)
    user_id = fields.Many2one(
        "res.users", string="Checked by", required=True, readonly=True
    )
    checked_at = fields.Datetime(string="Checked at", required=True, readonly=True)

    @api.constrains("note")
    def _check_note(self):
        for record in self:
            if record.note and len(record.note) > MAX_NOTE:
                raise ValidationError(
                    self.env._(
                        "The note of a DGII check has at most %(count)s characters.",
                        count=MAX_NOTE,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        # R49: the user and time are the server's.
        for vals in vals_list:
            vals["user_id"] = self.env.uid
            vals["checked_at"] = fields.Datetime.now()
        records = super().create(vals_list)
        for move in records.move_id:
            move.l10n_do_bill_reading_id._l10n_do_bill_refresh()
        return records

    def write(self, vals):
        # R49: records cannot be edited.
        if self:
            raise UserError(self.env._("A record of a DGII check cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(self.env._("A record of a DGII check cannot be deleted."))
