from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..const import DGII_ACCEPTED, RECHECKED_REASONS


class AccountMove(models.Model):
    _inherit = "account.move"

    # R34, R61: the received e-CF the bill was built from.
    l10n_do_ecf_rcv_received_id = fields.Many2one(
        "l10n_do_ecf.received",
        string="Received e-CF",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    l10n_do_ecf_rcv_reason_ids = fields.One2many(
        "l10n_do_ecf.received.reason", "bill_id", string="Review reasons"
    )
    l10n_do_ecf_rcv_needs_review = fields.Boolean(
        string="Needs review",
        compute="_compute_l10n_do_ecf_rcv_needs_review",
        store=True,
        index=True,
    )
    l10n_do_ecf_rcv_reasons_text = fields.Text(
        string="Open review reasons", compute="_compute_l10n_do_ecf_rcv_reasons_text"
    )
    l10n_do_ecf_rcv_receipt_state = fields.Selection(
        string="Receipt verdict",
        related="l10n_do_ecf_rcv_received_id.receipt_state",
    )
    l10n_do_ecf_rcv_dgii_state = fields.Selection(
        string="DGII status of the received e-CF",
        related="l10n_do_ecf_rcv_received_id.dgii_state",
    )
    l10n_do_ecf_rcv_dgii_last_answer = fields.Char(
        string="DGII's last answer",
        related="l10n_do_ecf_rcv_received_id.dgii_last_answer",
    )
    l10n_do_ecf_rcv_dgii_answer_at = fields.Datetime(
        string="DGII's last answer at",
        related="l10n_do_ecf_rcv_received_id.dgii_answer_at",
    )
    l10n_do_ecf_rcv_mismatch_open = fields.Boolean(
        string="DGII data mismatch open",
        compute="_compute_l10n_do_ecf_rcv_reasons_text",
    )
    l10n_do_ecf_rcv_test_environment = fields.Boolean(
        string="Test environment",
        related="l10n_do_ecf_rcv_received_id.is_test_environment",
    )
    l10n_do_ecf_rcv_decision = fields.Selection(
        string="Commercial decision",
        related="l10n_do_ecf_rcv_received_id.approval_decision",
    )
    l10n_do_ecf_rcv_supplier_state = fields.Selection(
        string="Decision delivered to the supplier",
        related="l10n_do_ecf_rcv_received_id.supplier_state",
    )
    l10n_do_ecf_rcv_dgii_approval_state = fields.Selection(
        string="Decision copied to DGII",
        related="l10n_do_ecf_rcv_received_id.dgii_approval_state",
    )
    l10n_do_ecf_rcv_can_decide = fields.Boolean(
        related="l10n_do_ecf_rcv_received_id.can_decide"
    )
    l10n_do_ecf_rcv_withholding_itbis = fields.Float(
        string="Declared ITBIS withheld",
        related="l10n_do_ecf_rcv_received_id.withholding_itbis",
    )
    l10n_do_ecf_rcv_withholding_isr = fields.Float(
        string="Declared ISR withheld",
        related="l10n_do_ecf_rcv_received_id.withholding_isr",
    )
    l10n_do_ecf_rcv_modified_ncf = fields.Char(
        string="Modified NCF (received)",
        related="l10n_do_ecf_rcv_received_id.modified_ncf",
    )
    l10n_do_ecf_rcv_modification_code = fields.Char(
        string="Modification code (received)",
        related="l10n_do_ecf_rcv_received_id.modification_code",
    )
    l10n_do_ecf_rcv_modification_reason = fields.Char(
        string="Modification reason (received)",
        related="l10n_do_ecf_rcv_received_id.modification_reason",
    )

    @api.depends("l10n_do_ecf_rcv_reason_ids.is_open")
    def _compute_l10n_do_ecf_rcv_needs_review(self):
        """R48: needs review while a reason is open."""
        for move in self:
            move.l10n_do_ecf_rcv_needs_review = bool(
                move.l10n_do_ecf_rcv_reason_ids.filtered("is_open")
            )

    @api.depends("l10n_do_ecf_rcv_reason_ids.is_open")
    def _compute_l10n_do_ecf_rcv_reasons_text(self):
        for move in self:
            reasons = move.l10n_do_ecf_rcv_reason_ids.filtered("is_open")
            move.l10n_do_ecf_rcv_reasons_text = "\n".join(
                reasons.mapped("display_name")
            )
            move.l10n_do_ecf_rcv_mismatch_open = "dgii_data_mismatch" in reasons.mapped(
                "code"
            )

    # ------------------------------------------------------------------
    # 606 data (R65)
    # ------------------------------------------------------------------

    @api.depends("l10n_do_ecf_rcv_received_id")
    def _compute_l10n_do_dgii_expense_type(self):
        # EXTENDS l10n_do_dgii_formats (R65.2): the dependency on the received
        # e-CF, so that the fallback below is part of the computation.
        return super()._compute_l10n_do_dgii_expense_type()

    def _l10n_do_dgii_default_expense_type(self):
        # EXTENDS l10n_do_dgii_formats (R65.2): when the 606 computation (606 spec
        # R23) gives nothing, a bill of a received e-CF proposes the company's
        # default expense type for received e-CF.
        code = super()._l10n_do_dgii_default_expense_type()
        if code or not self.l10n_do_ecf_rcv_received_id:
            return code
        return self.company_id.l10n_do_ecf_rcv_expense_type or False

    def _l10n_do_ecf_rcv_check_fiscal_number(self, vals):
        """R65.1 (our design): on a bill of a received e-CF the fiscal number is
        the number of the signed document and cannot be changed."""
        if "l10n_do_dgii_fiscal_number" not in vals:
            return
        for move in self.filtered("l10n_do_ecf_rcv_received_id"):
            if vals["l10n_do_dgii_fiscal_number"] != (
                move.l10n_do_ecf_rcv_received_id.encf
            ):
                raise UserError(
                    self.env._(
                        "The fiscal number of %(bill)s is the e-NCF %(encf)s of the "
                        "received e-CF and cannot be changed.",
                        bill=move.display_name,
                        encf=move.l10n_do_ecf_rcv_received_id.encf,
                    )
                )

    # ------------------------------------------------------------------
    # Outside the issuer's flow (R34, issuer R6)
    # ------------------------------------------------------------------

    @api.depends("l10n_do_ecf_rcv_received_id")
    def _compute_l10n_latam_use_documents(self):
        # EXTENDS l10n_latam_invoice_document (R34): a bill of a received e-CF
        # carries no document type, whatever its journal uses.
        res = super()._compute_l10n_latam_use_documents()
        self.filtered("l10n_do_ecf_rcv_received_id").l10n_latam_use_documents = False
        return res

    def _l10n_do_ecf_applies(self):
        # EXTENDS l10n_do_ecf (R34): never in the issuer's sending flow.
        self.ensure_one()
        if self.l10n_do_ecf_rcv_received_id:
            return False
        return super()._l10n_do_ecf_applies()

    # ------------------------------------------------------------------
    # Posting (R47, R49)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_rcv_post_problem(self):
        """R49: why this bill may not be posted, or False."""
        self.ensure_one()
        record = self.l10n_do_ecf_rcv_received_id
        if not record:
            return False
        labels = dict(record._fields["dgii_state"]._description_selection(self.env))
        if record.is_test_environment:
            return self.env._(
                "%s comes from a DGII test environment and can never be posted.",
                self.display_name,
            )
        if self.l10n_do_ecf_rcv_needs_review:
            return self.env._(
                "%(bill)s needs review: %(reasons)s",
                bill=self.display_name,
                reasons=self.l10n_do_ecf_rcv_reasons_text,
            )
        if record.dgii_state not in DGII_ACCEPTED:
            return self.env._(
                "%(bill)s cannot be posted until DGII accepts the e-CF (DGII status: "
                "%(state)s).",
                bill=self.display_name,
                state=labels.get(record.dgii_state, record.dgii_state or "-"),
            )
        if record.approval_decision == "rejected":
            return self.env._(
                "%s was rejected commercially; the supplier is expected to cancel "
                "it with a credit note.",
                self.display_name,
            )
        return False

    def _post(self, soft=True):
        # EXTENDS account (R47, R49)
        for move in self:
            problem = move._l10n_do_ecf_rcv_post_problem()
            if problem:
                raise UserError(problem)
        return super()._post(soft)

    # ------------------------------------------------------------------
    # Review (R48)
    # ------------------------------------------------------------------

    def write(self, vals):
        self._l10n_do_ecf_rcv_check_fiscal_number(vals)
        res = super().write(vals)
        if not self.env.context.get("l10n_do_ecf_rcv_no_recheck"):
            self.filtered(
                lambda m: m.l10n_do_ecf_rcv_received_id and m.state == "draft"
            )._l10n_do_ecf_rcv_recheck()
        return res

    def _l10n_do_ecf_rcv_recheck(self):
        """R48: close the reasons that are no longer true once the bill is saved."""
        for move in self:
            record = move.l10n_do_ecf_rcv_received_id
            for reason in move.l10n_do_ecf_rcv_reason_ids.filtered(
                lambda r: r.is_open and r.code in RECHECKED_REASONS
            ):
                if not move._l10n_do_ecf_rcv_reason_holds(reason, record):
                    reason._close()

    def _l10n_do_ecf_rcv_reason_holds(self, reason, record):
        self.ensure_one()
        if reason.code in ("supplier_not_found", "supplier_ambiguous"):
            return not self.partner_id
        if reason.code == "currency_unknown":
            iso = (reason.check_key or "").partition(":")[2]
            return self.currency_id.name != iso
        if reason.code == "totals_mismatch":
            return bool(record._totals_message(self))
        if reason.code == "tax_unmapped":
            line_key, _sep, need = (reason.check_key or "").partition("|")
            lines = self.invoice_line_ids.filtered(
                lambda line: line.l10n_do_ecf_rcv_line_key == line_key
            )
            if not lines:
                return True
            taxes = lines.tax_ids
            if need.startswith("additional:"):
                code = need.partition(":")[2]
                return not taxes.filtered(
                    lambda t: t.l10n_do_ecf_additional_tax_code == code
                )
            return not taxes.filtered(lambda t: not t.l10n_do_ecf_additional_tax_code)
        return True

    def action_l10n_do_ecf_rcv_mark_reviewed(self):
        """R48: close every open reason except a DGII data mismatch (closed only
        under R31), with user and time in the chatter."""
        for move in self:
            reasons = move.l10n_do_ecf_rcv_reason_ids.filtered(
                lambda r: r.is_open and r.code != "dgii_data_mismatch"
            )
            if not reasons:
                continue
            reasons._close()
            move._message_log(
                body=self.env._(
                    "Marked as reviewed by %(user)s on %(time)s (closed: %(reasons)s).",
                    user=self.env.user.name,
                    time=fields.Datetime.to_string(fields.Datetime.now()),
                    reasons=", ".join(reasons.mapped("display_name")),
                )
            )

    # ------------------------------------------------------------------
    # Actions delegated to the received e-CF
    # ------------------------------------------------------------------

    def action_l10n_do_ecf_rcv_create_supplier(self):
        self.ensure_one()
        return self.l10n_do_ecf_rcv_received_id.action_create_supplier()

    def action_l10n_do_ecf_rcv_approve(self):
        self.ensure_one()
        return self.l10n_do_ecf_rcv_received_id.action_approve()

    def action_l10n_do_ecf_rcv_reject(self):
        self.ensure_one()
        return self.l10n_do_ecf_rcv_received_id.action_reject()

    def action_l10n_do_ecf_rcv_check_status(self):
        self.ensure_one()
        return self.l10n_do_ecf_rcv_received_id.action_check_dgii_status()

    def action_l10n_do_ecf_rcv_clear_mismatch(self):
        """R31: the "Clear DGII mismatch" form, for accounting managers only."""
        self.ensure_one()
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only an accounting manager can clear a DGII mismatch.")
            )
        return self.l10n_do_ecf_rcv_received_id.action_clear_dgii_mismatch()

    def action_l10n_do_ecf_rcv_open_received(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "l10n_do_ecf.received",
            "res_id": self.l10n_do_ecf_rcv_received_id.id,
            "view_mode": "form",
        }

    # ------------------------------------------------------------------
    # Deletion (R52)
    # ------------------------------------------------------------------

    def unlink(self):
        records = self.l10n_do_ecf_rcv_received_id.filtered(lambda r: r.bill_id & self)
        res = super().unlink()
        records.sudo().write({"bill_state": "none", "bill_id": False})
        return res


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    # R48: the document line a bill line comes from ("item:3", "adjustment:1").
    l10n_do_ecf_rcv_line_key = fields.Char(copy=False, readonly=True)
