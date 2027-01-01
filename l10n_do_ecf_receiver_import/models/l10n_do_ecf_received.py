"""Imported records on the receiver's received e-CF (spec R19-R26, R28, R30)."""

import logging
from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_ecf.models.l10n_do_ecf_client import (
    DgiiError,
    extract_message,
)
from odoo.addons.l10n_do_ecf_receiver.const import DGII_ACCEPTED
from odoo.addons.l10n_do_ecf_receiver.models.l10n_do_ecf_received_bill import (
    REPLACEMENT_CODE,
)
from odoo.addons.l10n_do_ecf_receiver.models.l10n_do_ecf_received_dgii import (
    STATUS_PATH,
    _answer_text,
)
from odoo.addons.l10n_do_ecf_receiver.tools.xmlcheck import text

from ..const import CHANNELS
from .bill_builder import ImportBillBuilder

_logger = logging.getLogger(__name__)


class L10nDoEcfReceived(models.Model):
    _inherit = "l10n_do_ecf.received"

    # R22, R23: "imported" counts as "received" everywhere the receiver acts.
    receipt_state = fields.Selection(
        selection_add=[("imported", "Imported")],
        ondelete={"imported": "set null"},
    )
    # Data: existing records get the channel "service" at installation.
    l10n_do_ecf_imp_channel = fields.Selection(
        CHANNELS, string="Channel", default="service", readonly=True, index=True
    )
    l10n_do_ecf_imp_line_id = fields.Many2one(
        "l10n_do_ecf.import.line", string="Import line", readonly=True, index=True
    )
    l10n_do_ecf_imp_batch_id = fields.Many2one(
        related="l10n_do_ecf_imp_line_id.batch_id", string="Import"
    )
    l10n_do_ecf_imp_user_id = fields.Many2one(
        "res.users", string="Imported by", readonly=True
    )
    l10n_do_ecf_imp_sender = fields.Char(string="Sender address", readonly=True)
    l10n_do_ecf_imp_subject = fields.Char(string="E-mail subject", readonly=True)
    l10n_do_ecf_imp_filename = fields.Char(string="Imported file name", readonly=True)

    # ------------------------------------------------------------------
    # R23: imported counts as received
    # ------------------------------------------------------------------

    def _l10n_do_ecf_imp_counts_received(self):
        self.ensure_one()
        return self.receipt_state in ("received", "imported")

    @api.depends("receipt_state")
    def _compute_can_decide(self):
        # EXTENDS l10n_do_ecf_receiver (R23, R53): an imported e-CF can be
        # approved or rejected like a received one (Q3).
        res = super()._compute_can_decide()
        for record in self.filtered(lambda r: r.receipt_state == "imported"):
            pending = (
                record.dgii_state in DGII_ACCEPTED and not record.approval_decision
            )
            record.approval_pending = pending
            record.can_decide = pending and (
                record.environment == record.company_id.l10n_do_ecf_environment
            )
        return res

    def _search_approval_pending(self, operator, value):
        # EXTENDS l10n_do_ecf_receiver (R23)
        if operator not in ("=", "!=") or not isinstance(value, bool):
            return NotImplemented
        domain = [
            ("receipt_state", "in", ("received", "imported")),
            ("dgii_state", "in", list(DGII_ACCEPTED)),
            ("approval_decision", "=", False),
        ]
        if (operator == "=") == value:
            return domain
        return ["!", *domain]

    def action_check_dgii_status(self):
        # EXTENDS l10n_do_ecf_receiver (R23, receiver R32)
        imported = self.sudo().filtered(lambda r: r.receipt_state == "imported")
        for record in imported:
            record._check_dgii_status(manual=True)
        return super(L10nDoEcfReceived, self - imported).action_check_dgii_status()

    def action_create_bill(self):
        # EXTENDS l10n_do_ecf_receiver (R19.1, receiver R52: Create bill)
        imported = self.sudo().filtered(lambda r: r.receipt_state == "imported")
        for record in imported:
            if not record.bill_id and record.bill_state != "not_applicable":
                record._create_bill()
                record.l10n_do_ecf_imp_line_id._l10n_do_ecf_imp_after_bill()
        return super(L10nDoEcfReceived, self - imported).action_create_bill()

    # ------------------------------------------------------------------
    # R26: delivery through the reception service after an import
    # ------------------------------------------------------------------

    def _check_received(self, root, company, duplicate):
        # EXTENDS l10n_do_ecf_receiver (R26.2): a different file whose key has
        # an imported record is a duplicate (code 3).
        if not duplicate:
            duplicate = self.search_count(
                [
                    ("company_id", "=", self.company_id.id),
                    ("environment", "=", self.environment),
                    ("supplier_rnc", "=", self.supplier_rnc),
                    ("encf", "=", self.encf),
                    ("id", "!=", self.id),
                    ("receipt_state", "=", "imported"),
                ],
                limit=1,
            )
        return super()._check_received(root, company, duplicate)

    def _answer(self, code, reason):
        # EXTENDS l10n_do_ecf_receiver (R26.1): the same file again, after an
        # import. When the service's own checks pass, the ARECF goes on the
        # imported record and its verdict becomes "received"; its channel, its
        # DGII status and its bill stay. When they fail, the supplier gets the
        # refusal and the imported record is left as it was.
        self.ensure_one()
        if self.receipt_state != "imported":
            return super()._answer(code, reason)
        problems = self.company_id._l10n_do_ecf_certificate_problems()
        if problems:
            return {
                "status": 503,
                "verdict": "unanswered",
                "reason_code": code,
                "internal_reason": "the company cannot sign: " + " ".join(problems),
            }
        signed = self._build_arecf(code)
        if code:
            return {
                "status": 200,
                "body": signed,
                "verdict": "not_received",
                "reason_code": code,
                "internal_reason": reason,
            }
        self._attach(f"ARECF{self.filename}", signed, "arecf_attachment_id")
        self.write({"receipt_state": "received", "reason_code": False})
        return {
            "status": 200,
            "body": signed,
            "verdict": "received",
            "reason_code": None,
            "internal_reason": "already imported: receipt sent, verdict received",
        }

    # ------------------------------------------------------------------
    # R24, R30: DGII's status of an imported record
    # ------------------------------------------------------------------

    def _check_dgii_status(self, manual=False):
        # EXTENDS l10n_do_ecf_receiver (R23, receiver R30-R32)
        self.ensure_one()
        if self.receipt_state != "imported":
            return super()._check_dgii_status(manual)
        self._l10n_do_ecf_imp_check_dgii(manual)

    def _l10n_do_ecf_imp_check_dgii(self, manual=False):
        """Receiver R30 for an imported record, the same query and the same
        outcomes.

        :returns: "error" after a transport error (R25: DGII is then treated as
            down for the rest of the upload), else the DGII status.
        """
        self.ensure_one()
        if self.environment == "certecf":
            self.write({"dgii_state": "not_checkable", "dgii_next_check_at": False})
            return "not_checkable"
        company = self.company_id
        url = company._l10n_do_ecf_dgii_url(STATUS_PATH, environment=self.environment)
        params = {
            "rncemisor": self.supplier_rnc,
            "ncfelectronico": self.encf,
            "rnccomprador": self.buyer_rnc,
            "codigoseguridad": self.security_code,
        }
        now = fields.Datetime.now()
        try:
            response = self.env["l10n_do_ecf.client"]._call(
                company, "GET", url, params=params, environment=self.environment
            )
        except DgiiError as error:
            self.write({"dgii_error": error.message})
            self._plan_next_dgii_check(now, manual)
            return "error"
        verdict, data = self._dgii_verdict(response)
        if verdict is None:
            self.write(
                {
                    "dgii_error": self.env._(
                        "Unexpected answer: %s", extract_message(response.content)
                    )
                }
            )
            self._plan_next_dgii_check(now, manual)
            return self.dgii_state
        self.write(
            {
                "dgii_answer": response.content.decode("utf-8", "replace")[:4000],
                "dgii_answer_at": now,
                "dgii_last_answer": _answer_text(data),
                "dgii_error": False,
            }
        )
        if verdict == "pending":
            self._plan_next_dgii_check(now, manual)
            return "pending"
        self.write(
            {
                "dgii_state": verdict,
                "dgii_last_check_at": now,
                "dgii_check_count": self.dgii_check_count + 1,
                "dgii_next_check_at": False,
            }
        )
        if verdict in DGII_ACCEPTED:
            self._compare_dgii_data(data)
        elif verdict == "rejected":
            self._on_dgii_rejected()
        return verdict

    def _l10n_do_ecf_imp_first_check(self, run):
        """R24, R25: the first DGII check, before the bill."""
        self.ensure_one()
        company = self.company_id
        later = {
            "dgii_state": "pending",
            "dgii_next_check_at": self.received_at + timedelta(minutes=1),
        }
        if company.l10n_do_ecf_offline:
            self.write(later)
            return
        if self.environment == "certecf":
            self.write({"dgii_state": "not_checkable", "dgii_next_check_at": False})
            return
        if run.dgii_down:
            self.write(later)
            return
        outcome = self.with_context(
            l10n_do_ecf_imp_timeout=run.timeout
        )._l10n_do_ecf_imp_check_dgii()
        if outcome == "error":
            run.dgii_down = True
            self.write(later)

    # ------------------------------------------------------------------
    # R28: the bill
    # ------------------------------------------------------------------

    def _l10n_do_ecf_imp_journal(self):
        """R28.1: the entry's journal when it is a purchase journal of the
        company; otherwise the receiver's journal; otherwise the company's first
        purchase journal."""
        self.ensure_one()
        company = self.company_id
        candidates = [
            self.env["account.journal"].browse(
                self.env.context.get("l10n_do_ecf_imp_journal_id")
            ),
            self.l10n_do_ecf_imp_line_id.batch_id.journal_id,
            company.l10n_do_ecf_rcv_journal_id,
            company._l10n_do_ecf_rcv_default_journal(),
        ]
        for journal in candidates:
            journal = journal.exists()
            if journal and journal.type == "purchase" and journal.company_id == company:
                return journal
        raise UserError(
            self.env._("The company %s has no purchase journal.", company.name)
        )

    def _l10n_do_ecf_imp_target(self):
        """R28.3: the existing draft the bill is built into (R14.3, R15)."""
        move = (
            self.env["account.move"]
            .browse(self.env.context.get("l10n_do_ecf_imp_target_move_id"))
            .exists()
        )
        if (
            move
            and move.state == "draft"
            and move.company_id == self.company_id
            and not move.invoice_line_ids
            and not move.l10n_do_ecf_rcv_received_id
        ):
            return move
        return self.env["account.move"]

    def _build_bill(self):
        # EXTENDS l10n_do_ecf_receiver (R28): an imported e-CF is built by the
        # receiver's bill building, in the entry's journal, possibly into an
        # existing draft, with the legal settings of section F.
        self.ensure_one()
        if self.receipt_state != "imported":
            return super()._build_bill()
        root = self._xml_root()
        if text(root, "InformacionReferencia/CodigoModificacion") == REPLACEMENT_CODE:
            return self._replacement_without_bill(root)
        company = self.company_id
        journal = self._l10n_do_ecf_imp_journal()
        target = self._l10n_do_ecf_imp_target()
        builder = ImportBillBuilder(self, root, journal)
        builder.match_supplier()
        lines = builder.item_lines() + builder.adjustment_lines()
        builder.totals_withholding()
        values = {
            "move_type": "in_refund" if self.ecf_type == "34" else "in_invoice",
            "company_id": company.id,
            "journal_id": journal.id,
            "partner_id": builder.partner.id,
            "ref": self.encf,
            "invoice_date": self.issue_date,
            "currency_id": builder.currency.id,
            "narration": text(root, "Encabezado/IdDoc/TerminoPago") or False,
            "l10n_do_ecf_rcv_received_id": self.id,
            "invoice_line_ids": [Command.create(line) for line in lines],
            **builder.reference_values(self.ecf_type),
            **self._606_values(root),
        }
        due = text(root, "Encabezado/IdDoc/FechaLimitePago")
        if due:
            values["invoice_payment_term_id"] = False
            values["invoice_date_due"] = fields.Date.to_date(
                "-".join(reversed(due.split("-")))
            )
        # R38: S2 "document" is the receiver's rate (1 / TipoCambio); with
        # "company", Community computes the rate of the bill date.
        if builder.foreign and company.l10n_do_ecf_imp_currency_rate != "company":
            values["invoice_currency_rate"] = 1 / builder.exchange_rate
        Move = (
            self.env["account.move"]
            .with_company(company)
            .with_context(
                default_move_type=values["move_type"],
                l10n_do_ecf_rcv_no_recheck=True,
            )
        )
        if target:
            # R28.3: values set by Community's message_new are replaced.
            move = target.with_context(l10n_do_ecf_rcv_no_recheck=True)
            move.write(values)
        else:
            move = Move.create(values)
        self._attach_to_bill(move, main=True)
        self.write(
            {
                "bill_id": move.id,
                "bill_state": "created",
                "bill_error": False,
                "withholding_itbis": builder.withholding_itbis,
                "withholding_isr": builder.withholding_isr,
                **self._reference_fields(root),
            }
        )
        # Reasons found by the first DGII check, before the bill existed.
        self.reason_ids.filtered(lambda r: not r.bill_id).sudo().write(
            {"bill_id": move.id}
        )
        for code, message, line_number, check_key in builder.reasons:
            self._add_reason(code, message, line_number, move, check_key)
        totals = self._totals_message(move, root)
        if totals:
            self._add_reason("totals_mismatch", totals, 0, move)
        if self.reason_ids.filtered("is_open"):
            self._schedule_review(
                self.env._("The bill of e-CF %s needs review.", self.encf)
            )
        return move
