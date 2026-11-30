from odoo import api, fields, models

from ..const import BOX_KINDS, COLUMNS, box_definitions

INTERNAL = "l10n_do_dgii_returns_internal"
# Fields of a box the user may change while the return is draft or computed (R8).
USER_FIELDS = {"manual_amount", "manual_second", "overridden", "counterpart_account_id"}

_DEFINITIONS = {}


def definitions(kind, layout):
    key = (kind, layout)
    if key not in _DEFINITIONS:
        _DEFINITIONS[key] = {d["code"]: d for d in box_definitions(kind, layout)}
    return _DEFINITIONS[key]


class L10nDoDgiiReturnBox(models.Model):
    """R7: one box of a return (one column of a box in Anexo A section IX)."""

    _name = "l10n_do_dgii.return.box"
    _description = "DGII return box"
    _order = "return_id, sequence"

    return_id = fields.Many2one(
        "l10n_do_dgii.return", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(
        related="return_id.company_id", store=True, string="Company"
    )
    currency_id = fields.Many2one(related="return_id.currency_id")
    return_state = fields.Selection(related="return_id.state", string="Return state")
    code = fields.Char(required=True, index=True)
    form = fields.Selection(
        [("anexo", "Anexo A"), ("it1", "IT-1"), ("ir17", "IR-17"), ("r9c", "R9C")],
        required=True,
    )
    section = fields.Char(required=True)
    number = fields.Integer(string="Box", required=True)
    column = fields.Selection(COLUMNS)
    sequence = fields.Integer()
    kind = fields.Selection(BOX_KINDS, required=True)
    label_es = fields.Char(string="DGII name", required=True)
    label_en = fields.Char(string="Label", compute="_compute_label_en")
    has_quantity = fields.Boolean()
    has_second = fields.Boolean()
    has_rate = fields.Boolean()
    edit_amount = fields.Boolean()
    edit_second = fields.Boolean()
    overridable = fields.Boolean()
    has_counterpart = fields.Boolean()
    quantity = fields.Integer(readonly=True)
    amount = fields.Monetary(readonly=True)
    second_amount = fields.Monetary(
        readonly=True,
        help="Amount subject to ITBIS (Anexo A VI-VII), tax (IR-17 lines and "
        "complementary benefits) or amount withheld (R9C).",
    )
    rate = fields.Float(readonly=True, digits=(16, 2))
    value_hidden = fields.Boolean(
        readonly=True, help="The form leaves this box empty (Anexo 54, R38)."
    )
    computed_quantity = fields.Integer(readonly=True)
    computed_amount = fields.Monetary(readonly=True)
    computed_second = fields.Monetary(readonly=True)
    manual_amount = fields.Monetary(
        help="Typed amount of a manual box (for Anexo 34, an addition to the "
        "total invoiced; for IR-17 complementary benefits, the taxable amount)."
    )
    manual_second = fields.Monetary(help="Typed amount subject to ITBIS.")
    overridden = fields.Boolean(
        help="The typed amount replaces the default taken from the previous "
        "period's return."
    )
    counterpart_account_id = fields.Many2one(
        "account.account",
        string="Counterpart account",
        help="Account the closing entry uses for this reduction of the amount to "
        "pay.",
    )
    source_ids = fields.One2many("l10n_do_dgii.return.source", "box_id", "Sources")
    source_count = fields.Integer(compute="_compute_source_count")
    previous_amount = fields.Monetary(readonly=True)
    previous_quantity = fields.Integer(readonly=True)
    differs = fields.Boolean(
        readonly=True, help="Differs from the previous version of the return."
    )

    def _compute_label_en(self):
        for box in self:
            ret = box.return_id
            definition = definitions(ret.kind, ret.layout).get(box.code)
            label = definition["label_en"] if definition else ""
            box.label_en = self.env._(label) if label else ""

    @api.depends("source_ids")
    def _compute_source_count(self):
        for box in self:
            box.source_count = len(box.source_ids)

    def write(self, vals):
        if self.env.context.get(INTERNAL):
            return super().write(vals)
        self.return_id._check_editable()
        if "manual_amount" in vals and "overridden" not in vals:
            overridable = self.filtered("overridable")
            if overridable:
                super(L10nDoDgiiReturnBox, overridable).write({"overridden": True})
        res = super().write(vals)
        if USER_FIELDS & set(vals):
            self.return_id._mark_needs_compute()
        return res

    def action_open_sources(self):
        """R7: the documents or journal items that make up a computed box."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._(
                "Sources of box %(number)s (%(label)s)",
                number=self.number,
                label=self.label_en,
            ),
            "res_model": "l10n_do_dgii.return.source",
            "views": [(False, "list")],
            "domain": [("box_id", "=", self.id)],
        }
