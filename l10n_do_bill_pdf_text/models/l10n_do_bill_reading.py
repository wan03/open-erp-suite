"""Readings: one per file these modules read (spec R6-R16, R39, R68-R71)."""

import hashlib
import logging
import time
import uuid
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.account.models.account_document_import_mixin import (
    extract_pdf_embedded_files,
)

from ..const import (
    ATTENTION_STATES,
    CHANNELS,
    KINDS,
    MAX_NAME,
    MIB,
    MIN_TEXT_CHARS,
    NEEDS_BILL_STATES,
    PARAMS,
    PDF_HEAD,
    PDF_MARK,
    PURGE_DAYS,
    PURGED_STATES,
    REASONS,
    STATES,
)
from ..tools import isolate, normalise, texts

_logger = logging.getLogger(__name__)


def is_pdf(raw):
    """R6.1: %PDF- in the first 1,024 bytes, whatever the name or type."""
    return PDF_MARK in (raw or b"")[:PDF_HEAD]


class L10nDoBillReading(models.Model):
    _name = "l10n_do_bill.reading"
    _description = "Document read for a vendor bill"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(string="File name", readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True
    )
    journal_id = fields.Many2one("account.journal", readonly=True, check_company=True)
    channel = fields.Selection(CHANNELS, required=True, readonly=True)
    entry_ref = fields.Char(string="Entry", readonly=True, index=True)
    user_id = fields.Many2one("res.users", string="Uploaded by", readonly=True)
    sender = fields.Char(string="Sender address", readonly=True)
    subject = fields.Char(readonly=True)
    message_ref = fields.Char(string="Message-Id", readonly=True)
    size = fields.Integer(readonly=True)
    sha256 = fields.Char(string="SHA-256", readonly=True, index=True)
    kind = fields.Selection(KINDS, required=True, readonly=True, default="pdf")
    attachment_id = fields.Many2one(
        "ir.attachment", string="Stored file", readonly=True, ondelete="set null"
    )
    content_purged = fields.Boolean(readonly=True)
    state = fields.Selection(
        STATES, required=True, readonly=True, default="queued", index=True
    )
    reason_code = fields.Selection(REASONS, string="Reason", readonly=True)
    reason_params = fields.Json(readonly=True)
    reason_message = fields.Char(compute="_compute_reason_message")
    # R16: the normalised text, for accountants.
    text = fields.Text(
        string="Text read", readonly=True, groups="account.group_account_user"
    )
    page_count = fields.Integer(string="Pages", readonly=True)
    pages_read = fields.Integer(readonly=True)
    # What the rules found beyond the values (R21.2, R27.2, info codes).
    read_notes = fields.Json(readonly=True)
    bill_id = fields.Many2one(
        "account.move",
        readonly=True,
        index=True,
        ondelete="set null",
        check_company=True,
    )
    # R12.2: the draft the mail gateway made for the e-mail, and its partner
    # at that time (R12.3: "no partner set by a user").
    email_move_id = fields.Many2one(
        "account.move", string="E-mail draft", readonly=True, ondelete="set null"
    )
    email_partner_id = fields.Many2one("res.partner", readonly=True)
    notify_pending = fields.Boolean(readonly=True)
    read_at = fields.Datetime(readonly=True)

    @api.depends("reason_code", "reason_params")
    @api.depends_context("lang")
    def _compute_reason_message(self):
        for reading in self:
            reading.reason_message = (
                texts.check_text(
                    self.env, reading.reason_code, reading.reason_params or {}
                )
                if reading.reason_code
                else False
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name"):
                vals["name"] = normalise.clean_name(vals["name"], MAX_NAME)
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        """R71: readings are kept."""
        raise UserError(self.env._("Read documents are kept and cannot be deleted."))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_bill_param(self, key):
        name, default = PARAMS[key]
        value = self.env["ir.config_parameter"].sudo().get_param(name, default)
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    def _l10n_do_bill_lang(self):
        """The language of the texts written for this reading (chatter notes,
        line labels): the uploader's, else the company's."""
        self.ensure_one()
        return self.user_id.lang or self.company_id.partner_id.lang or "en_US"

    def _l10n_do_bill_env(self):
        """Elevated rights (R70: the caller checked the user's right to create
        a bill in the journal), in the reading's language and company."""
        self.ensure_one()
        return self.env(
            su=True,
            context=dict(
                self.env.context,
                lang=self._l10n_do_bill_lang(),
                allowed_company_ids=self.company_id.ids,
            ),
        )

    # ------------------------------------------------------------------
    # Intake (R6-R9)
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_bill_embedded_xml(self, name, raw):
        """R6.3: Community's unwrapping finds an embedded file whose parsed XML
        is not empty."""
        Move = self.env["account.move"]
        for filename, content in extract_pdf_embedded_files(name, raw):
            tree = Move._get_xml_tree(
                {"name": filename, "raw": content, "mimetype": "application/xml"}
            )
            if tree is not None:
                return True
        return False

    @api.model
    def _l10n_do_bill_import_takes(self, company, channel, attachments):
        """R6.2: the files the e-CF import takes in this entry (e-CF, ZIPs and
        the PDFs paired with an e-CF), when its switch is on."""
        if not company._l10n_do_ecf_imp_active():
            return self.env["ir.attachment"]
        entries, zips = self.env["l10n_do_ecf.import.batch"]._l10n_do_ecf_imp_entries(
            company, channel, attachments
        )
        taken = zips
        for entry in entries:
            attachment = entry.get("attachment")
            if attachment and entry.get("state") != "passed_on":
                taken |= attachment
        return taken

    @api.model
    def _l10n_do_bill_take(self, company, channel, attachments):
        """R6: the files of the entry this module reads."""
        taken = self.env["ir.attachment"]
        if not company._l10n_do_bill_active():
            return taken
        candidates = attachments - self._l10n_do_bill_import_takes(
            company, channel, attachments
        )
        limit = self._l10n_do_bill_param("max_file_mib") * MIB
        for attachment in candidates:
            raw = attachment.raw or b""
            if not is_pdf(raw):
                continue
            # R15: a file over the limit is taken and never opened, not even
            # to look for embedded files.
            if len(raw) <= limit and self._l10n_do_bill_embedded_xml(
                attachment.name or "", raw
            ):
                continue
            taken |= attachment
        return taken

    @api.model
    def _l10n_do_bill_check_upload(self, journal):
        """R70: Community's rule, a user who can create vendor bills in the
        journal's company, checked before anything runs with elevated rights."""
        self.env["account.move"].check_access("create")
        if journal.company_id not in self.env.user.company_ids:
            raise AccessError(
                self.env._("You cannot create bills in %s.", journal.company_id.name)
            )

    @api.model
    def _l10n_do_bill_create_readings(self, journal, channel, attachments, **entry):
        """R8: one reading per taken file, with its stored file."""
        entry_ref = entry.pop("entry_ref", None) or uuid.uuid4().hex
        Attachment = self.env["ir.attachment"].sudo()
        readings = self.browse()
        for attachment in attachments:
            raw = attachment.sudo().raw or b""
            reading = self.sudo().create(
                {
                    "name": attachment.name,
                    "company_id": journal.company_id.id,
                    "journal_id": journal.id,
                    "channel": channel,
                    "entry_ref": entry_ref,
                    "size": len(raw),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "kind": "pdf",
                    "state": "queued",
                    **entry,
                }
            )
            if channel == "upload":
                # The uploaded file becomes the reading's stored file.
                attachment.sudo().write(
                    {"res_model": reading._name, "res_id": reading.id}
                )
                stored = attachment
            else:
                stored = Attachment.create(
                    {
                        "name": reading.name,
                        "raw": raw,
                        "res_model": reading._name,
                        "res_id": reading.id,
                        "company_id": reading.company_id.id,
                    }
                )
            reading.attachment_id = stored
            readings |= reading
        return readings

    def _l10n_do_bill_run_inline(self):
        """R9: the first inline_files readings, in file order, while
        inline_seconds last; the rest stay queued for the scheduled action."""
        files_left = self._l10n_do_bill_param("inline_files")
        deadline = time.monotonic() + self._l10n_do_bill_param("inline_seconds")
        queued = self.browse()
        for reading in self.sorted("id"):
            if files_left <= 0 or time.monotonic() >= deadline:
                queued |= reading
                continue
            reading._l10n_do_bill_process()
            files_left -= 1
        if queued:
            queued.sudo().write({"notify_pending": True})
            self.env.ref("l10n_do_bill_pdf_text.ir_cron_read")._trigger()

    # ------------------------------------------------------------------
    # Reading a file (R14-R16)
    # ------------------------------------------------------------------

    def _l10n_do_bill_process(self):
        """Read one queued reading in its own savepoint (R14): one failure
        never stops the others; an unexpected error makes it failed."""
        self.ensure_one()
        if self.state != "queued":
            return
        try:
            with self.env.cr.savepoint():
                self._l10n_do_bill_read()
        except Exception:
            _logger.exception("Reading %s failed", self.id)
            self._l10n_do_bill_fail("unreadable_file")
        self._l10n_do_bill_after_process()

    def _l10n_do_bill_fail(self, reason, **params):
        """R10 failed: an empty draft with the file attached."""
        self.ensure_one()
        self.sudo().write(
            {
                "state": "failed",
                "reason_code": reason,
                "reason_params": params,
                "read_at": fields.Datetime.now(),
            }
        )
        self._l10n_do_bill_plain_bill()

    def _l10n_do_bill_nothing_read(self, info):
        """R10 nothing_read: an empty draft with the file attached; a hand-typed
        bill."""
        self.ensure_one()
        notes = dict(self.read_notes or {})
        notes["info"] = [*notes.get("info", []), [info, {}]]
        self.sudo().write(
            {
                "state": "nothing_read",
                "read_notes": notes,
                "read_at": fields.Datetime.now(),
            }
        )
        self._l10n_do_bill_plain_bill()

    def _l10n_do_bill_read(self):
        """R14-R16, then the values (section D and E) and the bill (G)."""
        self.ensure_one()
        raw = self.sudo().attachment_id.raw or b""
        limit = self._l10n_do_bill_param("max_file_mib")
        if len(raw) > limit * MIB:
            self._l10n_do_bill_fail("too_large", limit=limit * MIB)
            return
        max_pages = self._l10n_do_bill_param("max_pages")
        max_chars = self._l10n_do_bill_param("max_text_chars")
        answer = self._l10n_do_bill_run_child(raw, max_pages, max_chars)
        if answer.get("error"):
            self._l10n_do_bill_fail(answer["error"])
            return
        if answer.get("encrypted"):
            self._l10n_do_bill_nothing_read("encrypted")
            return
        pages = answer["pages"]
        info = []
        if answer["page_count"] > max_pages:
            info.append(["pages_cut", {"pages": max_pages}])
        if answer.get("text_cut"):
            info.append(["text_cut", {"chars": max_chars}])
        self.sudo().write(
            {
                "page_count": answer["page_count"],
                "pages_read": len(pages),
                "text": "\n\n".join("\n".join(lines) for lines in pages),
                "read_notes": {"info": info},
            }
        )
        if normalise.meaningful_chars(pages) < MIN_TEXT_CHARS:
            self._l10n_do_bill_nothing_read("no_text")
            return
        self._l10n_do_bill_after_text(pages)

    def _l10n_do_bill_run_child(self, raw, max_pages, max_chars):
        """R14: the child process with the company's limits."""
        return isolate.run(
            raw,
            self._l10n_do_bill_param("child_cpu_seconds"),
            self._l10n_do_bill_param("child_memory_mib"),
            max_pages,
            max_chars,
        )

    def _l10n_do_bill_after_text(self, pages):
        """What follows the text layer: the values and the draft bill."""
        self.ensure_one()
        self._l10n_do_bill_build_read_bill()

    def _l10n_do_bill_after_process(self):
        """R9: the uploader's notification when the upload's last queued
        reading ends."""
        self.ensure_one()
        if not self.notify_pending:
            return
        entry = self.search(
            [
                ("entry_ref", "=", self.entry_ref),
                ("company_id", "=", self.company_id.id),
            ]
        )
        if entry.filtered(lambda r: r.state == "queued"):
            return
        entry.sudo().write({"notify_pending": False})
        entry._l10n_do_bill_notify_done()

    def _l10n_do_bill_notify_done(self):
        """R9: readings_done in the uploader's inbox."""
        user = self[:1].user_id
        if not user:
            return
        env = self.with_context(lang=user.lang or "en_US").env
        states = self.mapped("state")
        body = env._(
            "Reading of %(count)s files finished: %(review)s to review, "
            "%(attached)s attached, %(refused)s refused.",
            count=len(self),
            review=states.count("to_review"),
            attached=states.count("attached"),
            refused=states.count("refused"),
        )
        self[:1].sudo().message_notify(
            partner_ids=user.partner_id.ids, body=body, subject=self[:1].name
        )

    # ------------------------------------------------------------------
    # The bill (R12.2, R12.4, R39)
    # ------------------------------------------------------------------

    def _l10n_do_bill_journal(self):
        """R39: the entry's journal when it is a purchase journal of the entry
        company, else the company's first purchase journal."""
        self.ensure_one()
        journal = self.journal_id
        if journal.type == "purchase" and journal.company_id == self.company_id:
            return journal
        return (
            self.env["account.journal"]
            .sudo()
            .search(
                [("company_id", "=", self.company_id.id), ("type", "=", "purchase")],
                limit=1,
            )
        )

    def _l10n_do_bill_email_target(self):
        """R12.2: the e-mail draft, while it is still a draft without invoice
        lines in the alias's journal and no earlier reading of the e-mail
        built into it."""
        self.ensure_one()
        move = self.email_move_id.exists()
        if (
            self.channel != "email"
            or not move
            or move.state != "draft"
            or move.invoice_line_ids
            or move.journal_id != self.journal_id
        ):
            return self.env["account.move"]
        used = self.search_count(
            [("id", "!=", self.id), ("bill_id", "=", move.id)], limit=1
        )
        return self.env["account.move"] if used else move

    def _l10n_do_bill_target(self):
        """The bill a reading builds into: the chatter's bill, the e-mail draft,
        or a new draft."""
        self.ensure_one()
        env = self._l10n_do_bill_env()
        if self.bill_id:
            return self.bill_id.with_env(env)
        target = self._l10n_do_bill_email_target()
        if target:
            return target.with_env(env)
        journal = self._l10n_do_bill_journal()
        move = (
            env["account.move"]
            .with_context(
                default_move_type="in_invoice",
                l10n_do_bill_building=True,
                skip_is_manually_modified=True,
            )
            .create({"move_type": "in_invoice", "journal_id": journal.id})
        )
        if self.channel == "email" and self.email_move_id.exists():
            # R12.2: later readings of the e-mail link the e-mail draft.
            move._message_log(
                body=Markup(env._("From the same e-mail as %(bill)s."))
                % {"bill": self.email_move_id._get_html_link()}
            )
        return move

    def _l10n_do_bill_attach(self, move):
        """R39: the file on the bill, as its main attachment (the side preview
        shows it). An attachment with the same bytes already on the bill (the
        e-mail's, the chatter's) is used as it is."""
        self.ensure_one()
        Attachment = self.env["ir.attachment"].sudo()
        existing = Attachment.search(
            [
                ("res_model", "=", "account.move"),
                ("res_id", "=", move.id),
                ("res_field", "=", False),
            ]
        )
        same = existing.filtered(
            lambda a: hashlib.sha256(a.raw or b"").hexdigest() == self.sha256
        )[:1]
        if not same:
            same = Attachment.create(
                {
                    "name": self.name,
                    "raw": self.attachment_id.raw or b"",
                    "mimetype": "application/pdf",
                    "res_model": "account.move",
                    "res_id": move.id,
                    "company_id": move.company_id.id,
                }
            )
        move.sudo().message_main_attachment_id = same
        return same

    def _l10n_do_bill_plain_bill(self):
        """R10 nothing_read and failed: an empty draft with the file attached,
        as Community does today (a hand-typed bill)."""
        self.ensure_one()
        move = self._l10n_do_bill_target()
        self._l10n_do_bill_attach(move)
        self.sudo().bill_id = move
        return move

    def _l10n_do_bill_build_read_bill(self):
        """R39: the read bill, its file and the chatter note; R13."""
        self.ensure_one()
        move = self._l10n_do_bill_target()
        self.sudo().write(
            {"bill_id": move.id, "state": "to_review", "read_at": fields.Datetime.now()}
        )
        move.with_context(l10n_do_bill_building=True).write(
            {"l10n_do_bill_reading_id": self.id, "auto_post": "no"}
        )
        self._l10n_do_bill_attach(move)
        move._message_log(body=self._l10n_do_bill_note(move.env))
        move._l10n_do_bill_autopost_skipped()
        return move

    def _l10n_do_bill_note(self, env):
        """R39: read_upload, read_email or read_chatter. File name, sender and
        subject come from strangers: Markup's formatting escapes them (R68)."""
        self.ensure_one()
        if self.channel == "email":
            return Markup(
                env._(
                    "Read from %(file)s, received by e-mail from %(sender)s "
                    '("%(subject)s"). The values are suggestions until a person '
                    "confirms them."
                )
            ) % {
                "file": self.name,
                "sender": self.sender or "",
                "subject": self.subject or "",
            }
        if self.channel == "chatter":
            return Markup(
                env._(
                    "Read from %(file)s, posted by %(user)s. The values are "
                    "suggestions until a person confirms them."
                )
            ) % {"file": self.name, "user": self.user_id.name or ""}
        return Markup(
            env._(
                "Read from %(file)s, uploaded by %(user)s. The values are "
                "suggestions until a person confirms them."
            )
        ) % {"file": self.name, "user": self.user_id.name or ""}

    def _l10n_do_bill_setting_chosen(self, keys):
        """R50.4: a legal setting was chosen (section J)."""
        return

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_read_again(self):
        """R10 failed, R29: read the stored file again, into the same bill while
        it is a draft."""
        for reading in self:
            if reading.state not in ("failed", "nothing_read", "to_review"):
                continue
            if not reading.attachment_id:
                raise UserError(
                    self.env._("The file of %s is no longer kept.", reading.name)
                )
            if reading.bill_id and reading.bill_id.state != "draft":
                raise UserError(
                    self.env._("The bill of %s is no longer a draft.", reading.name)
                )
            reading.sudo().write(
                {"state": "queued", "reason_code": False, "reason_params": False}
            )
            reading._l10n_do_bill_reset()
            reading._l10n_do_bill_process()
        return True

    def _l10n_do_bill_reset(self):
        """What a new reading of the same file replaces."""
        return

    def action_open_bill(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.bill_id.id,
            "view_mode": "form",
            "views": [[False, "form"]],
        }

    @api.model
    def _l10n_do_bill_action_entry(self, entry_ref):
        """R12.1: the list of an entry's readings."""
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_do_bill_pdf_text.action_l10n_do_bill_reading"
        )
        action["domain"] = [("entry_ref", "=", entry_ref)]
        action["context"] = {}
        return action

    # ------------------------------------------------------------------
    # Scheduled action (R9, R12.3, R71)
    # ------------------------------------------------------------------

    @api.model
    def _cron_process(self):
        """Queued readings one per transaction, then the e-mails whose readings
        are done (R12.3), then the 90-day purge (R71)."""
        queued = self.sudo().search([("state", "=", "queued")], order="id")
        for reading in queued:
            if reading.state != "queued":
                continue
            reading._l10n_do_bill_process()
            if self.env.context.get("ir_cron_progress_id"):
                # One reading per transaction when run by the scheduler.
                self.env["ir.cron"]._commit_progress(1)
        self._l10n_do_bill_finish_emails()
        self._l10n_do_bill_purge()

    @api.model
    def _l10n_do_bill_finish_emails(self):
        """R12.3: an e-mail none of whose readings needed a new bill, and whose
        draft is still empty: the e-mail's message and attachments move to the
        first reading and the e-mail draft is deleted."""
        readings = self.sudo().search(
            [("channel", "=", "email"), ("email_move_id", "!=", False)]
        )
        for entry_ref in set(readings.mapped("entry_ref")):
            entry = readings.filtered(lambda r, ref=entry_ref: r.entry_ref == ref)
            if entry.filtered(lambda r: r.state == "queued"):
                continue
            draft = entry.email_move_id[:1]
            needs_bill = entry.filtered(
                lambda r, move=draft: r.state in NEEDS_BILL_STATES or r.bill_id == move
            )
            first = entry.sorted("id")[:1]
            if (
                not needs_bill
                and draft.state == "draft"
                and not draft.invoice_line_ids
                and draft.partner_id == first.email_partner_id
                and not draft.l10n_do_ecf_rcv_received_id
                and not self.env["l10n_do_ecf.import.batch"]
                .sudo()
                .search_count([("email_move_id", "=", draft.id)], limit=1)
            ):
                messages = (
                    self.env["mail.message"]
                    .sudo()
                    .search(
                        [
                            ("model", "=", "account.move"),
                            ("res_id", "=", draft.id),
                            ("message_type", "=", "email"),
                        ]
                    )
                )
                messages.write({"model": self._name, "res_id": first.id})
                self.env["ir.attachment"].sudo().search(
                    [("res_model", "=", "account.move"), ("res_id", "=", draft.id)]
                ).write({"res_model": self._name, "res_id": first.id})
                entry.write({"email_move_id": False})
                draft.with_context(l10n_do_bill_building=True).unlink()
            else:
                entry.write({"email_move_id": False})

    @api.model
    def _l10n_do_bill_purge(self):
        """R71: the stored file and the text of refused, repeated, discarded
        and failed readings go 90 days after the reading; name, size, sha256,
        values, checks and history stay."""
        limit = fields.Datetime.now() - timedelta(days=PURGE_DAYS)
        readings = self.sudo().search(
            [
                ("state", "in", PURGED_STATES),
                ("content_purged", "=", False),
                ("create_date", "<", limit),
            ]
        )
        for reading in readings:
            attachment = reading.attachment_id
            reading.write(
                {"attachment_id": False, "text": False, "content_purged": True}
            )
            if attachment.res_model == self._name:
                attachment.unlink()

    @api.model
    def _l10n_do_bill_entry_result(self, readings, action):
        """R12.1: Community's answer (the bills, with the read ones) when no
        reading of the entry is queued, refused or failed; otherwise the
        list of the entry's readings."""
        if not readings:
            return action
        if readings.filtered(lambda r: r.state in ATTENTION_STATES):
            return self._l10n_do_bill_action_entry(readings[:1].entry_ref)
        if action.get("res_model") not in (None, "account.move"):
            # The import's batch needs attention: it is shown first.
            return action
        community = self.env["account.move"].browse(
            [
                move_id
                for term in action.get("domain") or []
                if isinstance(term, (list, tuple)) and term[0] == "id"
                for move_id in term[2]
            ]
        )
        invoices = community | readings.bill_id
        action = dict(action, domain=[("id", "in", invoices.ids)])
        action.pop("res_id", None)
        if len(invoices) == 1:
            action.update(views=[[False, "form"]], view_mode="form", res_id=invoices.id)
        else:
            action.update(
                views=[[False, "list"], [False, "kanban"], [False, "form"]],
                view_mode="list, kanban, form",
            )
        return action
