from odoo import api, fields, models
from odoo.exceptions import UserError

from ..const import ACCEPTED_STATES, TAX_CREDIT_REASON


class AccountMoveReversal(models.TransientModel):
    _inherit = "account.move.reversal"

    # R127: replace an accepted consumer invoice (32) by a tax-credit invoice (31).
    l10n_do_ecf_tax_credit_available = fields.Boolean(
        compute="_compute_l10n_do_ecf_tax_credit_available"
    )
    l10n_do_ecf_tax_credit_invoice = fields.Boolean(
        string="Issue a tax-credit invoice for this sale",
        help="Only with Reverse and Create Invoice: the consumer invoice is voided "
        "by a credit note, and the new draft is a type 31 for the chosen buyer that "
        "references the consumer invoice with modification code 5.",
    )
    l10n_do_ecf_tax_credit_partner_id = fields.Many2one(
        "res.partner", string="Buyer of the tax-credit invoice"
    )

    @api.depends("move_ids")
    def _compute_l10n_do_ecf_tax_credit_available(self):
        for wizard in self:
            move = wizard.move_ids._origin
            wizard.l10n_do_ecf_tax_credit_available = bool(
                len(move) == 1
                and move.move_type == "out_invoice"
                and move.company_id._l10n_do_ecf_is_active()
                and move.l10n_do_ecf_type_code == "32"
                and move.l10n_do_ecf_state in ACCEPTED_STATES
            )

    @api.onchange("l10n_do_ecf_tax_credit_invoice")
    def _onchange_l10n_do_ecf_tax_credit_invoice(self):
        if self.l10n_do_ecf_tax_credit_invoice and not self.reason:
            self.reason = TAX_CREDIT_REASON

    def _l10n_do_ecf_tax_credit(self):
        """R127: whether the wizard issues a tax-credit invoice, after checking
        that it may."""
        self.ensure_one()
        if not self.l10n_do_ecf_tax_credit_invoice:
            return False
        if not self.l10n_do_ecf_tax_credit_available:
            raise UserError(
                self.env._(
                    "A tax-credit invoice can replace only a consumer invoice (type "
                    "32) that DGII accepted."
                )
            )
        if not self.l10n_do_ecf_tax_credit_partner_id:
            raise UserError(self.env._("Choose the buyer of the tax-credit invoice."))
        return True

    def refund_moves(self):
        # EXTENDS account (R127: only together with Reverse and Create Invoice)
        if any(wizard._l10n_do_ecf_tax_credit() for wizard in self):
            raise UserError(
                self.env._(
                    "A tax-credit invoice is issued only with Reverse and Create "
                    "Invoice."
                )
            )
        return super().refund_moves()

    def modify_moves(self):
        # EXTENDS account (R127)
        for wizard in self:
            if wizard._l10n_do_ecf_tax_credit() and not wizard.reason:
                wizard.reason = TAX_CREDIT_REASON
        return super().modify_moves()

    def _prepare_default_reversal(self, move):
        # EXTENDS account (R36: RazonModificacion from the wizard's reason)
        values = super()._prepare_default_reversal(move)
        if move.company_id._l10n_do_ecf_is_active():
            if self.reason:
                values["l10n_do_ecf_modification_reason"] = self.reason[:90]
            # R117.4, R116: the reverse of a credit note is an ordinary invoice
            # or bill, typed by R7 once created (account.move._reverse_moves),
            # never a copy of the credit note's type.
            if move.move_type in ("out_refund", "in_refund"):
                values["l10n_latam_document_type_id"] = False
        return values

    def _modify_default_reverse_values(self, origin_move):
        # EXTENDS account (R127, R126.1): the draft copy is a type 31 for the
        # chosen buyer that references the consumer invoice with code 5.
        data = super()._modify_default_reverse_values(origin_move)
        if self.l10n_do_ecf_tax_credit_invoice and self._l10n_do_ecf_tax_credit():
            buyer = self.l10n_do_ecf_tax_credit_partner_id
            document_type = self.env["l10n_latam.document.type"].search(
                [("country_id.code", "=", "DO"), ("code", "=", "31")], limit=1
            )
            position = (
                self.env["account.fiscal.position"]
                .with_company(origin_move.company_id)
                ._get_fiscal_position(buyer)
            )
            data.update(
                {
                    "partner_id": buyer.id,
                    "partner_shipping_id": buyer.id,
                    "fiscal_position_id": position.id,
                    "l10n_latam_document_type_id": document_type.id,
                    "l10n_do_ecf_modified_ncf": origin_move.l10n_do_ecf_encf,
                    "l10n_do_ecf_modified_date": origin_move.invoice_date,
                    "l10n_do_ecf_modification_code": "5",
                }
            )
        return data
