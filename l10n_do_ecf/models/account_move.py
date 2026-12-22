import base64
import copy
import re
from datetime import timedelta, timezone
from urllib.parse import quote

from lxml import etree

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_round

from odoo.addons.account.models.account_move import AccountMove as AccountMoveBase
from odoo.addons.account.models.sequence_mixin import SequenceMixin

from ..const import (
    CATEGORY_DEFAULT_TYPE,
    CONTINGENCY_LEGEND,
    CREDIT_NOTE_ITBIS_DAYS,
    CREDIT_NOTE_TYPES,
    DEBIT_NOTE_TYPES,
    DO_TZ,
    ECF_STATES,
    ECF_TYPES,
    ENCF_RE,
    ENVIRONMENTS,
    FINAL_STATES,
    INCOME_TYPES,
    LATE_CREDIT_NOTE_TEXT,
    MODIFICATION_CODES,
    MODIFIED_NCF_RE,
    NO_EXPIRY_TYPES,
    NOTE_CODES,
    NOTE_TYPES,
    PURCHASE_TYPES,
    RFCE_THRESHOLD,
    SALE_INVOICE_TYPES,
    TYPE_PRINT_NAMES,
    VOID_STATES,
)
from ..tools import xmldsig, xmltools
from ..tools.ecf_builder import (
    B_SERIES_TYPES,
    INDICATOR_WORDS,
    EcfBuilder,
    referenced_type,
)

# R115: the types a note may modify, per side.
NOTE_BASES = {"customer": SALE_INVOICE_TYPES, "vendor": PURCHASE_TYPES}
# R7: l10n_do fiscal positions that decide the type.
POSITION_TYPES = {
    "position_gov": "45",
    "position_especial": "44",
    "position_nonformal": "41",
    "position_exterior": "47",
}
UNDRAFTABLE_STATES = (
    "to_send",
    "sent",
    "send_failed",
    "accepted",
    "accepted_conditional",
)


