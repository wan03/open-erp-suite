"""Where the module plugs into Community import (spec R6-R13)."""

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..const import READ_BILL_STATES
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
        return super().unlink()
