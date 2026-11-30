from odoo import api, fields, models

from ..const import ENTRY_CLASSES, ENTRY_SIGNS, SEVERITIES

RECORD_MODELS = [
    ("account.move", "Journal entry"),
    ("account.move.line", "Journal item"),
    ("account.tax", "Tax"),
    ("res.partner", "Partner"),
    ("res.company", "Company"),
    ("l10n_do_dgii.report", "DGII format report"),
    ("l10n_do_dgii.return", "DGII return"),
]


class L10nDoDgiiReturnSource(models.Model):
    """R7: a document or journal item that makes up a computed box."""

    _name = "l10n_do_dgii.return.source"
    _description = "DGII return box source"
    _order = "box_id, id"

    box_id = fields.Many2one(
        "l10n_do_dgii.return.box", required=True, ondelete="cascade", index=True
    )
    return_id = fields.Many2one(
        related="box_id.return_id", store=True, string="Return", index=True
    )
    company_id = fields.Many2one(
        related="box_id.company_id", store=True, string="Company"
    )
    currency_id = fields.Many2one(related="box_id.currency_id")
    move_id = fields.Many2one("account.move", string="Journal entry", required=True)
    line_id = fields.Many2one("account.move.line", string="Journal item")
    account_id = fields.Many2one(
        related="line_id.account_id", string="Account", store=True
    )
    partner_id = fields.Many2one(related="move_id.partner_id", string="Partner")
    move_date = fields.Date(related="move_id.date", string="Date")
    amount = fields.Monetary(string="Amount contributed")
    base = fields.Monetary()
    tax_amount = fields.Monetary(
        string="Tax or withheld amount",
        help="The amount withheld (or ITBIS) of a withholding counted by its base.",
    )

    def action_open_move(self):
        self.ensure_one()
        return self.move_id._get_records_action()


class L10nDoDgiiReturnEntry(models.Model):
    """R30: a manual other operation (Anexo 9 or 10)."""

    _name = "l10n_do_dgii.return.entry"
    _description = "DGII return manual other operation"
    _order = "return_id, id"

    return_id = fields.Many2one(
        "l10n_do_dgii.return", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="return_id.company_id", store=True, string="Company"
    )
    currency_id = fields.Many2one(related="return_id.currency_id")
    name = fields.Char(string="Description", required=True)
    sign = fields.Selection(ENTRY_SIGNS, required=True, default="positive")
    it1_class = fields.Selection(ENTRY_CLASSES, string="IT-1 class", required=True)
    amount = fields.Monetary(required=True)
    quantity = fields.Integer(default=1)

    @api.model_create_multi
    def create(self, vals_list):
        entries = super().create(vals_list)
        entries.return_id._check_editable()
        entries.return_id._mark_needs_compute()
        return entries

    def write(self, vals):
        self.return_id._check_editable()
        res = super().write(vals)
        self.return_id._mark_needs_compute()
        return res

    def unlink(self):
        returns = self.return_id
        returns._check_editable()
        res = super().unlink()
        returns._mark_needs_compute()
        return res


class L10nDoDgiiReturnFinding(models.Model):
    """R52: one check result of a return."""

    _name = "l10n_do_dgii.return.finding"
    _description = "DGII return finding"
    _order = "return_id, severity, id"

    return_id = fields.Many2one(
        "l10n_do_dgii.return", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="return_id.company_id", store=True, string="Company"
    )
    box_id = fields.Many2one(
        "l10n_do_dgii.return.box", string="Box", ondelete="set null"
    )
    box_number = fields.Integer(related="box_id.number", string="Box number")
    box_form = fields.Selection(related="box_id.form", string="Form")
    severity = fields.Selection(SEVERITIES, required=True, default="error")
    message = fields.Char(required=True)
    record_ref = fields.Reference(RECORD_MODELS, string="Record to fix")

    def action_open_record(self):
        self.ensure_one()
        if not self.record_ref:
            return False
        return self.record_ref._get_records_action()
