# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R77: the payees of a termination by the death of the worker (art. 82,
ordinal 2): the people designated before the Ministry of Labour or a notary,
or, without one, those the officer enters in the order of art. 82, each with
their identity document and share."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError

BASES = [
    ("designado", "Designated before the Ministry of Labour or a notary"),
    ("orden_legal", "In the order of art. 82 (spouse, minor children, others)"),
]


class L10nDoPayrollTerminationPayee(models.Model):
    _name = "l10n_do.payroll.termination.payee"
    _description = "Payee of a termination"
    _order = "termination_id, sequence, id"

    termination_id = fields.Many2one(
        "l10n_do.payroll.termination",
        required=True,
        index=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(related="termination_id.company_id", store=True)
    sequence = fields.Integer(default=10)
    partner_id = fields.Many2one(
        "res.partner",
        string="Person",
        required=True,
        help="The contact the net pay of the settlement goes to.",
    )
    identification = fields.Char(
        string="Identity document",
        required=True,
        help="Cédula or passport number of the payee.",
    )
    basis = fields.Selection(
        BASES,
        string="Designation",
        required=True,
    )
    share = fields.Float(
        string="Share (%)",
        required=True,
        digits=(5, 2),
    )

    @api.constrains("share")
    def _check_share(self):
        for payee in self:
            if payee.share <= 0 or payee.share > 100:
                raise ValidationError(
                    self.env._("A payee's share is more than 0 % and at most 100 %.")
                )

    def write(self, vals):
        self.termination_id._l10n_do_check_payees_editable()
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        payees = super().create(vals_list)
        payees.termination_id._l10n_do_check_payees_editable()
        return payees

    @api.ondelete(at_uninstall=False)
    def _unlink_only_in_draft(self):
        self.termination_id._l10n_do_check_payees_editable()
