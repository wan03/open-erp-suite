import base64
import copy
from datetime import timezone
from urllib.parse import quote

from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from ..const import (
    ACCEPTED_STATES,
    CATEGORY_DEFAULT_TYPE,
    CONTINGENCY_LEGEND,
    CREDIT_NOTE_TYPES,
    DEBIT_NOTE_TYPES,
    DO_TZ,
    ECF_STATES,
    ECF_TYPES,
    ENCF_RE,
    ENVIRONMENTS,
    FINAL_STATES,
    INCOME_TYPES,
    MODIFICATION_CODES,
    MODIFIED_NCF_RE,
    NO_EXPIRY_TYPES,
    PURCHASE_TYPES,
    RFCE_THRESHOLD,
    SALE_INVOICE_TYPES,
    TYPE_PRINT_NAMES,
)
from ..tools import xmldsig, xmltools
from ..tools.ecf_builder import B_SERIES_TYPES, INDICATOR_WORDS, EcfBuilder

NOTE_MODIFICATION_CODES = ("1", "2", "3")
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

    @api.depends("reversed_entry_id", "debit_origin_id", "amount_total")
    def _compute_l10n_do_ecf_reference(self):
        """R11, R12: fill the reference from the origin; defaults 1 (full credit
        note), 3 (partial credit note, debit note)."""
        for move in self:
            origin = move.reversed_entry_id or move.debit_origin_id
            if not origin or move.state != "draft":
                continue
            move.l10n_do_ecf_modified_ncf = origin.l10n_do_ecf_encf or origin.name
            move.l10n_do_ecf_modified_date = origin.invoice_date
            if move.debit_origin_id:
                move.l10n_do_ecf_modification_code = "3"
            elif move.l10n_do_ecf_modification_code != "2":
                full = (
                    float_compare(
                        move.amount_total,
                        origin.amount_total,
                        precision_rounding=move.currency_id.rounding,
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

    def _l10n_do_ecf_allowed_types(self):
        """R8: allowed types per move kind."""
        self.ensure_one()
        if self.move_type == "out_invoice":
            if self.debit_origin_id:
                return DEBIT_NOTE_TYPES
            return SALE_INVOICE_TYPES + DEBIT_NOTE_TYPES
        if self.move_type == "out_refund":
            return CREDIT_NOTE_TYPES
        if self.move_type == "in_invoice":
            return PURCHASE_TYPES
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
        if self.move_type == "in_invoice":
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
        return super(AccountMove, self - ecf_moves)._compute_name()

    # ------------------------------------------------------------------
    # Checks before posting (R8-R12)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_reference(self):
        """R11, R36, R99: the referenced document, as a dict for the builder."""
        self.ensure_one()
        origin = self.reversed_entry_id or self.debit_origin_id
        return {
            "ncf": (self.l10n_do_ecf_modified_ncf or "").strip().upper() or False,
            "date": self.l10n_do_ecf_modified_date,
            "code": self.l10n_do_ecf_modification_code,
            "reason": self.l10n_do_ecf_modification_reason,
            "total": origin._l10n_do_ecf_total_dop() if origin else None,
        }

    def _l10n_do_ecf_total_dop(self):
        """MontoTotal (DOP) of the latest accepted e-CF, else the move's total."""
        self.ensure_one()
        document = self.l10n_do_ecf_document_ids.filtered(
            lambda d: d.state in ACCEPTED_STATES
        ).sorted("id")[-1:]
        if document and document.total_text:
            return float(document.total_text)
        return abs(self.amount_total_signed)

    def _l10n_do_ecf_check_reference(self, type_code):
        """R11, R12."""
        self.ensure_one()
        errors = []
        reference = self._l10n_do_ecf_reference()
        if type_code in ("33", "34"):
            if not reference["ncf"] or not MODIFIED_NCF_RE.match(reference["ncf"]):
                errors.append(self.env._("the e-NCF or NCF of the modified document"))
            if not reference["date"]:
                errors.append(self.env._("the date of the modified document"))
            if reference["code"] not in NOTE_MODIFICATION_CODES:
                errors.append(self.env._("a modification code 1, 2 or 3"))
        if errors:
            raise UserError(
                self.env._(
                    "The note %(name)s needs %(missing)s.",
                    name=self.display_name,
                    missing=", ".join(errors),
                )
            )
        # TODO: refuse, or write zeros while the move credits amounts (question 6 on
        # issue #6).
        if (
            type_code == "34"
            and reference["code"] == "2"
            and not self.currency_id.is_zero(self.amount_total)
        ):
            raise UserError(
                self.env._(
                    "A credit note that only corrects text (code 2) carries no "
                    "amounts: "
                    "set its line prices to zero."
                )
            )
        if type_code == "34":
            self._l10n_do_ecf_check_credited_total(reference)

    def _l10n_do_ecf_check_credited_total(self, reference):
        """R12: credit notes may not exceed the credited document's MontoTotal."""
        origin = self.reversed_entry_id
        if not origin:
            return
        others = self.search(
            [
                ("reversed_entry_id", "=", origin.id),
                ("id", "!=", self.id),
                ("state", "=", "posted"),
                ("l10n_do_ecf_state", "in", ("to_send", "sent", *ACCEPTED_STATES)),
            ]
        )
        credited = sum(abs(m.amount_total_signed) for m in others) + abs(
            self.amount_total_signed
        )
        if float_compare(credited, reference["total"] or 0.0, precision_digits=2) > 0:
            raise UserError(
                self.env._(
                    "The credit notes on %(origin)s would total %(credited).2f, more "
                    "than "
                    "the credited document (%(total).2f).",
                    origin=origin.display_name,
                    credited=credited,
                    total=reference["total"] or 0.0,
                )
            )

    def _l10n_do_ecf_check_before_post(self):
        for move in self:
            if move.move_type == "in_refund" and move._l10n_do_ecf_applies():
                raise UserError(
                    self.env._(
                        "Credit notes on e-CF types 41, 43 and 47 are not supported."
                    )
                )
            if not move._l10n_do_ecf_is_required():
                continue
            type_code = move.l10n_do_ecf_type_code
            if type_code not in move._l10n_do_ecf_allowed_types():
                raise UserError(
                    self.env._(
                        "The e-CF type %(type)s cannot be used on %(move)s.",
                        type=type_code,
                        move=move.display_name,
                    )
                )
            if (
                move.move_type == "out_invoice"
                and type_code == "33"
                and not (move.debit_origin_id or move.l10n_do_ecf_modified_ncf)
            ):
                raise UserError(
                    self.env._("A debit note (type 33) needs the document it modifies.")
                )
            move._l10n_do_ecf_check_reference(type_code)
            move.company_id.sudo()._l10n_do_ecf_check_certificate()

    # ------------------------------------------------------------------
    # Posting (R21)
    # ------------------------------------------------------------------

    def _post(self, soft=True):
        # EXTENDS account
        self._l10n_do_ecf_check_before_post()
        posted = super()._post(soft)
        to_issue = posted.filtered(lambda m: m._l10n_do_ecf_is_required())
        for move in to_issue.sorted(lambda m: (m.invoice_date or m.date, m.id)):
            move._l10n_do_ecf_issue()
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
                    "buyer_rnc": rnc if type_code not in ("43", "47") else False,
                    "issue_date": self.invoice_date,
                    "is_contingency": company.l10n_do_ecf_offline,
                    "is_replacement": replacement,
                    "is_rfce": type_code == "32" and builder.total < RFCE_THRESHOLD,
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
        }
        root = self._l10n_do_ecf_print_root(document)
        values["totals"] = self._l10n_do_ecf_print_totals(document, root)
        values["adjustments"] = self._l10n_do_ecf_print_adjustments(root)
        if type_code in ("33", "34"):
            values["modified_ncf"] = self.l10n_do_ecf_modified_ncf
            values["modification"] = dict(MODIFICATION_CODES).get(
                self.l10n_do_ecf_modification_code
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
        # are printed as its DescuentosORecargos entries, not as lines.
        lines = super()._get_move_lines_to_report()
        if not self.l10n_do_ecf_document_ids.filtered(lambda d: d.state != "annulled"):
            return lines
        return lines.filtered(lambda line: not line._l10n_do_ecf_adjustment_kind())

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
