"""Where the module plugs into Community import (spec R6-R16, R31, R44)."""

from email.utils import getaddresses

from odoo import api, fields, models
from odoo.tools import SQL

from odoo.addons.l10n_do_ecf.const import INBOUND_PATH_RECEPTION
from odoo.addons.l10n_do_ecf_receiver.tools.xmlcheck import text

from ..const import MAX_XML_BYTES
from ..tools import files, texts
from .importer import Importer, Item, Run

FILE_TYPE = "l10n_do_ecf"
PURCHASE_TYPES = ("in_invoice", "in_refund", "in_receipt")


class AccountMove(models.Model):
    _inherit = "account.move"

    # R31.3, R44: banner lines, computed from the linked record.
    l10n_do_ecf_imp_banner = fields.Text(compute="_compute_l10n_do_ecf_imp_banner")
    l10n_do_ecf_imp_sender_warning = fields.Char(
        compute="_compute_l10n_do_ecf_imp_banner"
    )

    @api.depends(
        "l10n_do_ecf_rcv_received_id.receipt_state",
        "partner_id",
        "partner_id.email",
    )
    @api.depends_context("lang")
    def _compute_l10n_do_ecf_imp_banner(self):
        for move in self:
            record = move.l10n_do_ecf_rcv_received_id.sudo()
            banner = False
            warning = False
            if record.receipt_state == "imported":
                banner = self.env._(
                    "Imported from a file: no receipt (ARECF) was sent to the "
                    "supplier. Once DGII accepts it you can post the bill. If the "
                    "supplier needs a receipt, ask it to deliver the e-CF to your "
                    "reception service."
                )
                company = record.company_id
                if company.l10n_do_ecf_rcv_enabled:
                    # R53.3: the reception URL when reception is on.
                    banner = (
                        f"{banner} {company._l10n_do_ecf_public_url()}"
                        f"{INBOUND_PATH_RECEPTION}"
                    )
            if record.l10n_do_ecf_imp_channel == "email" and (
                not move._l10n_do_ecf_imp_known_sender(record)
            ):
                warning = self.env._(
                    "The sender %(sender)s is not a known address of this supplier.",
                    sender=record.l10n_do_ecf_imp_sender,
                )
            move.l10n_do_ecf_imp_banner = banner
            move.l10n_do_ecf_imp_sender_warning = warning

    def _l10n_do_ecf_imp_known_sender(self, record):
        """R44: an e-mail of the matched supplier or one of its contacts, or the
        document's CorreoEmisor."""
        self.ensure_one()
        sender = (record.l10n_do_ecf_imp_sender or "").strip().lower()
        if not sender:
            return True
        addresses = getaddresses([sender])
        sender = (addresses[0][1] if addresses else sender).lower()
        partner = self.partner_id.commercial_partner_id
        known = {
            (email or "").strip().lower()
            for email in (partner | partner.child_ids).mapped("email")
        }
        try:
            root = record._xml_root()
        except Exception:  # pylint: disable=broad-except
            # An unreadable stored file only means CorreoEmisor is unknown.
            root = None
        if root is not None:
            known.add(text(root, "Encabezado/Emisor/CorreoEmisor").lower())
        return sender in known

    # ------------------------------------------------------------------
    # R21, R32: bills entered by hand
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_ecf_imp_manual_bills(self, company, rnc, number, states=None):
        """Vendor documents of the company, not linked to a received e-CF, whose
        commercial partner's vat digits are `rnc` and whose fiscal number (606
        R14, normalised as 606 R15), or ref when it is empty, is `number`."""
        number = "".join((number or "").split()).replace("-", "").upper()
        if not number:
            return self.browse()
        self.env.flush_all()
        self.env.cr.execute(
            SQL(
                """
                SELECT m.id FROM account_move m
                  JOIN res_partner p ON p.id = m.commercial_partner_id
                 WHERE m.company_id = %(company)s
                   AND m.move_type IN %(types)s
                   AND m.state IN %(states)s
                   AND m.l10n_do_ecf_rcv_received_id IS NULL
                   AND regexp_replace(coalesce(p.vat, ''), '[^0-9]', '', 'g')
                       = %(rnc)s
                   AND CASE WHEN coalesce(m.l10n_do_dgii_fiscal_number, '') != ''
                       THEN upper(regexp_replace(m.l10n_do_dgii_fiscal_number,
                                                 '[[:space:]-]', '', 'g'))
                       ELSE upper(regexp_replace(coalesce(m.ref, ''),
                                                 '[[:space:]-]', '', 'g'))
                       END = %(number)s
                 ORDER BY m.id
                """,
                company=company.id,
                types=PURCHASE_TYPES,
                states=tuple(states or ("draft", "posted")),
                rnc=rnc,
                number=number,
            )
        )
        return self.sudo().browse([row[0] for row in self.env.cr.fetchall()])

    # ------------------------------------------------------------------
    # R16: auto-posting
    # ------------------------------------------------------------------

    def _autopost_bill(self):
        # EXTENDS account (R16): never for a bill of a received e-CF.
        self.ensure_one()
        if not self.l10n_do_ecf_rcv_received_id:
            return super()._autopost_bill()
        if (
            self.company_id.autopost_bills
            and self.partner_id
            and self.is_purchase_document(include_receipts=True)
            and self.partner_id.autopost_bills == "always"
        ):
            self.sudo()._message_log(
                body=self.env._(
                    "Automatic posting was skipped: a bill from an e-CF is posted "
                    "only after review and DGII's acceptance."
                )
            )
        return None

    # ------------------------------------------------------------------
    # R10: file type, unwrapping, decoder
    # ------------------------------------------------------------------

    def _l10n_do_ecf_imp_company(self):
        if self:
            return self[:1].company_id
        journal = self.env["account.journal"].browse(
            self.env.context.get("default_journal_id")
        )
        return journal.exists().company_id or self.env.company

    @api.model
    def _get_xml_tree(self, file_data):
        # EXTENDS account (R40, R41): Community's parse is only used to
        # recognise files; a file over 10 MiB or with a DOCTYPE is not given to
        # it at all.
        if self._l10n_do_ecf_imp_company()._l10n_do_ecf_imp_active():
            raw = file_data.get("raw") or b""
            if len(raw) > MAX_XML_BYTES or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
                return None
        return super()._get_xml_tree(file_data)

    @api.model
    def _get_import_file_type(self, file_data):
        # EXTENDS account (R10.1)
        tree = file_data.get("xml_tree")
        if tree is not None and tree.tag == "ECF":
            return FILE_TYPE
        return super()._get_import_file_type(file_data)

    @api.model
    def _unwrap_attachment(self, file_data, recurse=True):
        # EXTENDS account (R10.1): the XML and PDF members of a ZIP, read under
        # R42 (only reached for files posted on an existing bill; uploads and
        # e-mails take ZIPs out before Community sees them).
        raw = file_data.get("raw") or b""
        if not files.is_zip(raw) or not (
            self._l10n_do_ecf_imp_company()._l10n_do_ecf_imp_active()
        ):
            return super()._unwrap_attachment(file_data, recurse)
        _reason, members = files.read_zip(raw)
        embedded = []
        for member in members:
            if not member.get("raw"):
                continue
            data = {
                "name": member["name"],
                "raw": member["raw"],
                "mimetype": "application/pdf"
                if member["name"].lower().endswith(".pdf")
                else "application/xml",
                "attachment": None,
                "origin_attachment": file_data["origin_attachment"],
                "origin_import_file_type": file_data["origin_import_file_type"],
            }
            data["xml_tree"] = self._get_xml_tree(data)
            data["import_file_type"] = self._get_import_file_type(data)
            embedded.append(data)
        if embedded and recurse:
            embedded.extend(self._unwrap_attachments(embedded))
        return embedded

    def _get_edi_decoder(self, file_data, new=False):
        # EXTENDS account (R10.3): priority 30, above UBL/CII (20).
        if (
            file_data.get("import_file_type") == FILE_TYPE
            and self.move_type in PURCHASE_TYPES
            and self.company_id._l10n_do_ecf_imp_active()
        ):
            return {"priority": 30, "decoder": self._l10n_do_ecf_imp_decode}
        return super()._get_edi_decoder(file_data, new)

    def _l10n_do_ecf_imp_decode(self, invoice, file_data, new=False):
        """R15: an e-CF posted on an existing bill. Returns Community's reason
        when the bill has lines, the refusal's Spanish message, or None."""
        if invoice.invoice_line_ids:
            return invoice._reason_cannot_decode_has_invoice_lines()
        if invoice.state != "draft":
            return self.env._("The bill is not a draft.")
        importer = Importer(
            self.env(su=True),
            invoice.company_id,
            invoice.journal_id,
            "chatter",
            user=self.env.user,
        )
        item = Item(file_data.get("raw") or b"", file_data.get("name") or "")
        importer.check(item)
        if item.state == "checked":
            item.target = invoice
            importer.finish(item, Run(inline=True))
        if item.state == "imported":
            return None
        if item.state == "failed":
            return texts.reason_text(self.env, "failed")
        return texts.reason_text(self.env, item.reason or item.state, item.params)

    # ------------------------------------------------------------------
    # R6, R10.2: uploads
    # ------------------------------------------------------------------

    @api.model
    def _create_records_from_attachments(self, attachments, grouping_method=None):
        # EXTENDS account (R6, R10.2): e-CF files and their PDFs leave before
        # Community groups the files; the others go on unchanged.
        holder = self.env.context.get("l10n_do_ecf_imp_holder")
        journal = (
            self.env["account.journal"]
            .browse(self.env.context.get("default_journal_id"))
            .exists()
        )
        if (
            holder is None
            or not journal
            or journal.type != "purchase"
            or not journal.company_id._l10n_do_ecf_imp_active()
        ):
            return super()._create_records_from_attachments(
                attachments, grouping_method
            )
        Batch = self.env["l10n_do_ecf.import.batch"]
        Batch._l10n_do_ecf_imp_check_upload(journal)
        batch, community = Batch._l10n_do_ecf_imp_create(journal, "upload", attachments)
        if not batch:
            return super()._create_records_from_attachments(
                attachments, grouping_method
            )
        records = self.browse()
        if community:
            records = super()._create_records_from_attachments(
                community, grouping_method
            )
            batch._l10n_do_ecf_imp_after_community()
        batch._l10n_do_ecf_imp_run_upload()
        holder["batch"] = batch
        return records

    # ------------------------------------------------------------------
    # R7, R14: e-mails to a purchase journal's alias
    # ------------------------------------------------------------------

    def _message_post_after_hook(self, new_message, message_values):
        # EXTENDS account (R7, R10.2, R14.1)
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
            or not journal.company_id._l10n_do_ecf_imp_active()
        ):
            return super()._message_post_after_hook(new_message, message_values)
        sender = new_message.email_from or ""
        batch, community = self.env["l10n_do_ecf.import.batch"]._l10n_do_ecf_imp_create(
            journal,
            "email",
            attachments,
            sender=sender,
            subject=new_message.subject or "",
            message_ref=new_message.message_id or "",
            email_move=self,
        )
        if not batch:
            return super()._message_post_after_hook(new_message, message_values)
        ours = attachments - community
        new_message.sudo().attachment_ids = [fields.Command.set(community.ids)]
        message_values = dict(
            message_values,
            attachment_ids=[fields.Command.link(a.id) for a in community],
        )
        res = super()._message_post_after_hook(new_message, message_values)
        # R14.2: Community handles its files on the e-mail draft as today; the
        # e-mail itself keeps every file.
        valid = community.filtered(
            lambda a: self.with_context(from_email=True)._should_attach_to_record(a)
            or files.looks_like_xml(a.name, a.mimetype, a.raw or b"")
        )
        batch.sudo().community_used = bool(valid)
        new_message.sudo().attachment_ids = [fields.Command.link(a.id) for a in ours]
        batch._l10n_do_ecf_imp_after_community()
        self.env.ref("l10n_do_ecf_receiver_import.ir_cron_import")._trigger()
        return res