class AccountMove(models.Model):
    _inherit = "account.move"

    # TODO: confirm that changing these core indexes is acceptable (question 5 on
    # issue #6).
    # EXTENDS account / l10n_latam_invoice_document: the same e-NCF may exist once
    # per environment (R90, R94), e.g. E310000000001 in pre-certification and in
    # production. For moves without e-CF the column is empty and nothing changes.
    _unique_name = models.UniqueIndex(
        "(name, journal_id, COALESCE(l10n_do_ecf_environment, ''))"
        " WHERE (state = 'posted' AND name != '/'"
        " AND (l10n_latam_document_type_id IS NULL"
        " OR move_type NOT IN ('in_invoice', 'in_refund', 'in_receipt')))",
        "Another entry with the same name already exists.",
    )
    _unique_name_latam = models.UniqueIndex(
        "(name, commercial_partner_id, l10n_latam_document_type_id, company_id,"
        " COALESCE(l10n_do_ecf_environment, ''))"
        " WHERE (state = 'posted' AND name != '/'"
        " AND (l10n_latam_document_type_id IS NOT NULL"
        " AND move_type IN ('in_invoice', 'in_refund', 'in_receipt')))",
        "Another entry with the same name already exists.",
    )
    _unique_l10n_do_ecf_encf = models.UniqueIndex(
        "(company_id, l10n_do_ecf_environment, l10n_do_ecf_encf)"
        " WHERE l10n_do_ecf_encf IS NOT NULL AND state != 'cancel'",
        "This e-NCF is already used by another move.",
    )

    l10n_do_ecf_environment = fields.Selection(
        ENVIRONMENTS, string="e-CF environment", copy=False, readonly=True
    )
    l10n_do_ecf_encf = fields.Char(
        string="e-NCF", copy=False, readonly=True, index="btree_not_null", tracking=True
    )
    l10n_do_ecf_document_ids = fields.One2many(
        "l10n_do_ecf.document", "move_id", string="e-CF documents", readonly=True
    )
    # R70a: buyer responses whose signer is not trusted for the buyer.
    l10n_do_ecf_response_ids = fields.One2many(
        "l10n_do_ecf.response", "move_id", string="e-CF buyer responses", readonly=True
    )
    l10n_do_ecf_document_id = fields.Many2one(
        "l10n_do_ecf.document",
        compute="_compute_l10n_do_ecf_document_id",
        store=True,
        string="Latest e-CF document",
    )
    l10n_do_ecf_state = fields.Selection(
        ECF_STATES,
        string="e-CF state",
        compute="_compute_l10n_do_ecf_state",
        store=True,
        copy=False,
        tracking=True,
    )
    l10n_do_ecf_security_code = fields.Char(
        related="l10n_do_ecf_document_id.security_code", string="Security code"
    )
    l10n_do_ecf_signed_at = fields.Datetime(
        related="l10n_do_ecf_document_id.signed_at", string="Signature time"
    )
    l10n_do_ecf_needs_review = fields.Boolean(
        related="l10n_do_ecf_document_id.needs_review", string="e-CF needs review"
    )
    l10n_do_ecf_contingency = fields.Boolean(
        related="l10n_do_ecf_document_id.is_contingency", string="Issued in contingency"
    )
    l10n_do_ecf_dgii_messages = fields.Text(
        related="l10n_do_ecf_document_id.dgii_messages", string="DGII messages"
    )
    l10n_do_ecf_delivery_state = fields.Selection(
        related="l10n_do_ecf_document_id.delivery_state", string="Delivery to buyer"
    )
    l10n_do_ecf_approval_state = fields.Selection(
        related="l10n_do_ecf_document_id.approval_state", string="Commercial approval"
    )
    l10n_do_ecf_approval_reason = fields.Char(
        related="l10n_do_ecf_document_id.approval_reason", string="Refusal reason"
    )
    l10n_do_ecf_certificate_warning = fields.Char(
        compute="_compute_l10n_do_ecf_certificate_warning"
    )
    l10n_do_ecf_type_code = fields.Char(
        compute="_compute_l10n_do_ecf_type_code", string="e-CF type code"
    )
    # R11, R12, R36: the document a note modifies.
    l10n_do_ecf_modified_ncf = fields.Char(
        string="Modified NCF",
        compute="_compute_l10n_do_ecf_reference",
        store=True,
        readonly=False,
        copy=False,
    )
    l10n_do_ecf_modified_date = fields.Date(
        string="Modified NCF date",
        compute="_compute_l10n_do_ecf_reference",
        store=True,
        readonly=False,
        copy=False,
    )
    l10n_do_ecf_modification_code = fields.Selection(
        MODIFICATION_CODES,
        string="Modification code",
        compute="_compute_l10n_do_ecf_reference",
        store=True,
        readonly=False,
        copy=False,
    )
    l10n_do_ecf_modification_reason = fields.Char(
        string="Modification reason", size=90, copy=False
    )
    # R119: the RNC under which the modified document was issued, when it is not
    # the company's (merger, split or dissolution).
    l10n_do_ecf_other_rnc = fields.Char(
        string="RNC of the original issuer",
        copy=False,
        help="Only when the modified document was issued under another RNC "
        "(merger, split or dissolution).",
    )
    l10n_do_ecf_income_type = fields.Selection(
        INCOME_TYPES, string="Income type (DGII)", default="01"
    )
    # R99: a pre-electronic NCF issued during a declared contingency.
    l10n_do_ecf_contingency_ncf = fields.Char(
        string="Contingency NCF (series B)", copy=False
    )
    l10n_do_ecf_contingency_date = fields.Date(
        string="Contingency NCF date", copy=False
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends("l10n_do_ecf_document_ids")
    def _compute_l10n_do_ecf_document_id(self):
        for move in self:
            move.l10n_do_ecf_document_id = move.l10n_do_ecf_document_ids.sorted("id")[
                -1:
            ]

    @api.depends("l10n_do_ecf_document_ids.state")
    def _compute_l10n_do_ecf_state(self):
        for move in self:
            latest = move.l10n_do_ecf_document_ids.sorted("id")[-1:]
            move.l10n_do_ecf_state = latest.state or False

    @api.depends("l10n_latam_document_type_id")
    def _compute_l10n_do_ecf_type_code(self):
        for move in self:
            doc_type = move.l10n_latam_document_type_id
            move.l10n_do_ecf_type_code = (
                doc_type.code if doc_type and doc_type._l10n_do_ecf_is_ecf() else False
            )

    @api.depends("l10n_do_ecf_state", "company_id.l10n_do_ecf_certificate_id")
    def _compute_l10n_do_ecf_certificate_warning(self):
        for move in self:
            move.l10n_do_ecf_certificate_warning = (
                move.l10n_do_ecf_state == "to_send"
                and move.company_id._l10n_do_ecf_certificate_warning()
            )

    @api.depends(
        "reversed_entry_id",
        "debit_origin_id",
        "amount_total",
        "l10n_latam_document_type_id",
    )
    def _compute_l10n_do_ecf_reference(self):
        """R11, R12, R119: a note made from a move in Odoo takes its reference
        from it. Default codes: 1 for a credit note whose MontoTotal equals the
        modified document's open balance (R125), 3 for any other credit note and
        for a debit note. Moves that are not notes keep the fields as they are."""
        for move in self:
            origin = move._l10n_do_ecf_note_origin()
            type_code = move.l10n_do_ecf_type_code
            if not origin or move.state != "draft" or type_code not in NOTE_TYPES:
                continue
            move.l10n_do_ecf_modified_ncf = origin.l10n_do_ecf_encf or origin.name
            move.l10n_do_ecf_modified_date = origin.invoice_date
            if type_code == "33":
                move.l10n_do_ecf_modification_code = "3"
            elif move.l10n_do_ecf_modification_code != "2":
                balance = origin._l10n_do_ecf_open_balance(exclude=move)
                full = (
                    float_compare(
                        move._l10n_do_ecf_total_estimate(), balance, precision_digits=2
                    )
                    == 0
                )
                move.l10n_do_ecf_modification_code = "1" if full else "3"

    # ------------------------------------------------------------------
    # Applicability (R1, R6)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_applies(self):
        self.ensure_one()
        return bool(
            self.company_id._l10n_do_ecf_is_active()
            and self.is_invoice()
            and self.journal_id.l10n_latam_use_documents
        )

    def _l10n_do_ecf_is_required(self):
        self.ensure_one()
        return bool(self._l10n_do_ecf_applies() and self.l10n_do_ecf_type_code)

    def _l10n_do_ecf_note_origin(self):
        """R115-R117: the move in Odoo that a note modifies: a debit note's
        origin or a credit note's reversed move. An invoice or bill made by
        reversing a credit note modifies nothing (R117.4, R119)."""
        self.ensure_one()
        if self.debit_origin_id:
            return self.debit_origin_id
        if self.move_type in ("out_refund", "in_refund"):
            return self.reversed_entry_id
        return self.browse()

    def _l10n_do_ecf_allowed_types(self):
        """R8, R116: allowed types per move kind. A vendor note whose origin in
        Odoo has an e-CF is the company's own note; one whose origin is a
        received bill is itself received and has no type."""
        self.ensure_one()
        origin = self._l10n_do_ecf_note_origin()
        if self.move_type == "out_invoice":
            if self.debit_origin_id:
                return DEBIT_NOTE_TYPES
            return SALE_INVOICE_TYPES + DEBIT_NOTE_TYPES
        if self.move_type == "out_refund":
            return CREDIT_NOTE_TYPES
        if self.move_type == "in_invoice":
            if origin:
                return DEBIT_NOTE_TYPES if origin.l10n_do_ecf_encf else ()
            if self.reversed_entry_id:
                return PURCHASE_TYPES  # R116: a bill made by reversing an own 34
            return PURCHASE_TYPES + DEBIT_NOTE_TYPES
        if self.move_type == "in_refund":
            if origin and not origin.l10n_do_ecf_encf:
                return ()
            return CREDIT_NOTE_TYPES
        return ()

    def _get_l10n_latam_documents_domain(self):
        # EXTENDS l10n_latam_invoice_document
        domain = super()._get_l10n_latam_documents_domain()
        if self._l10n_do_ecf_applies():
            domain = [
                ("country_id.code", "=", "DO"),
                ("code", "in", list(self._l10n_do_ecf_allowed_types())),
            ]
        return domain

    def _l10n_do_ecf_default_type(self):
        """R7: default type from the fiscal position and the partner's category."""
        self.ensure_one()
        position = self.fiscal_position_id
        position_xmlids = position and position.get_external_id().get(position.id, "")
        position_type = next(
            (
                code
                for suffix, code in POSITION_TYPES.items()
                if position_xmlids and position_xmlids.endswith(suffix)
            ),
            None,
        )
        if self.move_type in ("in_invoice", "in_refund"):
            # R116: an own vendor note is a 34 or 33, never a 41, 43 or 47; a
            # note without origin gets a type only when the user sets one.
            allowed = self._l10n_do_ecf_allowed_types()
            if self._l10n_do_ecf_note_origin():
                return allowed[0] if allowed else None
            if self.move_type == "in_refund":
                return None
            return position_type if position_type in PURCHASE_TYPES else None
        if self.move_type == "out_refund":
            return "34"
        if self.debit_origin_id:
            return "33"
        if position_type in ("44", "45"):
            return position_type
        partner = self.commercial_partner_id
        category = partner.l10n_do_ecf_fiscal_category or "final_consumer"
        if category == "foreign":
            goods = any(
                line.product_id.type != "service"
                for line in self.invoice_line_ids.filtered(
                    lambda line: line.display_type == "product"
                )
            )
            return "46" if goods else "32"
        return CATEGORY_DEFAULT_TYPE.get(category, "32")

    @api.depends("l10n_latam_available_document_type_ids", "fiscal_position_id")
    def _compute_l10n_latam_document_type(self):
        # EXTENDS l10n_latam_invoice_document (R7)
        ecf_moves = self.filtered(
            lambda m: m._l10n_do_ecf_applies()
            and m.state == "draft"
            and not m.posted_before
        )
        res = super(AccountMove, self - ecf_moves)._compute_l10n_latam_document_type()
        for move in ecf_moves:
            available = move.l10n_latam_available_document_type_ids._origin
            code = move._l10n_do_ecf_default_type()
            move.l10n_latam_document_type_id = available.filtered(
                lambda d, code=code: d.code == code
            )[:1]
        return res

    def _is_manual_document_number(self):
        # EXTENDS l10n_latam_invoice_document: e-NCF come from the ranges (R15).
        if self._l10n_do_ecf_applies():
            return False
        return super()._is_manual_document_number()

    def _compute_name(self):
        # EXTENDS account / l10n_latam_invoice_document (R16): the name is the e-NCF.
        ecf_moves = self.filtered(lambda m: m._l10n_do_ecf_is_required())
        for move in ecf_moves:
            move.name = move.l10n_do_ecf_encf or "/"
        # R116: a received bill or note has no document type, so LATAM numbering
        # would leave it without a name; it takes the journal's own sequence.
        received = self.filtered(lambda m: m._l10n_do_ecf_is_received())
        if received:
            AccountMoveBase._compute_name(received)
        return super(AccountMove, self - ecf_moves - received)._compute_name()

    def _l10n_do_ecf_is_received(self):
        """R6, R116: a vendor bill or note of an e-CF journal without e-CF type, a
        document received from a supplier."""
        self.ensure_one()
        return bool(
            self.move_type in ("in_invoice", "in_refund")
            and not self.l10n_latam_document_type_id
            and self._l10n_do_ecf_applies()
        )

    def _get_starting_sequence(self):
        # EXTENDS l10n_latam_invoice_document (R116)
        if self._l10n_do_ecf_is_received():
            return AccountMoveBase._get_starting_sequence(self)
        return super()._get_starting_sequence()

    @api.model
    def _deduce_sequence_number_reset(self, name):
        # EXTENDS l10n_latam_invoice_document (R116)
        if len(self) == 1 and self._l10n_do_ecf_is_received():
            return SequenceMixin._deduce_sequence_number_reset(self, name)
        return super()._deduce_sequence_number_reset(name)

    def _get_last_sequence_domain(self, relaxed=False):
        # EXTENDS l10n_latam_invoice_document (R116): a received document never
        # continues the numbering of an e-CF of the same journal.
        where_string, param = super()._get_last_sequence_domain(relaxed)
        if self._l10n_do_ecf_is_received():
            where_string += " AND l10n_latam_document_type_id IS NULL"
        return where_string, param

    # ------------------------------------------------------------------
    # Checks before posting (R8-R12)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_modified_ncf(self):
        """R119: the modified NCF, upper case without spaces."""
        self.ensure_one()
        return re.sub(r"\s", "", self.l10n_do_ecf_modified_ncf or "").upper()

    def _l10n_do_ecf_reference(self, type_code=None):
        """R11, R36, R119, R126: the referenced document, as a dict for the
        builder. Only notes (33, 34) and a 31 with code 5 carry one; the e-CF
        that replaces a contingency NCF (R99) builds its own."""
        self.ensure_one()
        type_code = type_code or self.l10n_do_ecf_type_code
        code = self.l10n_do_ecf_modification_code
        is_note = type_code in NOTE_TYPES
        if not is_note and code != "5":
            return {"ncf": False, "date": False, "code": False, "total": None}
        origin = self._l10n_do_ecf_note_origin() if is_note else self.browse()
        return {
            "ncf": self._l10n_do_ecf_modified_ncf() or False,
            "date": self.l10n_do_ecf_modified_date,
            "code": code,
            "reason": self.l10n_do_ecf_modification_reason if is_note else False,
            "total": origin._l10n_do_ecf_total_dop() if origin else None,
            "base_type": self._l10n_do_ecf_base_type() if is_note else None,
            "other_rnc": xmltools.only_digits(self.l10n_do_ecf_other_rnc) or False,
        }

    def _l10n_do_ecf_base_type(self):
        """R115: the base type of a note is the type of the document it modifies
        or, when that is a debit note in Odoo, the debit note's base type. Any
        other move: its own type."""
        self.ensure_one()
        type_code = self.l10n_do_ecf_type_code or (self.l10n_do_ecf_encf or "")[1:3]
        if type_code not in NOTE_TYPES:
            return type_code or None
        origin = self._l10n_do_ecf_note_origin()
        if origin and origin.l10n_do_ecf_encf:
            return origin._l10n_do_ecf_base_type()
        return referenced_type(self._l10n_do_ecf_modified_ncf())

    def _l10n_do_ecf_total_estimate(self):
        """R31, R125: the MontoTotal of the move as the XML states it: Odoo's
        total in DOP plus the withholdings, which MontoTotal does not subtract,
        plus the down payments under the deduction mode `advance` (R140.3)."""
        self.ensure_one()
        withheld = sum(
            abs(line.balance)
            for line in self.line_ids
            if line.tax_line_id.l10n_do_ecf_withholding_kind
        )
        return float_round(
            abs(self.amount_total_signed) + withheld + self._l10n_do_ecf_advance(),
            precision_digits=2,
        )

    # ------------------------------------------------------------------
    # Down payments (R131-R145)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_deduction_lines(self):
        """R131.2: the down-payment deductions of the move."""
        self.ensure_one()
        return self.invoice_line_ids.filtered(
            lambda line: line._l10n_do_ecf_down_payment_role() == "deduction"
        )

    def _l10n_do_ecf_deduction_mode(self):
        """R139, R142: how the move's deductions are written. A note whose
        modified document is a move in Odoo writes them as that move's latest
        e-CF document that is neither rejected nor annulled recorded; any other
        move, or a note whose modified document recorded nothing, follows its
        company's setting."""
        self.ensure_one()
        origin = self._l10n_do_ecf_note_origin()
        if origin:
            document = origin.l10n_do_ecf_document_ids.filtered(
                lambda d: d.state not in VOID_STATES
            ).sorted("id")[-1:]
            if document.deduction_mode:
                return document.deduction_mode
        return self.company_id.l10n_do_ecf_deduction_mode or "discount"

    def _l10n_do_ecf_advance(self):
        """R140.4: MontoAvancePago of the move as the XML would state it: 0.00
        unless the deduction mode is `advance`."""
        self.ensure_one()
        deductions = self._l10n_do_ecf_deduction_lines()
        if not deductions or self._l10n_do_ecf_deduction_mode() != "advance":
            return 0.0
        base_lines, _tax_lines = self._get_rounded_base_and_tax_lines()
        total = 0.0
        for base_line in base_lines:
            record = base_line.get("record")
            if record is None or record._name != "account.move.line":
                continue
            if record not in deductions:
                continue
            total += abs(record.balance)
            for tax_data in base_line["tax_details"]["taxes_data"]:
                if not tax_data["tax"].l10n_do_ecf_withholding_kind:
                    total += abs(tax_data["tax_amount"])
        return float_round(total, precision_digits=2)

    def _l10n_do_ecf_deposit_invoices(self, lines=None):
        """R134: the deposit invoices of the deductions `lines` (default: all of
        the move's): the customer invoices other than this move with a
        down-payment line of positive quantity linked to one of their
        sales-order lines, except reversed ones. Empty without `sale`."""
        self.ensure_one()
        lines = self._l10n_do_ecf_deduction_lines() if lines is None else lines
        if not lines or "sale_line_ids" not in lines._fields:
            return self.browse()
        # Read the orders' links as superuser: invoicing users may lack access to
        # the sales orders; the invoices found are browsed back as the user.
        deposit_lines = lines.sudo().sale_line_ids.invoice_lines.filtered(
            lambda line: line.move_id.move_type == "out_invoice"
            and line.move_id.id != self._origin.id
            and line.quantity > 0
            and line._l10n_do_ecf_is_down_payment()
        )
        return self.browse(deposit_lines.move_id.ids).filtered(
            lambda move: move.payment_state != "reversed"
        )

    def _l10n_do_ecf_checks_deposits(self, type_code):
        """R134, R143: these checks apply to a customer invoice (not a note)."""
        self.ensure_one()
        return self.move_type == "out_invoice" and type_code not in NOTE_TYPES

    def _l10n_do_ecf_check_deposits(self, type_code):
        """R134: before a customer invoice with deductions is signed, each
        deposit invoice must be posted, be for the same buyer and hold a valid
        e-CF when it has one. R143.3: with the setting `refuse`, a deposit of
        type 31 or 32 must have the move's type."""
        self.ensure_one()
        if not self._l10n_do_ecf_checks_deposits(type_code):
            return
        label = self._l10n_do_ecf_label(type_code)
        for deduction in self._l10n_do_ecf_deduction_lines():
            for deposit in self._l10n_do_ecf_deposit_invoices(deduction):
                problem = None
                if deposit.state != "posted":
                    problem = self.env._(
                        "that invoice is not posted (%s). Post it first, or remove "
                        "the deduction",
                        dict(deposit._fields["state"]._description_selection(self.env))[
                            deposit.state
                        ],
                    )
                elif deposit.commercial_partner_id != self.commercial_partner_id:
                    problem = self.env._(
                        "that invoice is for %(deposit_partner)s and this one for "
                        "%(partner)s; the deposit and the balance of one sale go to "
                        "the same buyer",
                        deposit_partner=deposit.commercial_partner_id.display_name,
                        partner=self.commercial_partner_id.display_name,
                    )
                else:
                    latest = deposit.l10n_do_ecf_document_ids.sorted("id")[-1:]
                    if latest.state in VOID_STATES:
                        problem = self.env._(
                            "its e-CF %(encf)s was %(state)s, so DGII holds no valid "
                            "document under that number and the ITBIS of the deposit "
                            "was never declared",
                            encf=latest.encf,
                            state=self.env._("rejected by DGII")
                            if latest.state == "rejected"
                            else self.env._("voided through ANECF"),
                        )
                if problem:
                    raise UserError(
                        self.env._(
                            "%(label)s: the down payment %(line)s deducts the deposit "
                            "invoice %(deposit)s, but %(problem)s.",
                            label=label,
                            line=xmltools.first_line(deduction.name),
                            deposit=deposit.display_name,
                            problem=problem,
                        )
                    )
        if self.company_id.l10n_do_ecf_deposit_type_check != "refuse":
            return
        mismatches = self._l10n_do_ecf_deposit_type_mismatches(type_code)
        if mismatches:
            deposit, deposit_type = mismatches[0]
            raise UserError(
                self.env._(
                    "%(label)s: it deducts the deposit invoice %(deposit)s, of type "
                    "%(deposit_type)s, while this invoice is of type %(type)s. Issue "
                    "this invoice with type %(deposit_type)s, or credit the deposit "
                    "invoice and invoice it again with type %(type)s.",
                    label=label,
                    deposit=deposit.l10n_do_ecf_encf or deposit.display_name,
                    deposit_type=deposit_type,
                    type=type_code,
                )
            )

    def _l10n_do_ecf_deposit_type_mismatches(self, type_code):
        """R143: (deposit invoice, its type) for each deposit invoice that R134
        finds whose e-CF type is 31 or 32 and differs from the move's 31 or
        32."""
        self.ensure_one()
        if type_code not in ("31", "32") or not self._l10n_do_ecf_checks_deposits(
            type_code
        ):
            return []
        mismatches = []
        for deposit in self._l10n_do_ecf_deposit_invoices():
            deposit_type = deposit.l10n_do_ecf_type_code
            if deposit_type in ("31", "32") and deposit_type != type_code:
                mismatches.append((deposit, deposit_type))
        return mismatches

    def _l10n_do_ecf_deposit_type_warning(self, type_code):
        """R143.2: the text of the form alert and of the chatter message, or
        False when the types match or the setting is not `warn`."""
        self.ensure_one()
        if self.company_id.l10n_do_ecf_deposit_type_check != "warn":
            return False
        mismatches = self._l10n_do_ecf_deposit_type_mismatches(type_code)
        if not mismatches:
            return False
        deposits = ", ".join(
            self.env._(
                "%(deposit)s (type %(deposit_type)s)",
                deposit=deposit.l10n_do_ecf_encf or deposit.display_name,
                deposit_type=deposit_type,
            )
            for deposit, deposit_type in mismatches
        )
        return self.env._(
            "This invoice, of type %(type)s, deducts down payments invoiced with "
            "another type: %(deposits)s. The buyer gets an ITBIS credit only for the "
            "part invoiced as type 31.",
            type=type_code,
            deposits=deposits,
        )

    def _l10n_do_ecf_prebuild(self, type_code):
        """R133, R141.3: build the e-CF of a move with deductions before
        Community's own posting checks (which refuse a negative total first),
        so that a down payment larger than the rest is refused with the
        module's message. Nothing is numbered, signed or stored."""
        self.ensure_one()
        EcfBuilder(
            self,
            type_code,
            f"E{type_code}0000000000",
            None,
            self._l10n_do_ecf_reference(type_code),
        ).build()

    def _get_alerts(self):
        # EXTENDS account (R143.2): a warning on the draft's form.
        alerts = super()._get_alerts()
        if self.state == "draft" and self._l10n_do_ecf_is_required():
            warning = self._l10n_do_ecf_deposit_type_warning(self.l10n_do_ecf_type_code)
            if warning:
                alerts["l10n_do_ecf_deposit_types"] = {
                    "level": "warning",
                    "message": warning,
                }
        return alerts

    def _l10n_do_ecf_total_dop(self):
        """R125: MontoTotal of the move's latest e-CF document that is not
        rejected or annulled; for a move without one, the MontoTotal it would
        carry."""
        self.ensure_one()
        document = self.l10n_do_ecf_document_ids.filtered(
            lambda d: d.state not in VOID_STATES
        ).sorted("id")[-1:]
        if document and document.total_text:
            return float(document.total_text)
        return self._l10n_do_ecf_total_estimate()

    def _l10n_do_ecf_open_balance(self, exclude=None):
        """R125: the open balance of this move as a modified document: its
        MontoTotal less the MontoTotal of every other type-34 note of the company
        that references it and is not rejected or annulled. Debit notes do not
        change it."""
        self.ensure_one()
        balance = self._l10n_do_ecf_total_dop()
        excluded = self._origin.ids + (exclude._origin.ids if exclude else [])
        domain = [
            ("company_id", "=", self.company_id.id),
            ("state", "=", "posted"),
            ("id", "not in", excluded),
        ]
        if self.l10n_do_ecf_encf:
            domain += [
                ("l10n_do_ecf_modified_ncf", "=ilike", self.l10n_do_ecf_encf),
                ("l10n_do_ecf_environment", "=", self.l10n_do_ecf_environment),
            ]
        else:
            # A document in Odoo without e-CF: its credit notes are its reversals.
            domain.append(("reversed_entry_id", "=", self._origin.id))
        notes = self.search(domain)
        for note in notes:
            document = note.l10n_do_ecf_document_ids.sorted("id")[-1:]
            if (
                document.ecf_type == "34"
                and document.state not in VOID_STATES
                and document.total_text
            ):
                balance -= float(document.total_text)
        return float_round(balance, precision_digits=2)

    def _l10n_do_ecf_label(self, type_code):
        """R130: the move, its e-CF type and its kind, for refusals."""
        self.ensure_one()
        kinds = dict(self._fields["move_type"]._description_selection(self.env))
        return self.env._(
            "%(move)s (e-CF type %(type)s, %(kind)s)",
            move=self.display_name,
            type=type_code,
            kind=kinds.get(self.move_type, self.move_type),
        )

    def _l10n_do_ecf_check_reference(self, type_code):
        """R11, R12, R115, R119-R123, R126 (refusals named as in R130)."""
        self.ensure_one()
        reference = self._l10n_do_ecf_reference(type_code)
        code = self.l10n_do_ecf_modification_code
        label = self._l10n_do_ecf_label(type_code)
        codes = dict(MODIFICATION_CODES)
        if type_code in NOTE_TYPES:
            errors = []
            if not reference["ncf"] or not MODIFIED_NCF_RE.match(reference["ncf"]):
                errors.append(self.env._("the e-NCF or NCF of the modified document"))
            if not reference["date"]:
                errors.append(self.env._("the date of the modified document"))
            if not code:
                errors.append(self.env._("a modification code"))
            if errors:
                raise UserError(
                    self.env._(
                        "The note %(name)s needs %(missing)s.",
                        name=self.display_name,
                        missing=", ".join(errors),
                    )
                )
            if code not in NOTE_CODES[type_code]:
                raise UserError(
                    self.env._(
                        "%(label)s: type %(type)s does not accept modification code "
                        "%(code)s (%(meaning)s). It accepts code %(codes)s (R120).",
                        label=label,
                        type=type_code,
                        code=code,
                        meaning=codes.get(code, ""),
                        codes=", ".join(NOTE_CODES[type_code]),
                    )
                )
        elif code != "5" or type_code != "31":
            if not code:
                return
            raise UserError(
                self.env._(
                    "%(label)s: modification code %(code)s (%(meaning)s) cannot be "
                    "used on type %(type)s. Codes 1 to 3 are for credit and debit "
                    "notes, code 4 is set by the replacement of a contingency NCF, "
                    "and code 5 only on a type 31 that references a consumer "
                    "invoice (R120).",
                    label=label,
                    code=code,
                    meaning=codes.get(code, ""),
                    type=type_code,
                )
            )
        self._l10n_do_ecf_check_reference_fields(reference, label)
        if type_code in NOTE_TYPES:
            self._l10n_do_ecf_check_note(type_code, reference, label)
        else:
            self._l10n_do_ecf_check_code_5(reference, label)

    def _l10n_do_ecf_check_reference_fields(self, reference, label):
        """R119: the modified document's date and the RNC of its issuer."""
        if (
            reference["date"]
            and self.invoice_date
            and reference["date"] > self.invoice_date
        ):
            raise UserError(
                self.env._(
                    "%(label)s: the modified document is dated %(date)s, after this "
                    "document's issue date %(issue)s. Correct the date of the "
                    "modified document.",
                    label=label,
                    date=xmltools.fmt_date(reference["date"]),
                    issue=xmltools.fmt_date(self.invoice_date),
                )
            )
        other = (self.l10n_do_ecf_other_rnc or "").strip()
        if not other:
            return
        problem = None
        if not re.fullmatch(r"\d{9}|\d{11}", other):
            problem = self.env._("it must have 9 or 11 digits")
        elif other == self.company_id._l10n_do_ecf_rnc():
            problem = self.env._("it is the company's own RNC; leave it empty")
        elif self._l10n_do_ecf_note_origin():
            problem = self.env._(
                "the modified document %s is in Odoo, so it is the company's own; "
                "leave it empty",
                self._l10n_do_ecf_note_origin().display_name,
            )
        if problem:
            raise UserError(
                self.env._(
                    "%(label)s: the RNC of the original issuer %(rnc)s cannot be "
                    "used: %(problem)s (R119).",
                    label=label,
                    rnc=other,
                    problem=problem,
                )
            )

    def _l10n_do_ecf_check_note(self, type_code, reference, label):
        """R115, R121, R122, R123, R12 (code 2)."""
        origin = self._l10n_do_ecf_note_origin()
        side = "customer" if self.is_sale_document() else "vendor"
        ncf = reference["ncf"]
        modified = referenced_type(ncf)
        bases = NOTE_BASES[side]
        debit_in_odoo = bool(
            type_code == "34"
            and modified == "33"
            and origin.l10n_do_ecf_type_code == "33"
            and origin._l10n_do_ecf_base_type() in bases
        )
        if modified not in bases and not debit_in_odoo:
            raise UserError(self._l10n_do_ecf_r115_message(label, ncf, modified, side))
        if origin and self.commercial_partner_id != origin.commercial_partner_id:
            raise UserError(
                self.env._(
                    "%(label)s: a note goes to the acquirer of the document it "
                    "modifies. %(origin)s is for %(expected)s, but this note is for "
                    "%(partner)s. Set the partner %(expected)s (R121).",
                    label=label,
                    origin=origin.display_name,
                    expected=origin.commercial_partner_id.display_name,
                    partner=self.commercial_partner_id.display_name,
                )
            )
        latest = origin.l10n_do_ecf_document_ids.sorted("id")[-1:]
        if latest.state in VOID_STATES:
            raise UserError(
                self.env._(
                    "%(label)s cannot modify %(ncf)s: its e-CF was %(state)s, so DGII "
                    "holds no valid document under that number (R122).",
                    label=label,
                    ncf=ncf,
                    state=self.env._("rejected by DGII")
                    if latest.state == "rejected"
                    else self.env._("voided through ANECF"),
                )
            )
        if type_code != "34":
            return
        if reference["code"] == "2" and not self.currency_id.is_zero(self.amount_total):
            # TODO: refuse, or write zeros while the move credits amounts
            # (question 6 on issue #6).
            raise UserError(
                self.env._(
                    "A credit note that only corrects text (code 2) carries no "
                    "amounts: set its line prices to zero."
                )
            )
        self._l10n_do_ecf_check_late_credit_note(reference, label)

    def _l10n_do_ecf_r115_message(self, label, ncf, modified, side):
        """R115, R130: why a note cannot modify `ncf`, and what to do instead."""
        values = {"label": label, "ncf": ncf, "type": modified or "?"}
        if side == "customer" and modified in PURCHASE_TYPES:
            return self.env._(
                "%(label)s cannot modify %(ncf)s (type %(type)s, a purchase document "
                "the company issued as buyer). Create the note from that vendor "
                "bill instead (R115).",
                **values,
            )
        if modified == "34":
            return self.env._(
                "%(label)s cannot modify %(ncf)s (type 34): no note modifies a credit "
                "note. Issue a new invoice or bill instead (R115).",
                **values,
            )
        if modified == "33":
            return self.env._(
                "%(label)s cannot modify %(ncf)s (type 33): only a credit note created "
                "from that debit note in Odoo may modify it (R115).",
                **values,
            )
        if side == "vendor":
            return self.env._(
                "%(label)s cannot modify %(ncf)s (type %(type)s): the company's own "
                "vendor notes modify only the documents of types 41, 43 and 47 it "
                "issued as buyer. A note from a supplier is a received document: "
                "leave its e-CF type empty (R115, R116).",
                **values,
            )
        return self.env._(
            "%(label)s cannot modify %(ncf)s (type %(type)s): a customer note "
            "modifies only documents of types %(bases)s (R115).",
            bases=", ".join(SALE_INVOICE_TYPES),
            **values,
        )

    def _l10n_do_ecf_is_late_credit_note(self, reference_date):
        """R123: more than 30 calendar days after the modified document."""
        self.ensure_one()
        return bool(
            reference_date
            and self.invoice_date
            and self.invoice_date - reference_date
            > timedelta(days=CREDIT_NOTE_ITBIS_DAYS)
        )

    @api.model
    def _l10n_do_ecf_late_itbis_taxes(self, taxes):
        """R123, R124: the taxes a credit note after 30 days may not carry: ITBIS
        with a non-zero rate (billing indicator 1 or 2) and ITBIS withholdings."""
        return taxes.filtered(
            lambda tax: tax.l10n_do_ecf_withholding_kind == "itbis"
            or (
                not tax.l10n_do_ecf_withholding_kind
                and not tax.l10n_do_ecf_additional_tax_code
                and tax.l10n_do_ecf_billing_indicator in ("1", "2")
            )
        )

    def _l10n_do_ecf_check_late_credit_note(self, reference, label):
        """R123: after 30 days a credit note returns only the price."""
        if not self._l10n_do_ecf_is_late_credit_note(reference["date"]):
            return
        lines = self.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
            and self._l10n_do_ecf_late_itbis_taxes(
                line.tax_ids.flatten_taxes_hierarchy()
            )
        )
        if lines:
            raise UserError(
                self.env._(
                    "%(label)s is dated %(date)s, more than 30 days after the "
                    "modified document (%(origin_date)s): DGII lets it return only "
                    "the price, not the ITBIS. Remove the ITBIS taxes and ITBIS "
                    "withholdings from: %(lines)s (R123).",
                    label=label,
                    date=xmltools.fmt_date(self.invoice_date),
                    origin_date=xmltools.fmt_date(reference["date"]),
                    lines=", ".join(xmltools.first_line(line.name) for line in lines),
                )
            )

    def _l10n_do_ecf_check_code_5(self, reference, label):
        """R126: a type 31 that references a consumer invoice (code 5)."""
        ncf = reference["ncf"]
        if not ncf or not MODIFIED_NCF_RE.match(ncf) or not reference["date"]:
            raise UserError(
                self.env._(
                    "%(label)s: code 5 needs the e-NCF or NCF of the consumer invoice "
                    "and its date.",
                    label=label,
                )
            )
        modified = referenced_type(ncf)
        if modified != "32":
            raise UserError(
                self.env._(
                    "%(label)s: code 5 references a consumer invoice (type 32), but "
                    "%(ncf)s is of type %(type)s (R126).",
                    label=label,
                    ncf=ncf,
                    type=modified or "?",
                )
            )
        company = self.company_id
        environment = company.l10n_do_ecf_environment
        consumer = self.search(
            [
                ("company_id", "=", company.id),
                ("l10n_do_ecf_encf", "=", ncf),
                ("l10n_do_ecf_environment", "=", environment),
            ],
            limit=1,
        )
        if not consumer:
            # TODO: the same e-NCF may exist in another company of the database
            # without being this one (see the questions of issue #98).
            elsewhere = (
                self.sudo()
                .search(
                    [
                        ("company_id", "!=", company.id),
                        ("l10n_do_ecf_encf", "=", ncf),
                        ("l10n_do_ecf_environment", "=", environment),
                    ],
                    limit=1,
                )
                .exists()
            )
            if elsewhere and not self.l10n_do_ecf_other_rnc:
                raise UserError(
                    self.env._(
                        "%(label)s: %(ncf)s belongs to another company (%(company)s) "
                        "(R126).",
                        label=label,
                        ncf=ncf,
                        company=elsewhere.company_id.name,
                    )
                )
            return  # R126.2: not in Odoo, taken as given
        latest = consumer.l10n_do_ecf_document_ids.sorted("id")[-1:]
        problem = None
        if latest.state in VOID_STATES:
            problem = self.env._(
                "its e-CF is %s, so DGII holds no valid document under that number",
                dict(latest._fields["state"]._description_selection(self.env))[
                    latest.state
                ],
            )
        elif consumer.invoice_date != reference["date"]:
            problem = self.env._(
                "the date given, %(given)s, is not its date, %(date)s",
                given=xmltools.fmt_date(reference["date"]),
                date=xmltools.fmt_date(consumer.invoice_date),
            )
        elif not self._l10n_do_ecf_valid_referencing(consumer, "34"):
            problem = self.env._(
                "no credit note voids it yet. DGII's procedure is to void the "
                "consumer invoice with a credit note first: use Reverse and Create "
                "Invoice with the option to issue a tax-credit invoice"
            )
        else:
            other = self._l10n_do_ecf_valid_referencing(consumer, "31", code="5")
            if other:
                problem = self.env._(
                    "the tax-credit invoice %s already references it",
                    other[0].display_name,
                )
        if problem:
            raise UserError(
                self.env._(
                    "%(label)s cannot reference the consumer invoice %(ncf)s with "
                    "code 5: %(problem)s (R126).",
                    label=label,
                    ncf=ncf,
                    problem=problem,
                )
            )

    def _l10n_do_ecf_valid_referencing(self, modified, type_code, code=None):
        """Posted moves of the company, other than self, whose latest e-CF of
        `type_code` references `modified` and is not rejected or annulled."""
        domain = [
            ("company_id", "=", modified.company_id.id),
            ("l10n_do_ecf_modified_ncf", "=ilike", modified.l10n_do_ecf_encf),
            ("l10n_do_ecf_environment", "=", modified.l10n_do_ecf_environment),
            ("state", "=", "posted"),
            ("id", "not in", self._origin.ids),
        ]
        if code:
            domain.append(("l10n_do_ecf_modification_code", "=", code))
        moves = self.browse()
        for move in self.search(domain):
            document = move.l10n_do_ecf_document_ids.sorted("id")[-1:]
            if document.ecf_type == type_code and document.state not in VOID_STATES:
                moves |= move
        return moves

    def _l10n_do_ecf_check_note_amounts(self, type_code, total, reference):
        """R12, R120, R125: a note's MontoTotal against its code and the modified
        document's open balance (only when that document is in Odoo)."""
        self.ensure_one()
        code = reference.get("code")
        if type_code not in NOTE_TYPES or code == "2":
            return
        label = self._l10n_do_ecf_label(type_code)
        if float_compare(total, 0.0, precision_digits=2) <= 0:
            raise UserError(
                self.env._(
                    "%(label)s: with code %(code)s the note's MontoTotal must be "
                    "greater than 0.00 (R120).",
                    label=label,
                    code=code,
                )
            )
        origin = self._l10n_do_ecf_note_origin()
        if type_code != "34" or not origin:
            return
        balance = origin._l10n_do_ecf_open_balance(exclude=self)
        values = {
            "label": label,
            "origin": origin.display_name,
            "total": xmltools.fmt_amount(total),
            "balance": xmltools.fmt_amount(balance),
        }
        if float_compare(total, balance, precision_digits=2) > 0:
            raise UserError(
                self.env._(
                    "%(label)s: its MontoTotal %(total)s is more than the credited "
                    "document's open balance %(balance)s (%(origin)s, less the credit "
                    "notes already issued on it) (R125).",
                    **values,
                )
            )
        if code == "1" and float_compare(total, balance, precision_digits=2):
            raise UserError(
                self.env._(
                    "%(label)s: code 1 voids %(origin)s, so the note's MontoTotal "
                    "%(total)s must equal its open balance %(balance)s. Use code 3 "
                    "for a partial credit (R120).",
                    **values,
                )
            )

    def _l10n_do_ecf_check_before_post(self):
        for move in self:
            if not move._l10n_do_ecf_applies():
                continue
            type_code = move.l10n_do_ecf_type_code
            if not type_code:
                origin = move._l10n_do_ecf_note_origin()
                if move.move_type in ("in_invoice", "in_refund") and (
                    origin.l10n_do_ecf_encf
                ):
                    # R116.1: an own vendor note keeps its type.
                    raise UserError(
                        self.env._(
                            "%(move)s modifies %(origin)s, an e-CF the company "
                            "issued: it must carry e-CF type %(type)s.",
                            move=move.display_name,
                            origin=origin.l10n_do_ecf_encf,
                            type=" / ".join(move._l10n_do_ecf_allowed_types()),
                        )
                    )
                continue
            if type_code not in move._l10n_do_ecf_allowed_types():
                raise UserError(
                    self.env._(
                        "The e-CF type %(type)s cannot be used on %(move)s.",
                        type=type_code,
                        move=move.display_name,
                    )
                )
            if type_code == "33" and not (
                move.debit_origin_id or move.l10n_do_ecf_modified_ncf
            ):
                raise UserError(
                    self.env._("A debit note (type 33) needs the document it modifies.")
                )
            move._l10n_do_ecf_check_reference(type_code)
            move.company_id.sudo()._l10n_do_ecf_check_certificate()
            if move._l10n_do_ecf_deduction_lines():
                move._l10n_do_ecf_check_deposits(type_code)
                if move.invoice_date:
                    move._l10n_do_ecf_prebuild(type_code)

    @api.constrains("state", "l10n_latam_document_type_id")
    def _check_l10n_latam_documents(self):
        # EXTENDS l10n_latam_invoice_document (R116, R6): a vendor bill or note
        # received from a supplier carries no e-CF type and is posted as is.
        received = self.filtered(
            lambda m: m.move_type in ("in_invoice", "in_refund")
            and not m.l10n_latam_document_type_id
            and m._l10n_do_ecf_applies()
        )
        return super(AccountMove, self - received)._check_l10n_latam_documents()

    # ------------------------------------------------------------------
    # Reversals (R117, R124)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_prepare_late_credit_note(self):
        """R124: a credit note that Community's reversal dates more than 30 days
        after its origin loses its ITBIS taxes with a non-zero rate and its ITBIS
        withholdings; a removed tax that was included in the price leaves the
        tax-excluded price, so that the subtotal stays as on the origin."""
        for move in self:
            origin = move.reversed_entry_id
            if (
                move.state != "draft"
                or move.move_type not in ("out_refund", "in_refund")
                or move.l10n_do_ecf_type_code != "34"
                or not move._l10n_do_ecf_applies()
                or not move._l10n_do_ecf_is_late_credit_note(origin.invoice_date)
            ):
                continue
            changed = []
            for line in move.invoice_line_ids.filtered(
                lambda line: line.display_type == "product"
            ):
                removed = self._l10n_do_ecf_late_itbis_taxes(line.tax_ids)
                if not removed:
                    continue
                values = {"tax_ids": [Command.set((line.tax_ids - removed).ids)]}
                included = removed.filtered("price_include")
                if included:
                    values["price_unit"] = included.compute_all(
                        line.price_unit,
                        currency=line.currency_id,
                        product=line.product_id,
                        partner=line.partner_id,
                        is_refund=True,
                    )["total_excluded"]
                changed.append(
                    f"{xmltools.first_line(line.name)} "
                    f"({', '.join(removed.mapped('name'))})"
                )
                line.write(values)
            if changed:
                move._message_log(
                    body=self.env._(
                        "This credit note is dated %(date)s, more than 30 days after "
                        "%(origin)s (%(origin_date)s): DGII lets it return only the "
                        "price, so these taxes were removed: %(lines)s.",
                        date=xmltools.fmt_date(move.invoice_date),
                        origin=origin.display_name,
                        origin_date=xmltools.fmt_date(origin.invoice_date),
                        lines="; ".join(changed),
                    )
                )

    def _l10n_do_ecf_prepare_reversal(self):
        """R117: drafts made by Community's reversal. One without a type (the
        reverse of a credit note, R117.4) gets the default of R7; a credit note
        after 30 days is prepared as R124 says."""
        untyped = self.filtered(
            lambda m: m.state == "draft"
            and not m.l10n_latam_document_type_id
            and m._l10n_do_ecf_applies()
        )
        untyped._compute_l10n_latam_document_type()
        self._l10n_do_ecf_prepare_late_credit_note()

    def _reverse_moves(self, default_values_list=None, cancel=False):
        # EXTENDS account (R117, R124)
        if not cancel:
            reverses = super()._reverse_moves(default_values_list, cancel=cancel)
            reverses._l10n_do_ecf_prepare_reversal()
            return reverses
        # R117.2: the credit note is posted at once; R124 applies before.
        reverses = super(
            AccountMove, self.with_context(l10n_do_ecf_prepare_reversal=True)
        )._reverse_moves(default_values_list, cancel=cancel)
        reverses = reverses.with_env(self.env)
        if not self.env.context.get("l10n_do_ecf_no_send"):
            reverses.l10n_do_ecf_document_ids.filtered(
                lambda d: d.state == "to_send" and not d.company_id.l10n_do_ecf_offline
            )._send_after_commit()
        return reverses

    # ------------------------------------------------------------------
    # Posting (R21)
    # ------------------------------------------------------------------

    def _post(self, soft=True):
        # EXTENDS account
        if self.env.context.get("l10n_do_ecf_prepare_reversal"):
            self.filtered(lambda m: m.state == "draft")._l10n_do_ecf_prepare_reversal()
        self._l10n_do_ecf_check_before_post()
        # R143.2: the type warning, read before posting changes nothing in it.
        warnings = {
            move: move._l10n_do_ecf_deposit_type_warning(move.l10n_do_ecf_type_code)
            for move in self
            if move.state == "draft"
            and move._l10n_do_ecf_is_required()
            and move._l10n_do_ecf_deduction_lines()
        }
        posted = super()._post(soft)
        to_issue = posted.filtered(lambda m: m._l10n_do_ecf_is_required())
        for move in to_issue.sorted(lambda m: (m.invoice_date or m.date, m.id)):
            move._l10n_do_ecf_issue()
        for move in posted:
            if warnings.get(move):
                move.message_post(body=warnings[move])
        return posted

    def action_post(self):
        # EXTENDS account: send right away, unless DGII is offline (R95, R98).
        # Never inside the posting transaction (issue #11 §3): the number, the
        # signed XML and the document are committed first, then each document is
        # sent in a transaction of its own.
        res = super().action_post()
        if not self.env.context.get("l10n_do_ecf_no_send"):
            self.l10n_do_ecf_document_ids.filtered(
                lambda d: d.state == "to_send" and not d.company_id.l10n_do_ecf_offline
            )._send_after_commit()
        return res

    def _l10n_do_ecf_reusable_encf(self, type_code):
        """R53: a rejected e-NCF whose sequence DGII did not use is posted again."""
        self.ensure_one()
        latest = self.l10n_do_ecf_document_ids.sorted("id")[-1:]
        encf = self.l10n_do_ecf_encf
        if (
            encf
            and latest
            and latest.encf == encf
            and latest.state == "rejected"
            and not latest.sequence_used
            and encf[1:3] == type_code
            and latest.environment == self.company_id.l10n_do_ecf_environment
        ):
            return latest.range_id, encf
        return None

    def _l10n_do_ecf_issue(self, type_code=None, reference=None, replacement=False):
        """R21: number, build, validate, sign and store one e-CF."""
        self.ensure_one()
        company = self.company_id
        type_code = type_code or self.l10n_do_ecf_type_code
        environment = company.l10n_do_ecf_environment
        reusable = self._l10n_do_ecf_reusable_encf(type_code)
        if reusable:
            number_range, encf = reusable
        else:
            number_range, encf = self.env["l10n_do_ecf.range"]._take_number(
                company, type_code, environment, self.invoice_date
            )
        if not ENCF_RE.match(encf) or encf[1:3] != type_code:
            raise UserError(
                self.env._("%s is not a valid e-NCF for this document.", encf)
            )
        values = {"l10n_do_ecf_encf": encf, "l10n_do_ecf_environment": environment}
        if self.l10n_do_ecf_type_code == type_code:
            values["name"] = encf
        self.write(values)
        reference = (
            reference if reference is not None else self._l10n_do_ecf_reference()
        )
        if reference.get("ncf") and reference["ncf"] == encf:
            raise UserError(self.env._("A document cannot reference itself."))
        builder = EcfBuilder(
            self,
            type_code,
            encf,
            number_range.expiry_date if type_code not in NO_EXPIRY_TYPES else None,
            reference,
        )
        values = builder.build()
        if not replacement:
            self._l10n_do_ecf_check_note_amounts(type_code, builder.total, reference)
        root = xmltools.build_document(type_code, values)
        self._l10n_do_ecf_validate(root, type_code)
        signed, signature_value, signed_at = self._l10n_do_ecf_sign(root)
        document = self._l10n_do_ecf_create_document(
            type_code,
            encf,
            number_range,
            signed,
            signature_value,
            signed_at,
            builder,
            replacement,
        )
        if builder.type == "32" and builder.total < RFCE_THRESHOLD:
            document._l10n_do_ecf_build_rfce(signed)
        for note in builder.notes:
            self.message_post(body=note)
        return document

    @api.model
    def _l10n_do_ecf_validate(self, root, key):
        """R22: validate against the shipped XSD before signing."""
        candidate = copy.deepcopy(root)
        etree.SubElement(candidate, f"{{{xmldsig.DS_NS}}}Signature")
        errors = xmltools.validate(candidate, key)
        if errors:
            raise UserError(
                self.env._(
                    "The e-CF does not match DGII's schema:\n%s", "\n".join(errors[:20])
                )
            )

    def _l10n_do_ecf_sign(self, root):
        """R39-R42: sign; FechaHoraFirma is the signing time in Dominican time."""
        self.ensure_one()
        moment = {}

        def set_signing_time(tree):
            now = fields.Datetime.now()
            moment["utc"] = now
            local = now.replace(tzinfo=timezone.utc).astimezone(DO_TZ)
            moment["local"] = xmltools.fmt_datetime(local)
            node = tree.find("FechaHoraFirma")
            if node is not None:
                node.text = moment["local"]

        signed, signature_value = self.env["l10n_do_ecf.client"]._sign_xml(
            self.company_id, root, before_digest=set_signing_time
        )
        return signed, signature_value, moment

    def _l10n_do_ecf_create_document(
        self,
        type_code,
        encf,
        number_range,
        signed,
        signature_value,
        signed_at,
        builder,
        replacement,
    ):
        company = self.company_id
        _partner, rnc, _foreign = builder._buyer_identity()
        # R84, R118.6: no buyer RNC on 43 and 47, nor on notes on them.
        rule_type = builder._rule_type()
        reference = builder.reference
        document = (
            self.env["l10n_do_ecf.document"]
            .sudo()
            .create(
                {
                    "move_id": self.id,
                    "company_id": company.id,
                    "environment": company.l10n_do_ecf_environment,
                    "document_type_id": self.env["l10n_latam.document.type"]
                    .search(
                        [("country_id.code", "=", "DO"), ("code", "=", type_code)],
                        limit=1,
                    )
                    .id,
                    "ecf_type": type_code,
                    "encf": encf,
                    "range_id": number_range.id,
                    "state": "to_send",
                    "filename": f"{company._l10n_do_ecf_rnc()}{encf}.xml",
                    "signed_at": signed_at["utc"],
                    "signed_at_local": signed_at["local"],
                    "security_code": xmldsig.security_code(signature_value),
                    "total_text": xmltools.fmt_amount(builder.total),
                    "buyer_rnc": rnc if rule_type not in ("43", "47") else False,
                    # R129: what l10n_do_dgii_formats reads per note.
                    "modified_ncf": reference.get("ncf") or False,
                    "modification_code": reference.get("code") or False,
                    "base_type": rule_type if type_code in NOTE_TYPES else False,
                    "issue_date": self.invoice_date,
                    "is_contingency": company.l10n_do_ecf_offline,
                    "is_replacement": replacement,
                    "is_rfce": type_code == "32" and builder.total < RFCE_THRESHOLD,
                    # R142: how the deductions were written.
                    "deduction_mode": builder.recorded_mode,
                }
            )
        )
        document._attach(document.filename, signed, "xml_attachment_id")
        self._message_log(
            body=self.env._(
                "e-CF %(encf)s signed (security code %(code)s).",
                encf=encf,
                code=document.security_code,
            )
        )
        return document

    # ------------------------------------------------------------------
    # Locks (R55, R76)
    # ------------------------------------------------------------------

    def _check_draftable(self):
        # EXTENDS account (R55)
        if not self.env.context.get("l10n_do_ecf_annulment"):
            for move in self:
                if move.l10n_do_ecf_state in UNDRAFTABLE_STATES:
                    raise UserError(
                        self.env._(
                            "%(move)s is %(state)s with DGII and cannot be reset "
                            "to draft. Issue a credit note, or void an unsent "
                            "number through ANECF.",
                            move=move.display_name,
                            state=dict(
                                self._fields[
                                    "l10n_do_ecf_state"
                                ]._description_selection(self.env)
                            )[move.l10n_do_ecf_state],
                        )
                    )
        return super()._check_draftable()

    @api.ondelete(at_uninstall=False)
    def _unlink_except_ecf(self):
        """R76: a move with e-CF documents is kept."""
        if any(move.l10n_do_ecf_document_ids for move in self):
            raise UserError(self.env._("A move with e-CF documents cannot be deleted."))

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_l10n_do_ecf_send(self):
        """Send or retry (R54: retry applies R52 first after a timeout)."""
        documents = self.l10n_do_ecf_document_ids.filtered(
            lambda d: d.state in ("to_send", "send_failed")
        )
        if any(d.company_id.l10n_do_ecf_offline for d in documents):
            raise UserError(self.env._("The company is in DGII offline mode."))
        documents.sudo().write({"next_check_at": False, "needs_review": False})
        for document in documents:
            if document.state == "send_failed" and document.failure_kind != "timeout":
                document._set_state("to_send")
        documents._send_after_commit()

    def action_l10n_do_ecf_check_status(self):
        self.l10n_do_ecf_document_ids.filtered(
            lambda d: d.state == "sent"
        )._check_status()

    def action_l10n_do_ecf_void(self):
        """R72: void the e-NCF of a signed move that was never transmitted."""
        self.ensure_one()
        document = self.l10n_do_ecf_document_id
        if document.state != "to_send" or document.sent_at or document.track_id:
            raise UserError(
                self.env._("Only an e-CF that was never sent can be voided.")
            )
        number = int(document.encf[3:])
        annulment = self.env["l10n_do_ecf.annulment"].create(
            {
                "company_id": self.company_id.id,
                "line_ids": [
                    fields.Command.create(
                        {
                            "document_type_id": document.document_type_id.id,
                            "first_number": number,
                            "last_number": number,
                        }
                    )
                ],
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "l10n_do_ecf.annulment",
            "res_id": annulment.id,
            "view_mode": "form",
        }

    def action_l10n_do_ecf_replace_contingency(self):
        """R99: issue the e-CF that replaces a series-B NCF issued in contingency."""
        self.ensure_one()
        ncf = (self.l10n_do_ecf_contingency_ncf or "").strip().upper()
        if self.state != "posted" or not self.company_id._l10n_do_ecf_is_active():
            raise UserError(
                self.env._("Only posted moves of an e-CF company can be replaced.")
            )
        if not MODIFIED_NCF_RE.match(ncf) or not ncf.startswith("B"):
            raise UserError(
                self.env._("Enter the series-B NCF (11 characters) that is replaced.")
            )
        if not self.l10n_do_ecf_contingency_date:
            raise UserError(self.env._("Enter the date of the replaced NCF."))
        if self.l10n_do_ecf_document_ids.filtered(lambda d: d.state != "rejected"):
            raise UserError(self.env._("This move already has an e-CF."))
        type_code = B_SERIES_TYPES.get(ncf[1:3])
        if type_code not in ECF_TYPES or type_code in ("33", "34"):
            raise UserError(self.env._("%s has no matching e-CF type.", ncf))
        self.company_id.sudo()._l10n_do_ecf_check_certificate()
        reference = {
            "ncf": ncf,
            "date": self.l10n_do_ecf_contingency_date,
            "code": "4",
            "reason": False,
            "total": None,
        }
        document = self._l10n_do_ecf_issue(type_code, reference, replacement=True)
        if not self.company_id.l10n_do_ecf_offline:
            document._send_after_commit()
        return True

    # ------------------------------------------------------------------
    # Printed representation (R80-R86)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_print_values(self):
        """Values used by the invoice report; empty when the move has no e-CF."""
        self.ensure_one()
        document = self.l10n_do_ecf_document_ids.filtered(
            lambda d: d.state != "annulled"
        ).sorted("id")[-1:]
        if not document:
            return {}
        type_code = document.ecf_type
        values = {
            "type_name": TYPE_PRINT_NAMES.get(type_code),
            "encf": document.encf,
            "expiry": document.range_id.expiry_date
            if type_code not in NO_EXPIRY_TYPES
            else False,
            "security_code": document.security_code,
            "signed_at": document.signed_at_local,
            "qr_url": self._l10n_do_ecf_qr_url(document),
            "test_mark": document.environment != "ecf",
            "contingency": document.is_contingency
            and document.state not in FINAL_STATES,
            "contingency_legend": CONTINGENCY_LEGEND,
            "modified_ncf": False,
            "modification": False,
            "late_credit_note": False,
        }
        root = self._l10n_do_ecf_print_root(document)
        values["totals"] = self._l10n_do_ecf_print_totals(document, root)
        values["adjustments"] = self._l10n_do_ecf_print_adjustments(root)
        # R80, R128: every e-CF that carries InformacionReferencia shows the
        # modified NCF and the code in words, read from the signed XML.
        reference = root.find("InformacionReferencia") if root is not None else None
        if reference is not None:
            values["modified_ncf"] = reference.findtext("NCFModificado")
            values["modification"] = dict(MODIFICATION_CODES).get(
                reference.findtext("CodigoModificacion")
            )
        values["late_credit_note"] = (
            LATE_CREDIT_NOTE_TEXT
            if root is not None
            and type_code == "34"
            and root.findtext("Encabezado/IdDoc/IndicadorNotaCredito") == "1"
            else False
        )
        # R128: no buyer block on a note on a 43; the beneficiary's foreign tax
        # ID on a note on a 47.
        base = document.base_type if type_code in NOTE_TYPES else type_code
        values["show_buyer"] = base != "43"
        values["foreign_id"] = (
            root.findtext("Encabezado/Comprador/IdentificadorExtranjero")
            if root is not None and type_code in NOTE_TYPES and base == "47"
            else False
        )
        return values

    def _l10n_do_ecf_print_root(self, document):
        """The signed XML of `document`, parsed; None when it cannot be read."""
        try:
            return xmltools.parse(
                base64.b64decode(document.xml_attachment_id.sudo().datas)
            )
        except Exception:  # pylint: disable=broad-except
            return None

    def _l10n_do_ecf_print_adjustments(self, root):
        """R113: (description, indicator in words, percentage or False, signed
        amount) of each global discount or surcharge of the signed XML."""
        if root is None:
            return []
        rows = []
        for entry in root.iterfind("DescuentosORecargos/DescuentoORecargo"):
            discount = entry.findtext("TipoAjuste") == "D"
            amount = entry.findtext("MontoDescuentooRecargo") or "0.00"
            percentage = entry.findtext("ValorDescuentooRecargo")
            rows.append(
                (
                    entry.findtext("DescripcionDescuentooRecargo")
                    or ("Descuento" if discount else "Recargo"),
                    INDICATOR_WORDS.get(
                        entry.findtext("IndicadorFacturacionDescuentooRecargo"), ""
                    ),
                    f"{percentage} %"
                    if entry.findtext("TipoValor") == "%" and percentage
                    else False,
                    f"-{amount}" if discount else amount,
                )
            )
        return rows

    def _get_move_lines_to_report(self):
        # EXTENDS account: R113, the global adjustment lines of a signed e-CF
        # are printed as its DescuentosORecargos entries, not as lines; R137,
        # R141.6: so are its down-payment deductions (as entries, or as the
        # advance after the total), and a 0.00 one is not printed (R131.3).
        lines = super()._get_move_lines_to_report()
        if not self.l10n_do_ecf_document_ids.filtered(lambda d: d.state != "annulled"):
            return lines
        return lines.filtered(
            lambda line: not line._l10n_do_ecf_adjustment_kind()
            and line._l10n_do_ecf_down_payment_role() not in ("deduction", "ignored")
        )

    def _l10n_do_ecf_print_totals(self, document, root=None):
        """R82: the totals DGII lists, read from the signed XML (amounts in DOP)."""
        if root is None:
            root = self._l10n_do_ecf_print_root(document)
        if root is None:
            return []
        totals = root.find("Encabezado/Totales")
        if totals is None:
            return []
        suffix = " (DOP)" if self.currency_id != self.company_id.currency_id else ""
        labels = {"001": "Propina legal", "002": "CDT"}
        rows = []
        for tag, label in (
            ("MontoGravadoTotal", "Subtotal gravado"),
            ("MontoExento", "Subtotal exento"),
            ("TotalITBIS", "Total ITBIS"),
        ):
            if totals.findtext(tag):
                rows.append((label + suffix, totals.findtext(tag)))
        for tax in totals.findall("ImpuestosAdicionales/ImpuestoAdicional"):
            code = tax.findtext("TipoImpuesto")
            label = labels.get(code, f"Otros impuestos ({code})")
            rows.append((label + suffix, tax.findtext("OtrosImpuestosAdicionales")))
        rows.append(("Total" + suffix, totals.findtext("MontoTotal")))
        # R141.6: the advance and the amount to pay, after the total.
        advance = totals.findtext("MontoAvancePago")
        if advance:
            rows.append(("Anticipo" + suffix, f"-{advance}"))
            rows.append(("Valor a pagar" + suffix, totals.findtext("ValorPagar")))
        return rows

    @api.model
    def _l10n_do_ecf_qr_url_from_values(
        self,
        environment,
        rnc,
        buyer_rnc,
        encf,
        issue_date,
        total_text,
        signed_at_local,
        security_code,
        rfce,
    ):
        """R84: the verification URL encoded in the QR code."""

        def encode(value):
            return quote(value or "", safe="")

        code = encode(security_code)
        if rfce:
            return (
                f"https://fc.dgii.gov.do/{environment}/ConsultaTimbreFC?RncEmisor={rnc}"
                f"&ENCF={encf}&MontoTotal={total_text}&CodigoSeguridad={code}"
            )
        parts = [f"RncEmisor={rnc}"]
        if buyer_rnc and encf[1:3] not in ("43", "47"):
            parts.append(f"RncComprador={buyer_rnc}")
        parts += [
            f"ENCF={encf}",
            f"FechaEmision={xmltools.fmt_date(issue_date)}",
            f"MontoTotal={total_text}",
            "FechaFirma={}".format((signed_at_local or "").replace(" ", "%20")),
            f"CodigoSeguridad={code}",
        ]
        return f"https://ecf.dgii.gov.do/{environment}/ConsultaTimbre?" + "&".join(
            parts
        )

    def _l10n_do_ecf_qr_url(self, document):
        return self._l10n_do_ecf_qr_url_from_values(
            document.environment,
            document.company_id._l10n_do_ecf_rnc(),
            document.buyer_rnc,
            document.encf,
            document.issue_date,
            document.total_text,
            document.signed_at_local,
            document.security_code,
            document.is_rfce,
        )

    def _l10n_do_ecf_qr_image(self):
        """R83: QR code (version 8 or larger when the URL needs it) as a data URI."""
        self.ensure_one()
        values = self._l10n_do_ecf_print_values()
        if not values:
            return False
        from ..tools.qr import qr_data_uri

        return qr_data_uri(values["qr_url"])

    def _get_invoice_extra_attachments_ecf(self):
        self.ensure_one()
        document = self.l10n_do_ecf_document_ids.filtered(
            lambda d: d.state != "annulled"
        ).sorted("id")[-1:]
        return document.xml_attachment_id

    def _l10n_do_ecf_signed_xml(self):
        self.ensure_one()
        document = self.l10n_do_ecf_document_id
        return (
            base64.b64decode(document.xml_attachment_id.sudo().datas)
            if document
            else b""
        )
