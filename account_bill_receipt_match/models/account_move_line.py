# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import float_compare, float_is_zero, float_round

# Fields that only the release paths (R15-R19) may write (R20).
PROTECTED_LINE_FIELDS = {"receipt_released_qty"}
RELEASE_WRITE_KEY = "receipt_match_release_write"

# Inputs of the comparison (R5-R10, R13). Changing one of them on a PO line or
# on any bill or credit line of that PO line recomputes every line of it.
EXCESS_DEPENDS = (
    "receipt_checked",
    "quantity",
    "product_uom_id",
    "parent_state",
    "sequence",
    "company_id",
    "move_id.invoice_date",
    "move_id.move_type",
    "move_id.line_ids.quantity",
    "move_id.line_ids.sequence",
    "move_id.line_ids.purchase_line_id",
    "move_id.line_ids.product_uom_id",
    "purchase_line_id.qty_received",
    "purchase_line_id.product_qty",
    "purchase_line_id.product_uom_id",
    "purchase_line_id.order_id.force_received",
    "purchase_line_id.invoice_lines.quantity",
    "purchase_line_id.invoice_lines.product_uom_id",
    "purchase_line_id.invoice_lines.parent_state",
    "purchase_line_id.invoice_lines.sequence",
    "purchase_line_id.invoice_lines.display_type",
    "purchase_line_id.invoice_lines.is_downpayment",
    "purchase_line_id.invoice_lines.company_id",
    "purchase_line_id.invoice_lines.move_id.invoice_date",
    "purchase_line_id.invoice_lines.move_id.move_type",
)


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    receipt_checked = fields.Boolean(
        string="Checked against receipts",
        compute="_compute_receipt_checked",
        store=True,
        help="This bill line is compared with what was received on its purchase "
        "order line.",
    )
    receipt_received_qty = fields.Float(
        string="Received",
        compute="_compute_receipt_figures",
        digits="Product Unit",
    )
    receipt_credited_qty = fields.Float(
        string="Credited",
        compute="_compute_receipt_figures",
        digits="Product Unit",
    )
    receipt_allowed_qty = fields.Float(
        string="Allowed",
        compute="_compute_receipt_figures",
        digits="Product Unit",
    )
    receipt_billed_to_date_qty = fields.Float(
        string="Billed to date",
        compute="_compute_receipt_figures",
        digits="Product Unit",
    )
    receipt_excess_qty = fields.Float(
        string="Excess",
        compute="_compute_receipt_excess_qty",
        store=True,
        digits="Product Unit",
    )
    receipt_released_qty = fields.Float(
        string="Released",
        default=0.0,
        readonly=True,
        copy=False,
        digits="Product Unit",
    )
    receipt_uom_id = fields.Many2one(
        related="purchase_line_id.product_uom_id",
        string="Receipt Unit",
    )
    receipt_ordered_qty = fields.Float(
        related="purchase_line_id.product_qty",
        string="Ordered",
    )
    receipt_order_status = fields.Selection(
        related="purchase_line_id.order_id.receipt_status",
        string="Order Receipt Status",
        help="How much of the purchase order has been received.",
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends(
        "move_id.move_type",
        "display_type",
        "is_downpayment",
        "purchase_line_id",
        "purchase_line_id.is_downpayment",
        "purchase_line_id.qty_received_method",
        "purchase_line_id.product_id.type",
    )
    def _compute_receipt_checked(self):
        """R2: which bill lines are compared with receipts."""
        for line in self:
            line.receipt_checked = line._receipt_is_checked_line()

    def _receipt_is_checked_line(self):
        self.ensure_one()
        po_line = self.purchase_line_id
        if (
            self.move_id.move_type != "in_invoice"
            or self.display_type != "product"
            or not po_line
            or self.is_downpayment
            or po_line.is_downpayment
        ):
            return False
        if po_line.qty_received_method == "stock_moves":
            return True
        return (
            po_line.qty_received_method == "manual"
            and po_line.product_id.type == "service"
            and self.move_id.company_id.receipt_match_check_service
        )

    @api.depends(*EXCESS_DEPENDS)
    def _compute_receipt_excess_qty(self):
        figures = self._receipt_figures()
        for line in self:
            line.receipt_excess_qty = figures.get(line, {}).get("excess", 0.0)

    @api.depends(*EXCESS_DEPENDS)
    def _compute_receipt_figures(self):
        figures = self._receipt_figures()
        for line in self:
            values = figures.get(line, {})
            line.receipt_received_qty = values.get("received", 0.0)
            line.receipt_credited_qty = values.get("credited", 0.0)
            line.receipt_allowed_qty = values.get("allowed", 0.0)
            line.receipt_billed_to_date_qty = values.get("billed_to_date", 0.0)

    # ------------------------------------------------------------------
    # The comparison (R5-R10, R12)
    # ------------------------------------------------------------------

    def _receipt_qty_in_po_uom(self, po_line):
        """Quantity of this bill or credit line in the PO line's unit, unrounded."""
        self.ensure_one()
        if (
            self.product_uom_id
            and po_line.product_uom_id
            and self.product_uom_id != po_line.product_uom_id
        ):
            return self.product_uom_id._compute_quantity(
                self.quantity, po_line.product_uom_id, round=False
            )
        return self.quantity

    @api.model
    def _receipt_received_qty(self, po_line):
        """R5: received quantity of a PO line, in its unit."""
        received = po_line.qty_received
        if po_line.order_id.force_received and po_line.product_qty > received:
            received = po_line.product_qty
        return received

    @api.model
    def _receipt_counted_lines(self, po_line):
        """Lines of posted vendor bills and credits of a PO line (R6, R8, R42)."""
        return po_line.invoice_lines.filtered(
            lambda aml: aml.parent_state == "posted"
            and aml.move_id.move_type in ("in_invoice", "in_refund")
            and aml.display_type == "product"
            and not aml.is_downpayment
            and aml.company_id == po_line.company_id
        )

    @api.model
    def _receipt_rank_key(self, line):
        """R8: invoice date, bill id, line sequence, line id."""
        move = line.move_id
        return (
            move.invoice_date or date.min,
            move._origin.id or 0,
            line.sequence or 0,
            line._origin.id or 0,
        )

    def _receipt_figures(self):
        """Compute received, credited, allowed, billed to date and excess.

        Returns a dict ``{line: {...}}`` for the checked lines of ``self`` on
        posted or draft vendor bills. Draft bills get a preview (R12): their
        lines are ranked after every posted line of the same PO line.
        """
        digits = self.env["decimal.precision"].precision_get("Product Unit")
        groups = {}
        for line in self:
            if not line.receipt_checked or line.parent_state not in (
                "posted",
                "draft",
            ):
                continue
            preview_move = line.move_id if line.parent_state == "draft" else None
            groups.setdefault((line.purchase_line_id, preview_move), []).append(line)

        result = {}
        for (po_line, preview_move), lines in groups.items():
            per_line = self._receipt_po_line_figures(po_line, preview_move, digits)
            for line in lines:
                values = per_line.get(line)
                if values is None:
                    continue
                result[line] = values
        return result

    @api.model
    def _receipt_po_line_figures(self, po_line, preview_move, digits):
        posted = self._receipt_counted_lines(po_line)
        bill_lines = posted.filtered(lambda aml: aml.move_id.move_type == "in_invoice")
        credit_lines = posted - bill_lines
        preview_lines = self.browse()
        if preview_move is not None:
            preview_lines = preview_move.line_ids.filtered(
                lambda aml: aml.purchase_line_id == po_line
                and aml.display_type == "product"
                and not aml.is_downpayment
            )

        received = self._receipt_received_qty(po_line)
        credited = sum(
            line._receipt_qty_in_po_uom(po_line) for line in credit_lines
        ) + sum(
            -qty
            for qty in (
                line._receipt_qty_in_po_uom(po_line)
                for line in bill_lines | preview_lines
            )
            if qty < 0
        )

        ranked = sorted(
            bill_lines.filtered(lambda aml: aml.quantity > 0),
            key=self._receipt_rank_key,
        ) + sorted(
            preview_lines.filtered(lambda aml: aml.quantity > 0),
            key=lambda aml: (aml.sequence or 0, aml._origin.id or 0),
        )

        def allowed_for(line):
            # R7: the tolerance applies to a positive received quantity only,
            # with the settings of the bill's company (R42), unrounded.
            company = line.move_id.company_id
            tolerance = 0.0
            if float_compare(received, 0.0, precision_digits=digits) > 0:
                tolerance = received * company.receipt_match_tolerance / 100.0
            return received + credited + tolerance

        result = {}
        running = 0.0
        for line in ranked:
            allowed = allowed_for(line)
            qty = line._receipt_qty_in_po_uom(po_line)
            running += qty
            excess = min(qty, max(0.0, running - allowed))
            excess = float_round(excess, precision_digits=digits)
            if float_is_zero(excess, precision_digits=digits):
                excess = 0.0
            result[line] = {
                "received": received,
                "credited": credited,
                "allowed": allowed,
                "billed_to_date": running,
                "excess": excess,
            }
        # Lines with a quantity <= 0 have no excess (R9) but still show figures.
        for line in bill_lines | preview_lines:
            if line not in result:
                result[line] = {
                    "received": received,
                    "credited": credited,
                    "allowed": allowed_for(line),
                    "billed_to_date": 0.0,
                    "excess": 0.0,
                }
        return result

    # ------------------------------------------------------------------
    # Protection (R20)
    # ------------------------------------------------------------------

    @api.model
    def _receipt_check_protected_write(self, vals, protected):
        if protected.intersection(vals) and not (
            self.env.su and self.env.context.get(RELEASE_WRITE_KEY)
        ):
            raise AccessError(
                self.env._(
                    "The release of a receipt hold can only be changed with the "
                    "Release hold and Hold again buttons."
                )
            )

    def write(self, vals):
        self._receipt_check_protected_write(vals, PROTECTED_LINE_FIELDS)
        return super().write(vals)

    # ------------------------------------------------------------------
    # Payment registration from journal items (R26)
    # ------------------------------------------------------------------

    def action_register_payment(self, ctx=None):
        self.move_id._receipt_check_payable()
        return super().action_register_payment(ctx=ctx)
