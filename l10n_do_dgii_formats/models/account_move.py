from datetime import datetime, timedelta, timezone

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..const import (
    EXPENSE_TYPES,
    PAYMENT_CODES,
    SERVICE_DETAILS,
    SERVICE_TYPES,
    VOID_REASONS,
    field_shape_ok,
    is_electronic,
    is_note_type,
    normalize_ncf,
)

DO_TZ = timezone(timedelta(hours=-4))  # Dominican time, no daylight saving
VENDOR_TYPES = ("in_invoice", "in_refund", "in_receipt")
CUSTOMER_TYPES = ("out_invoice", "out_refund")
NCF_FIELDS = ("l10n_do_dgii_fiscal_number", "l10n_do_dgii_modified_fiscal_number")
DRAFT_COMPUTED_FIELDS = (
    "l10n_do_dgii_modified_fiscal_number",
    "l10n_do_dgii_expense_type",
    "l10n_do_dgii_service_type",
    "l10n_do_dgii_service_detail",
)


def partner_identification(partner):
    """R11: digits of the partner's vat when its country is DO or empty, else the
    vat with spaces removed."""
    vat = partner.vat or ""
    if not partner.country_id or partner.country_id.code == "DO":
        return "".join(ch for ch in vat if ch.isdigit())
    return "".join(vat.split())


