"""Where the module plugs into Community import (spec R6-R13), and the read
bill: its tab, banner, edits, posting gate and actions (R36-R49); the read bill
when the XML arrives (R58, R62-R63) and the import's duplicate rule (R62.4)."""

from markupsafe import Markup, escape

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..const import READ_BILL_STATES
from ..tools import texts, values
from .l10n_do_bill_reading import is_pdf

PURCHASE_TYPES = ("in_invoice", "in_refund", "in_receipt")


class AccountMove(models.Model):
    _inherit = "account.move"

    l10n_do_bill_reading_id = fields.Many2one(
        "l10n_do_bill.reading",
        string="Read document",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    l10n_do_bill_is_read = fields.Boolean(
        string="Read bill", compute="_compute_l10n_do_bill_is_read"
    )

    # R46.5
    l10n_do_bill_lines_changed = fields.Boolean(
        string="Lines changed by a person", readonly=True, copy=False
    )
    # R45: the tab "Document reading"
    l10n_do_bill_value_ids = fields.One2many(
        "l10n_do_bill.reading.value", "move_id", string="Values read"
    )
    l10n_do_bill_check_ids = fields.One2many(
        "l10n_do_bill.reading.check", "move_id", string="Checks", readonly=True
    )
    l10n_do_bill_reading_state = fields.Selection(
        related="l10n_do_bill_reading_id.state", string="Reading state"
    )
    l10n_do_bill_text = fields.Text(
        related="l10n_do_bill_reading_id.text",
        string="Text read",
        groups="account.group_account_user",
    )
    l10n_do_bill_banner = fields.Html(
        string="Reading banner", compute="_compute_l10n_do_bill_banner"
    )
    l10n_do_bill_xml_missing = fields.Boolean(
        string="XML missing", compute="_compute_l10n_do_bill_banner"
    )
    # R49
    l10n_do_bill_dgii_check_ids = fields.One2many(
        "l10n_do_bill.dgii_check", "move_id", string="DGII checks", readonly=True
    )

    @api.depends(
        "l10n_do_bill_reading_id.state",
        "l10n_do_bill_check_ids.is_open",
        "l10n_do_bill_check_ids.severity",
    )
    @api.depends_context("lang")
    def _compute_l10n_do_bill_banner(self):
        """R36, R45: the open errors and warnings in words."""
        for move in self:
            move.l10n_do_bill_banner = False
            move.l10n_do_bill_xml_missing = False
            if not move.l10n_do_bill_is_read:
                continue
            checks = move.l10n_do_bill_check_ids.filtered("is_open")
            move.l10n_do_bill_xml_missing = "xml_missing" in checks.mapped("code")
            shown = checks.filtered(
                lambda c: c.severity in ("error", "warning") or c.code == "xml_missing"
            ).sorted(lambda c: (c.severity_order, c.id))
            items = Markup("").join(
                Markup("<li>%s</li>") % check.message for check in shown
            )
            move.l10n_do_bill_banner = Markup("<strong>%s</strong><ul>%s</ul>") % (
                self.env._("Read from a document: check the values before posting"),
                items,
            )

    @api.depends("l10n_do_bill_reading_id")
    def _compute_l10n_latam_use_documents(self):
        # EXTENDS l10n_latam_invoice_document (R45): the supplier issued the
        # document read, so the bill carries none of the company's own document
        # types, as the receiver does for the bill of a received e-CF.
        res = super()._compute_l10n_latam_use_documents()
        self.filtered("l10n_do_bill_reading_id").l10n_latam_use_documents = False
        return res

    @api.depends("l10n_do_bill_reading_id.state")
    def _compute_l10n_do_bill_is_read(self):
        """Terms, "Read bill": linked to a reading to review or confirmed."""
        for move in self:
            move.l10n_do_bill_is_read = (
                move.l10n_do_bill_reading_id.state in READ_BILL_STATES
            )

    # ------------------------------------------------------------------
    # R7.2: uploads
    # ------------------------------------------------------------------

    @api.model
    def _create_records_from_attachments(self, attachments, grouping_method=None):
        # EXTENDS account (R6, R7.2): the files this module reads leave before
        # Community (and the e-CF import, below this override) see the entry.
        holder = self.env.context.get("l10n_do_bill_holder")
        journal = (
            self.env["account.journal"]
            .browse(self.env.context.get("default_journal_id"))
            .exists()
        )
        if (
            holder is None
            or not journal
            or journal.type != "purchase"
            or not journal.company_id._l10n_do_bill_active()
        ):
            return super()._create_records_from_attachments(
                attachments, grouping_method
            )
        Reading = self.env["l10n_do_bill.reading"]
        taken = Reading._l10n_do_bill_take(journal.company_id, "upload", attachments)
        if not taken:
            return super()._create_records_from_attachments(
                attachments, grouping_method
            )
        Reading._l10n_do_bill_check_upload(journal)
        readings = Reading._l10n_do_bill_create_readings(
            journal, "upload", taken, user_id=self.env.user.id
        )
        rest = attachments - taken
        records = self.browse()
        if rest:
            records = super()._create_records_from_attachments(rest, grouping_method)
        readings._l10n_do_bill_run_inline()
        holder["readings"] = readings
        return records

    # ------------------------------------------------------------------
    # R7.1, R12.2: e-mails to a purchase journal's alias
    # ------------------------------------------------------------------

    def _message_post_after_hook(self, new_message, message_values):
        # EXTENDS account (R7, R9, R12.2)
        attachments = new_message.attachment_ids
        journal = self.journal_id if len(self) == 1 else self.env["account.journal"]
        if (
            len(self) != 1
            or not attachments
            or not self.env.context.get("from_alias")
            or new_message.message_type != "email"
            or self.env.context.get("disable_attachment_import")
            or self.move_type not in PURCHASE_TYPES
            or journal.type != "purchase"
            or not journal.company_id._l10n_do_bill_active()
        ):
            return super()._message_post_after_hook(new_message, message_values)
        Reading = self.env["l10n_do_bill.reading"]
        taken = Reading._l10n_do_bill_take(journal.company_id, "email", attachments)
        if not taken:
            return super()._message_post_after_hook(new_message, message_values)
        Reading.sudo()._l10n_do_bill_create_readings(
            journal,
            "email",
            taken,
            entry_ref=new_message.message_id or None,
            sender=new_message.email_from or False,
            subject=new_message.subject or False,
            message_ref=new_message.message_id or False,
            email_move_id=self.id,
            email_partner_id=self.partner_id.id,
        )
        # R7.2: Community (and the e-CF import) see the other files only; the
        # e-mail keeps every file.
        rest = attachments - taken
        new_message.sudo().attachment_ids = [fields.Command.set(rest.ids)]
        message_values = dict(
            message_values,
            attachment_ids=[fields.Command.link(a.id) for a in rest],
        )
        res = super()._message_post_after_hook(new_message, message_values)
        new_message.sudo().attachment_ids = [fields.Command.link(a.id) for a in taken]
        # R9: e-mail entries are always read in the background.
        self.env.ref("l10n_do_bill_pdf_text.ir_cron_read")._trigger()
        return res

    # ------------------------------------------------------------------
    # R7.3, R12.4: a file posted on an existing bill
    # ------------------------------------------------------------------

    def _get_edi_decoder(self, file_data, new=False):
        # EXTENDS account (R7.3): priority 25, only where Community decodes a
        # file on an existing bill.
        if (
            not new
            and file_data.get("import_file_type") == "pdf"
            and self.move_type in PURCHASE_TYPES
            and self.company_id._l10n_do_bill_active()
            and is_pdf(file_data.get("raw"))
            and file_data.get("attachment")
        ):
            return {"priority": 25, "decoder": self._l10n_do_bill_decode}
        return super()._get_edi_decoder(file_data, new)

    def _l10n_do_bill_decode(self, invoice, file_data, new=False):
        """R12.4: a file posted on an existing draft vendor bill without
        invoice lines is read into that bill; on a bill with lines, Community's
        reason. Returns None when the file was read."""
        if invoice.invoice_line_ids:
            return invoice._reason_cannot_decode_has_invoice_lines()
        if invoice.state != "draft":
            return self.env._("The bill is not a draft.")
        Reading = self.env["l10n_do_bill.reading"]
        attachment = file_data["attachment"]
        if not Reading._l10n_do_bill_take(invoice.company_id, "chatter", attachment):
            return self.env._("The file is not read: it carries an XML document.")
        reading = Reading.sudo()._l10n_do_bill_create_readings(
            invoice.journal_id, "chatter", attachment, user_id=self.env.user.id
        )
        reading.bill_id = invoice
        reading._l10n_do_bill_process()
        return None

    # ------------------------------------------------------------------
    # R13: no automatic posting
    # ------------------------------------------------------------------

    def _autopost_bill(self):
        # EXTENDS account (R13): never for a read bill.
        self.ensure_one()
        if not self.l10n_do_bill_is_read:
            return super()._autopost_bill()
        self._l10n_do_bill_autopost_skipped()
        return None

    def _l10n_do_bill_autopost_skipped(self):
        """R13: the note autopost_skipped, when Community would have posted."""
        self.ensure_one()
        if (
            self.company_id.autopost_bills
            and self.partner_id
            and self.is_purchase_document(include_receipts=True)
            and self.partner_id.autopost_bills == "always"
        ):
            self.sudo()._message_log(
                body=self.env._(
                    "Automatic posting was skipped: a bill read from a document is "
                    "posted only by a person."
                )
            )

    @api.constrains("auto_post", "l10n_do_bill_reading_id")
    def _check_l10n_do_bill_auto_post(self):
        """R48: a read bill is never posted by the scheduled auto-posting."""
        for move in self:
            if move.l10n_do_bill_is_read and move.auto_post != "no":
                raise ValidationError(
                    self.env._(
                        "A bill read from a document is posted only by a person; "
                        "it cannot be posted automatically."
                    )
                )

    # ------------------------------------------------------------------
    # R71: deleting a read bill
    # ------------------------------------------------------------------

    def unlink(self):
        # EXTENDS account (R71): its reading is discarded, and kept.
        readings = (
            self.env["l10n_do_bill.reading"]
            .sudo()
            .search([("bill_id", "in", self.ids)])
        )
        readings.filtered(
            lambda r: r.state in ("to_review", "confirmed", "nothing_read", "failed")
        ).write({"state": "discarded"})
        return super(
            AccountMove, self.with_context(l10n_do_bill_building=True)
        ).unlink()

    # ------------------------------------------------------------------
    # R40: expense type
    # ------------------------------------------------------------------

    def _l10n_do_dgii_default_expense_type(self):
        # EXTENDS l10n_do_dgii_formats (R40): a read bill falls back on the
        # company's default expense type for received e-CF, as the receiver's.
        code = super()._l10n_do_dgii_default_expense_type()
        if code or not self.l10n_do_bill_reading_id:
            return code
        return self.company_id.l10n_do_ecf_rcv_expense_type or False

    # ------------------------------------------------------------------
    # R46.3, R46.5: a person's edits
    # ------------------------------------------------------------------

    def write(self, vals):
        # EXTENDS account (R46.3): the bill's fields that are values.
        if self.env.context.get("l10n_do_bill_building"):
            return super().write(vals)
        moves = self.browse()
        if set(vals) & set(EDITED_FIELDS):
            moves = self.filtered(
                lambda m: m.l10n_do_bill_is_read and m.state == "draft"
            )
        before = {
            move.id: {name: move[name] for name in EDITED_FIELDS} for move in moves
        }
        res = super().write(vals)
        for move in moves:
            # Refresh even when no value changed: choosing the partner of the
            # read RNC closes supplier_ambiguous (R40).
            changes = move._l10n_do_bill_edited_values(vals, before[move.id])
            move.l10n_do_bill_reading_id._l10n_do_bill_bill_edited(changes)
        if "l10n_do_bill_value_ids" in vals:
            # Values edited on the bill form: the bill syncs its tax lines only
            # when its write ends, so the checks that compare the bill with the
            # values run again now.
            self.l10n_do_bill_reading_id._l10n_do_bill_refresh()
        return res

    def _l10n_do_bill_edited_values(self, vals, before):
        """{value key: canonical value} of the bill fields a person changed."""
        self.ensure_one()
        reading = self.l10n_do_bill_reading_id
        changes = {}
        if "partner_id" in vals and self.partner_id != before["partner_id"]:
            partner = self.partner_id.commercial_partner_id
            changes["supplier_rnc"] = (
                "".join(ch for ch in partner.vat or "" if ch.isdigit()) or False
            )
        for name in ("ref", "l10n_do_dgii_fiscal_number"):
            if name in vals and self[name] != before[name]:
                try:
                    changes["fiscal_number"] = values.parse("ncf", self[name] or "")
                except ValueError:
                    continue
        if "invoice_date" in vals and self.invoice_date != before["invoice_date"]:
            changes["invoice_date"] = (
                self.invoice_date.isoformat() if self.invoice_date else False
            )
        if (
            "invoice_date_due" in vals
            and self.invoice_date_due != before["invoice_date_due"]
            and reading._l10n_do_bill_get("due_date")
        ):
            changes["due_date"] = (
                self.invoice_date_due.isoformat() if self.invoice_date_due else False
            )
        if "currency_id" in vals and self.currency_id != before["currency_id"]:
            changes["currency"] = self.currency_id.name
        current = reading._l10n_do_bill_value_records()
        return {
            key: value
            for key, value in changes.items()
            if key in current and (current[key].value or False) != value
        }

    def _l10n_do_bill_lines_touched(self):
        """R46.5: a person changed the lines of these read bills."""
        moves = self.filtered(lambda m: not m.l10n_do_bill_lines_changed)
        if moves:
            moves.with_context(l10n_do_bill_building=True).sudo().write(
                {"l10n_do_bill_lines_changed": True}
            )
        self.l10n_do_bill_reading_id._l10n_do_bill_refresh()

    # ------------------------------------------------------------------
    # R47, R48: the posting gate
    # ------------------------------------------------------------------

    def _post(self, soft=True):
        # EXTENDS account (R47, R48): a read bill is posted only once its
        # reading is confirmed and the company's settings allow it. Every way
        # of posting (button, bulk wizard, scheduled action) comes here.
        for move in self:
            if not move.l10n_do_bill_is_read:
                continue
            causes = move.l10n_do_bill_reading_id._l10n_do_bill_post_causes(self.env)
            if causes:
                raise UserError("\n".join(causes))
        return super()._post(soft)

    # ------------------------------------------------------------------
    # Actions of the tab (R37, R38, R40, R46)
    # ------------------------------------------------------------------

    def _l10n_do_bill_reading(self):
        self.ensure_one()
        reading = self.l10n_do_bill_reading_id
        if not self.l10n_do_bill_is_read:
            raise UserError(self.env._("This bill was not read from a document."))
        self.check_access("write")
        return reading

    def action_l10n_do_bill_confirm_values(self):
        return self._l10n_do_bill_reading().action_l10n_do_bill_confirm_values()

    def action_l10n_do_bill_rebuild_lines(self):
        """R46.5: "Rebuild lines from values" (the button asks first)."""
        reading = self._l10n_do_bill_reading()
        if self.state != "draft":
            raise UserError(self.env._("Only the lines of a draft can be rebuilt."))
        reading._l10n_do_bill_build_lines(self)
        reading._l10n_do_bill_refresh()
        return True

    def action_l10n_do_bill_dgii_check(self):
        """R37, R49: the DGII dialog."""
        self._l10n_do_bill_reading()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Check on DGII's page"),
            "res_model": "l10n_do_bill.dgii_check.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_move_id": self.id},
        }

    def action_l10n_do_bill_request_xml(self):
        """R38: Community's composer to the supplier, no attachment; nothing
        is sent until the user presses Send."""
        reading = self._l10n_do_bill_reading()
        if not self.l10n_do_bill_xml_missing:
            raise UserError(self.env._("The XML of this e-CF is not missing."))
        encf = reading._l10n_do_bill_fiscal()
        issued = reading._l10n_do_bill_get("invoice_date")
        total = reading._l10n_do_bill_get("total")
        body = self.env._(
            "Hello, we received the printed representation of e-CF %(encf)s dated "
            "%(date)s for %(total)s. Please send us its XML file.",
            encf=encf,
            date=texts.day(issued.isoformat()) if issued else "-",
            total=texts.amount(total) if total is not None else "-",
        )
        partner = self.partner_id.commercial_partner_id
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Ask the supplier for the XML"),
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
            "context": {
                "default_model": "account.move",
                "default_res_ids": self.ids,
                "default_composition_mode": "comment",
                "default_subject": self.env._("XML of e-CF %(encf)s", encf=encf),
                "default_body": Markup("<p>%s</p>") % escape(body),
                "default_partner_ids": partner.ids if partner.email else [],
                "default_attachment_ids": [Command.clear()],
                "default_template_id": False,
                "mark_invoice_as_sent": False,
            },
        }

    def action_l10n_do_bill_create_supplier(self):
        """R40: "Create supplier from document"; never done automatically."""
        reading = self._l10n_do_bill_reading()
        return self._l10n_do_bill_create_supplier(
            reading._l10n_do_bill_get("supplier_name")
        )

    def _l10n_do_bill_create_supplier(self, name):
        """R40, R30.3: a company partner named `name` with the document's
        supplier RNC, set on the draft."""
        reading = self._l10n_do_bill_reading()
        rnc = reading._l10n_do_bill_get("supplier_rnc")
        if not rnc:
            raise UserError(self.env._("The document gives no supplier RNC."))
        if self.partner_id:
            raise UserError(self.env._("The bill already has a supplier."))
        self.check_access("write")
        # sudo: invoicing users may lack partner creation rights; the
        # partner holds only what the document printed or the registry lists.
        partner = (
            self.env["res.partner"]
            .sudo()
            .create(
                {
                    "name": name or rnc,
                    "vat": rnc,
                    "is_company": True,
                    "country_id": self.env.ref("base.do").id,
                }
            )
        )
        self.partner_id = partner
        return True

    # R58: the draft offers to attach its file to the booked document.
    l10n_do_bill_duplicate_found = fields.Boolean(
        string="Already booked", compute="_compute_l10n_do_bill_xml_actions"
    )
    # R63.3
    l10n_do_bill_can_rebuild = fields.Boolean(
        string="Can be rebuilt from the XML",
        compute="_compute_l10n_do_bill_xml_actions",
    )

    @api.depends(
        "state",
        "l10n_do_bill_reading_id.state",
        "l10n_do_bill_check_ids.is_open",
        "l10n_do_ecf_rcv_received_id",
    )
    def _compute_l10n_do_bill_xml_actions(self):
        for move in self:
            reading = move.l10n_do_bill_reading_id
            move.l10n_do_bill_duplicate_found = bool(
                move.state == "draft"
                and move.l10n_do_bill_is_read
                and move.l10n_do_bill_check_ids.filtered(
                    lambda c: c.is_open and c.code == "duplicate_found"
                )
            )
            move.l10n_do_bill_can_rebuild = bool(
                move.state == "posted"
                and reading.state == "superseded"
                and move.l10n_do_ecf_rcv_received_id
            )

    # ------------------------------------------------------------------
    # R62.1: the receiver builds into the read draft
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        # EXTENDS account (R62.1): while a received e-CF is built into a read
        # draft, the bill the receiver creates is that draft, rebuilt.
        into = self.env.context.get("l10n_do_bill_into_move_id")
        if (
            into
            and len(vals_list) == 1
            and vals_list[0].get("l10n_do_ecf_rcv_received_id")
        ):
            move = self.browse(into).exists()
            if move and move.state == "draft":
                return move._l10n_do_bill_rebuild_with(vals_list[0])
        return super().create(vals_list)

    def _l10n_do_bill_rebuild_with(self, vals):
        """R62.1: header, lines, taxes and 606 data from the XML replace the
        read values; the bill keeps its id and its journal."""
        self.ensure_one()
        vals = dict(vals)
        for name in ("company_id", "journal_id"):
            vals.pop(name, None)
        lines = vals.pop("invoice_line_ids", [])
        reset = {
            "reversed_entry_id": False,
            "l10n_do_dgii_modified_fiscal_number": False,
            "l10n_do_bill_lines_changed": False,
        }
        if "debit_origin_id" in self._fields:
            reset["debit_origin_id"] = False
        building = self.with_context(
            l10n_do_bill_building=True,
            l10n_do_ecf_rcv_no_recheck=True,
            l10n_do_bill_into_move_id=False,
        )
        old = self.invoice_line_ids
        building.write(
            {
                **reset,
                **vals,
                "invoice_line_ids": [Command.unlink(line.id) for line in old] + lines,
            }
        )
        return self

    # ------------------------------------------------------------------
    # R58, R63.3: actions
    # ------------------------------------------------------------------

    def action_l10n_do_bill_attach_existing(self):
        """R58: "Attach to the existing bill and discard this draft"."""
        reading = self._l10n_do_bill_reading()
        return reading.action_l10n_do_bill_attach_existing()

    def action_l10n_do_bill_rebuild_from_xml(self):
        """R63.3: "Rebuild from the XML", for invoicing users."""
        self.ensure_one()
        if not self.env.user.has_group("account.group_account_invoice"):
            raise AccessError(
                self.env._("Only invoicing users can rebuild a bill from its XML.")
            )
        self.check_access("write")
        self.env["l10n_do_ecf.received"]._l10n_do_bill_rebuild(self)
        return True

    # ------------------------------------------------------------------
    # R62.4: a read bill is not a hand-typed bill for import R21
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_ecf_imp_manual_bills(self, company, rnc, number, states=None):
        # EXTENDS l10n_do_ecf_receiver_import (R62.4): for the refusal
        # duplicate_manual_bill (import R21, the only caller that passes
        # `states`), read bills are left out: the import goes on and the
        # receiver builds into them (R62, R63). References of notes (import
        # R32, R42 here) still find them.
        bills = super()._l10n_do_ecf_imp_manual_bills(company, rnc, number, states)
        if states is None or not self.env.context.get("l10n_do_bill_import"):
            return bills
        return bills.filtered(
            lambda m: m.l10n_do_bill_reading_id.state not in READ_BILL_STATES
        )

    def _l10n_do_ecf_imp_decode(self, invoice, file_data, new=False):
        # EXTENDS l10n_do_ecf_receiver_import (R62.4): an e-CF posted on a bill
        return super(
            AccountMove, self.with_context(l10n_do_bill_import=True)
        )._l10n_do_ecf_imp_decode(invoice, file_data, new)


# R46.3: bill fields that are values.
EDITED_FIELDS = (
    "partner_id",
    "ref",
    "l10n_do_dgii_fiscal_number",
    "invoice_date",
    "invoice_date_due",
    "currency_id",
)


class L10nDoEcfImportBatch(models.Model):
    _inherit = "l10n_do_ecf.import.batch"

    def _l10n_do_ecf_imp_importer(self):
        # EXTENDS l10n_do_ecf_receiver_import (R62.4): uploads and e-mails
        return super(
            L10nDoEcfImportBatch, self.with_context(l10n_do_bill_import=True)
        )._l10n_do_ecf_imp_importer()
