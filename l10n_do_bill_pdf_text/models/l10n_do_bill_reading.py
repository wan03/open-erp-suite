"""Readings: one per file these modules read (spec R6-R16, R39, R68-R71)."""

import hashlib
import logging
import time
import uuid
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from odoo.addons.account.models.account_document_import_mixin import (
    extract_pdf_embedded_files,
)

from ..const import (
    ATTENTION_STATES,
    CHANNELS,
    FIXED_KEYS_AFTER,
    FIXED_KEYS_BEFORE,
    KEY_TYPES,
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
    SOURCES,
    STATES,
)
from ..tools import isolate, layouts, normalise, textrules, texts, values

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
    value_ids = fields.One2many(
        "l10n_do_bill.reading.value", "reading_id", string="Values", readonly=True
    )
    check_ids = fields.One2many(
        "l10n_do_bill.reading.check", "reading_id", string="Checks", readonly=True
    )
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
            kind = self._l10n_do_bill_file_kind(company, raw)
            if not kind:
                continue
            # R15: a file over the limit is taken and never opened, not even
            # to look for embedded files.
            if (
                kind == "pdf"
                and len(raw) <= limit
                and self._l10n_do_bill_embedded_xml(attachment.name or "", raw)
            ):
                continue
            taken |= attachment
        return taken

    @api.model
    def _l10n_do_bill_file_kind(self, company, raw):
        """R6: `pdf` for a file this module reads, else None. The QR module
        adds `image` (R6.4)."""
        return "pdf" if is_pdf(raw) else None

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
                    "kind": self._l10n_do_bill_file_kind(journal.company_id, raw)
                    or "pdf",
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
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            # R57: another transaction handled the same key or file; Odoo
            # retries the whole transaction with a fresh snapshot.
            raise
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
        if self._l10n_do_bill_same_file():
            return
        raw = self.sudo().attachment_id.raw or b""
        limit = self._l10n_do_bill_param("max_file_mib")
        if len(raw) > limit * MIB:
            self._l10n_do_bill_fail("too_large", limit=limit * MIB)
            return
        max_pages = self._l10n_do_bill_param("max_pages")
        max_chars = self._l10n_do_bill_param("max_text_chars")
        answer = self._l10n_do_bill_run_child(raw, max_pages, max_chars)
        if answer.get("error"):
            self._l10n_do_bill_fail(
                answer["error"], **self._l10n_do_bill_fail_params(answer)
            )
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
        notes = self._l10n_do_bill_answer_notes(answer)
        notes["info"] = info + notes.get("info", [])
        self.sudo().write(
            {
                "page_count": answer["page_count"],
                "pages_read": len(pages),
                "text": "\n\n".join("\n".join(lines) for lines in pages),
                "read_notes": notes,
            }
        )
        if (
            normalise.meaningful_chars(pages) < MIN_TEXT_CHARS
            and not self._l10n_do_bill_has_other_values()
        ):
            self._l10n_do_bill_nothing_read("no_text")
            return
        self._l10n_do_bill_after_text(pages)

    def _l10n_do_bill_fail_params(self, answer):
        """The parameters of a failure the child reported (R15)."""
        return {}

    def _l10n_do_bill_answer_notes(self, answer):
        """What the reading keeps of the child's answer besides the text, as
        `read_notes` (the QR module adds its codes, R31)."""
        return {}

    def _l10n_do_bill_has_other_values(self):
        """R16, R35: a file without a text layer is still read when another
        source gives values (the QR module: a recognised QR code)."""
        return False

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
        self._l10n_do_bill_store_values(pages)
        reason = self._l10n_do_bill_refusal()
        if reason:
            self._l10n_do_bill_refuse(reason)
            self._l10n_do_bill_sync_checks()
            return
        # R56: the document may already be booked or received.
        if not self._l10n_do_bill_place():
            return
        self._l10n_do_bill_build_read_bill()

    # ------------------------------------------------------------------
    # Values (R17-R29)
    # ------------------------------------------------------------------

    def _l10n_do_bill_pages(self):
        """The normalised pages kept on the reading (R16)."""
        self.ensure_one()
        if not self.text:
            return []
        return [page.split("\n") for page in self.text.split("\n\n")]

    def _l10n_do_bill_keys(self):
        """R18: the closed list, with a taxable and an ITBIS key per rate of
        R43.1."""
        self.ensure_one()
        keys = list(FIXED_KEYS_BEFORE)
        for rate in sorted(self.company_id._l10n_do_bill_rates(), reverse=True):
            keys += [f"taxable_{rate}", f"itbis_{rate}"]
        return keys + list(FIXED_KEYS_AFTER)

    def _l10n_do_bill_layout_values(self, layout, pages):
        """R29: the layout's values, and its rules that failed."""
        self.ensure_one()
        rules = layout._l10n_do_bill_rules()
        kinds = {rule["key"]: values.key_type(rule["key"], KEY_TYPES) for rule in rules}
        found, errors = layouts.apply_rules(rules, pages, kinds)

        def layout_value(key, value, confidence):
            return {
                "key": key,
                "value": value,
                "source": "layout",
                "confidence": confidence,
                "detail_code": "layout",
                "detail_params": {"layout": layout.name, "key": key},
            }

        result = {
            key: layout_value(key, value, confidence)
            for key, (value, confidence, _line) in found.items()
        }
        rnc = layout._l10n_do_bill_rnc()
        if rnc:
            result["supplier_rnc"] = layout_value("supplier_rnc", rnc, "high")
        if layout.purchase_kind and "purchase_kind" not in result:
            result["purchase_kind"] = layout_value(
                "purchase_kind", layout.purchase_kind, "high"
            )
        failures = [
            {"key": key, "layout": layout.name, "captured": captured, "error": error}
            for key, captured, error in errors
        ]
        return result, failures

    def _l10n_do_bill_default_values(self):
        """R24, R41: DOP and the company's default kind of purchase."""
        self.ensure_one()

        def default(key, value):
            return {
                "key": key,
                "value": value,
                "source": "default",
                "confidence": "low",
                "detail_code": "default",
                "detail_params": {},
            }

        return {
            "currency": default("currency", "DOP"),
            "purchase_kind": default(
                "purchase_kind",
                self.company_id.l10n_do_bill_purchase_kind or "services",
            ),
        }

    def _l10n_do_bill_candidates(self, pages):
        """R17: the candidates of each source, by key, and the notes of the
        rules."""
        self.ensure_one()
        company = self.company_id
        rates = company._l10n_do_bill_rates()
        result = textrules.read_text(pages, company._l10n_do_bill_rnc(), list(rates))
        by_source = {"text": {item["key"]: item for item in result["values"]}}
        notes = {
            "labelled_rncs": result["labelled_rncs"],
            "several_fiscal_numbers": result["several_fiscal_numbers"],
        }
        supplier_rnc = by_source["text"].get("supplier_rnc", {}).get("value")
        layout = self.env["l10n_do_bill.layout"]._l10n_do_bill_find(
            company, supplier_rnc, pages
        )
        if layout:
            by_source["layout"], notes["layout_failed"] = (
                self._l10n_do_bill_layout_values(layout, pages)
            )
            notes["layout_id"] = layout.id
        by_source["default"] = self._l10n_do_bill_default_values()
        return by_source, notes

    @api.model
    def _l10n_do_bill_merge(self, by_source, rates):
        """R17, R27: the current value of each key is the first source's; the
        others are alternatives. Computed amounts only fill gaps."""
        order = [code for code, _label in SOURCES]
        current = {}
        alternatives = {}
        for source in order:
            for key, item in (by_source.get(source) or {}).items():
                if key in current:
                    if not key.endswith("_any"):
                        alternatives.setdefault(key, []).append(item)
                else:
                    current[key] = item
        computed, notes = textrules.compute_amounts(current, rates)
        for key, item in current.items():
            if not key.endswith("_any"):
                computed[key] = item
        computed = {
            key: item for key, item in computed.items() if not key.endswith("_any")
        }
        return computed, alternatives, notes

    def _l10n_do_bill_store_values(self, pages):
        """R17-R29: the values and the checks the rules give."""
        self.ensure_one()
        by_source, notes = self._l10n_do_bill_candidates(pages)
        rates = list(self.company_id._l10n_do_bill_rates())
        current, alternatives, computed_notes = self._l10n_do_bill_merge(
            by_source, rates
        )
        rows = []
        # Answer to #318 question 6: "Read again" keeps every value a person
        # edited or confirmed, and shows the newly read value beside it.
        kept = {record.key: record for record in self.sudo().value_ids}
        for sequence, key in enumerate(self._l10n_do_bill_keys(), start=1):
            item = current.get(key) or {}
            found = [
                {
                    "value": other["value"],
                    "source": other["source"],
                    "confidence": other["confidence"],
                    "detail_code": other.get("detail_code"),
                    "detail_params": other.get("detail_params"),
                }
                for other in ([item] if item.get("value") else [])
                + alternatives.get(key, [])
            ]
            if key in kept:
                record = kept[key]
                earlier = [
                    other for other in record.alternatives or [] if other not in found
                ]
                record.write({"alternatives": found + earlier or False})
                continue
            rows.append(
                {
                    "reading_id": self.id,
                    "sequence": sequence,
                    "key": key,
                    "value": item.get("value") or False,
                    "source": item.get("source") or False,
                    "confidence": item.get("confidence") or False,
                    "detail_code": item.get("detail_code") or False,
                    "detail_params": item.get("detail_params") or False,
                    "alternatives": (found[1:] if item.get("value") else found)
                    or False,
                }
            )
        Value = self.env["l10n_do_bill.reading.value"].sudo()
        Value.create(rows)
        self.sudo().write(
            {
                "read_notes": dict(
                    self.read_notes or {},
                    labelled_rncs=notes.get("labelled_rncs") or [],
                    layout_id=notes.get("layout_id") or False,
                    several_fiscal_numbers=notes.get("several_fiscal_numbers") or [],
                    layout_failed=notes.get("layout_failed") or [],
                    itbis_rate_unknown=computed_notes.get("itbis_rate_unknown")
                    or False,
                )
            }
        )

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

    def _l10n_do_bill_attach(self, move, main=True):
        """R39: the file on the bill, as its main attachment (the side preview
        shows it). An attachment with the same bytes already on the bill (the
        e-mail's, the chatter's) is used as it is. With `main` False (R56),
        the bill's main attachment stays."""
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
                    # R35: a photo is attached like a PDF, with its own type.
                    "mimetype": self.attachment_id.mimetype or "application/pdf",
                    "res_model": "account.move",
                    "res_id": move.id,
                    "company_id": move.company_id.id,
                }
            )
        if main:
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
        self._l10n_do_bill_fill_bill(move)
        move._message_log(body=self._l10n_do_bill_note(move.env))
        move._l10n_do_bill_autopost_skipped()
        self._l10n_do_bill_sync_checks()
        others = self._l10n_do_bill_possible_duplicates()
        if others:
            # R60: listed, never attached automatically.
            self._l10n_do_bill_add_check(
                "possible_duplicate",
                "warning",
                {"number": self._l10n_do_bill_fiscal(), "bill_ids": others.ids},
            )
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
        """What a new reading of the same file replaces: the values no person
        edited or confirmed (answer to #318 question 6), and the checks found
        on it."""
        self.sudo().value_ids.filtered(
            lambda value: value.state not in ("confirmed", "edited")
        ).unlink()
        self.sudo().check_ids.unlink()
        self.sudo().write(
            {
                "acknowledged_by_id": False,
                "acknowledged_at": False,
                "acknowledged_codes": False,
            }
        )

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
        # R56: the bills the files were attached to, and the earlier
        # reading's bill of a repeated file.
        invoices = (
            community
            | readings.bill_id
            | readings.filtered(lambda r: r.state == "attached").existing_bill_ids
            | readings.filtered(lambda r: r.state == "repeated").earlier_bill_id
        )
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