class AccountMove(models.Model):
    _inherit = "account.move"

    # R14, R15
    l10n_do_dgii_fiscal_number = fields.Char(
        string="Fiscal number (NCF)",
        size=19,
        copy=False,
        index="btree_not_null",
        tracking=True,
        help="The NCF or e-NCF printed on the supplier's document, or the "
        "pre-electronic NCF of a sale that is not issued as e-CF.",
    )
    l10n_do_dgii_modified_fiscal_number = fields.Char(
        string="Modified fiscal number",
        size=19,
        copy=False,
        index="btree_not_null",
        compute="_compute_l10n_do_dgii_modified_fiscal_number",
        store=True,
        readonly=False,
        help="For credit and debit notes: the NCF of the document the note modifies.",
    )
    # R16
    l10n_do_dgii_ecf_numbered = fields.Boolean(
        string="Numbered as e-CF", compute="_compute_l10n_do_dgii_ecf_numbered"
    )
    # R22-R24
    l10n_do_dgii_expense_type = fields.Selection(
        EXPENSE_TYPES,
        string="DGII expense type",
        compute="_compute_l10n_do_dgii_expense_type",
        store=True,
        readonly=False,
        help="Type of goods and services bought, reported in 606.",
    )
    # R42
    l10n_do_dgii_payment_method_override = fields.Selection(
        PAYMENT_CODES,
        string="DGII payment method",
        help="Leave empty to compute the 606 payment method from the payments.",
    )
    # R81
    l10n_do_dgii_void_date = fields.Date(string="Void date (608)", copy=False)
    l10n_do_dgii_void_reason = fields.Selection(
        VOID_REASONS, string="Void reason (608)", copy=False
    )
    # R87
    l10n_do_dgii_service_type = fields.Selection(
        SERVICE_TYPES,
        string="Service type (609)",
        compute="_compute_l10n_do_dgii_service",
        store=True,
        readonly=False,
    )
    l10n_do_dgii_service_detail = fields.Selection(
        SERVICE_DETAILS,
        string="Service detail (609)",
        compute="_compute_l10n_do_dgii_service",
        store=True,
        readonly=False,
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends("l10n_do_ecf_encf", "l10n_latam_document_type_id")
    def _compute_l10n_do_dgii_ecf_numbered(self):
        for move in self:
            move.l10n_do_dgii_ecf_numbered = bool(
                move.l10n_do_ecf_encf and move.l10n_do_ecf_type_code
            )

    @api.depends("reversed_entry_id", "debit_origin_id")
    def _compute_l10n_do_dgii_modified_fiscal_number(self):
        """R18: a note created from its origin starts with the origin's NCF."""
        for move in self:
            origin = move.reversed_entry_id or move.debit_origin_id
            if move.state != "draft" or not origin:
                continue
            move.l10n_do_dgii_modified_fiscal_number = (
                origin._l10n_do_dgii_reported_ncf() or False
            )

    @api.depends(
        "move_type",
        "partner_id",
        "invoice_line_ids.display_type",
        "invoice_line_ids.product_id",
        "invoice_line_ids.account_id",
        "invoice_line_ids.price_subtotal",
    )
    def _compute_l10n_do_dgii_expense_type(self):
        """R23, R24: computed while the vendor document is a draft, never after."""
        for move in self:
            if move.state != "draft":
                continue
            if move.move_type not in VENDOR_TYPES:
                move.l10n_do_dgii_expense_type = False
                continue
            move.l10n_do_dgii_expense_type = move._l10n_do_dgii_default_expense_type()

    def _l10n_do_dgii_default_expense_type(self):
        self.ensure_one()
        weights = {}
        for line in self.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        ):
            code = line._l10n_do_dgii_expense_type()
            if code:
                weights[code] = weights.get(code, 0.0) + abs(line.price_subtotal)
        if weights:
            # Largest amount; on a tie the lowest code.
            return min(weights, key=lambda code: (-round(weights[code], 2), code))
        return self.partner_id.commercial_partner_id.l10n_do_dgii_expense_type or False

    @api.depends("partner_id")
    def _compute_l10n_do_dgii_service(self):
        """R87: defaulted from the partner while the bill is a draft."""
        for move in self:
            if move.state != "draft":
                continue
            partner = move.partner_id.commercial_partner_id
            if move.move_type == "in_invoice" and partner:
                move.l10n_do_dgii_service_type = partner.l10n_do_dgii_service_type
                move.l10n_do_dgii_service_detail = partner.l10n_do_dgii_service_detail
            elif not move.l10n_do_dgii_service_type:
                move.l10n_do_dgii_service_type = False
                move.l10n_do_dgii_service_detail = False

    # ------------------------------------------------------------------
    # Fiscal numbers (R14-R21)
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_dgii_normalize_vals(self, vals):
        for name in NCF_FIELDS:
            if vals.get(name):
                vals[name] = normalize_ncf(vals[name]) or False
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._l10n_do_dgii_normalize_vals(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._l10n_do_dgii_normalize_vals(vals)
        res = super().write(vals)
        if "l10n_do_dgii_fiscal_number" in vals:
            self.filtered(
                lambda m: m.state == "posted"
            )._l10n_do_dgii_check_duplicates()
        return res

    @api.constrains(*NCF_FIELDS)
    def _check_l10n_do_dgii_fiscal_numbers(self):
        """R15"""
        for move in self:
            for name in NCF_FIELDS:
                value = move[name]
                if value and not field_shape_ok(value):
                    raise ValidationError(
                        self.env._(
                            "%(field)s: %(value)s is not a valid fiscal number. "
                            "Expected B + 2-digit type + 8 digits (11 characters), "
                            "E + 2-digit e-CF type + 10 digits (13 characters), "
                            "or A, P or Q + 18 digits (19 characters).",
                            field=move._fields[name].get_description(self.env)[
                                "string"
                            ],
                            value=value,
                        )
                    )

    def _l10n_do_dgii_reported_ncf(self):
        """R21: the e-NCF from l10n_do_ecf, else the fiscal-number field."""
        self.ensure_one()
        return (
            normalize_ncf(self.l10n_do_ecf_encf)
            or self.l10n_do_dgii_fiscal_number
            or ""
        )

    def _l10n_do_dgii_reported_modified_ncf(self):
        """R21: l10n_do_ecf's reference for the notes it numbers, else ours."""
        self.ensure_one()
        if self.l10n_do_ecf_encf and self.l10n_do_ecf_modified_ncf:
            return normalize_ncf(self.l10n_do_ecf_modified_ncf)
        return self.l10n_do_dgii_modified_fiscal_number or ""

    def _l10n_do_dgii_applies(self):
        self.ensure_one()
        return self.company_id.country_id.code == "DO"

    def _l10n_do_dgii_is_note(self):
        """R18: credit notes, debit notes, and documents whose NCF is a note type."""
        self.ensure_one()
        ncf = self._l10n_do_dgii_reported_ncf()
        return bool(
            self.move_type in ("in_refund", "out_refund")
            or self.debit_origin_id
            or (ncf and is_note_type(ncf))
        )

    def _l10n_do_dgii_check_duplicates(self):
        """R17: one posted vendor document per supplier and fiscal number; one
        posted customer document per pre-electronic fiscal number."""
        moves = self.filtered(
            lambda m: m.l10n_do_dgii_fiscal_number
            and m._l10n_do_dgii_applies()
            and m.move_type in VENDOR_TYPES + CUSTOMER_TYPES
        )
        if not moves:
            return
        candidates = self.search(
            [
                (
                    "l10n_do_dgii_fiscal_number",
                    "in",
                    moves.mapped("l10n_do_dgii_fiscal_number"),
                ),
                ("state", "=", "posted"),
                ("company_id", "in", moves.company_id.ids),
                ("move_type", "in", VENDOR_TYPES + CUSTOMER_TYPES),
            ]
        )
        for move in moves:
            vendor = move.move_type in VENDOR_TYPES
            if not vendor and move.l10n_do_dgii_ecf_numbered:
                continue
            identification = partner_identification(move.commercial_partner_id)
            for other in candidates:
                if (
                    other == move
                    or other.company_id != move.company_id
                    or other.l10n_do_dgii_fiscal_number
                    != move.l10n_do_dgii_fiscal_number
                    or (other.move_type in VENDOR_TYPES) != vendor
                ):
                    continue
                if vendor and (
                    partner_identification(other.commercial_partner_id)
                    != identification
                ):
                    continue
                if not vendor and other.l10n_do_dgii_ecf_numbered:
                    continue
                raise UserError(
                    self.env._(
                        "The fiscal number %(ncf)s is already used by %(other)s.",
                        ncf=move.l10n_do_dgii_fiscal_number,
                        other=other.display_name,
                    )
                )

    def _l10n_do_dgii_check_before_post(self):
        """R17, R18"""
        for move in self:
            if not move._l10n_do_dgii_applies() or not move.is_invoice(
                include_receipts=True
            ):
                continue
            ncf = move._l10n_do_dgii_reported_ncf()
            if (
                ncf
                and move._l10n_do_dgii_is_note()
                and not move._l10n_do_dgii_reported_modified_ncf()
                and not (move.move_type in CUSTOMER_TYPES and is_electronic(ncf))
            ):
                # TODO: question 2 on the issue: notes without any fiscal number
                # are not asked for the modified one.
                raise UserError(
                    self.env._(
                        "The note %(move)s needs the fiscal number of the document "
                        "it modifies.",
                        move=move.display_name,
                    )
                )
        self._l10n_do_dgii_check_duplicates()

    def _post(self, soft=True):
        # EXTENDS account
        # These fields are computed only while the move is a draft (R18, R24,
        # R87): compute pending values before the state changes.
        for name in DRAFT_COMPUTED_FIELDS:
            self.mapped(name)
        self._l10n_do_dgii_check_before_post()
        return super()._post(soft)

    # ------------------------------------------------------------------
    # 608 (R81)
    # ------------------------------------------------------------------

    def button_cancel(self):
        # EXTENDS account
        voided = self.filtered(
            lambda m: m.move_type in CUSTOMER_TYPES
            and m.state != "cancel"
            and m._l10n_do_dgii_applies()
            and m.l10n_do_dgii_fiscal_number
            and not is_electronic(m.l10n_do_dgii_fiscal_number)
            and not m.l10n_do_dgii_ecf_numbered
        )
        res = super().button_cancel()
        today = datetime.now(DO_TZ).date()
        # TODO: question 7 on the issue: the void reason is not required here; a
        # missing reason is a 608 row error.
        for move in voided.filtered(lambda m: not m.l10n_do_dgii_void_date):
            move.l10n_do_dgii_void_date = today
        return res


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _l10n_do_dgii_expense_type(self):
        """R23 step 1: product, else its category chain, else the account."""
        self.ensure_one()
        product = self.product_id
        if product.l10n_do_dgii_expense_type:
            return product.l10n_do_dgii_expense_type
        if product.categ_id:
            code = product.categ_id._l10n_do_dgii_expense_type()
            if code:
                return code
        return self.account_id.l10n_do_dgii_expense_type or False
