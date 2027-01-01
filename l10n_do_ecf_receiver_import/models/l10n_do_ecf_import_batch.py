"""Import batches: one per entry (an upload or an e-mail), spec R6-R14, R30,
R41-R43, R47, R48, R51."""

import logging
from datetime import datetime, time, timedelta, timezone

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.account.models.account_document_import_mixin import (
    extract_pdf_embedded_files,
)
from odoo.addons.l10n_do_ecf.models.account_move import DO_TZ

from ..const import (
    BATCH_CHANNELS,
    INLINE_FILES_DEFAULT,
    INLINE_SECONDS_DEFAULT,
    MAX_LINES,
    PARAM_INLINE_FILES,
    PARAM_INLINE_SECONDS,
    PURGE_DAYS,
    PURGED_STATES,
)
from ..tools import files, texts
from .importer import Importer, Run

_logger = logging.getLogger(__name__)


class Slots:
    """R41, R43: the lines an entry may still give, and the files the
    company may still take from e-mails today."""

    def __init__(self, daily_left=None, limit=0):
        self.lines = 0
        self.daily_left = daily_left
        self.limit = limit

    def admit(self, counts_daily):
        """None when the file may be read, else the reason it is not read."""
        if self.lines >= MAX_LINES:
            self.lines += 1
            return "batch_limit"
        self.lines += 1
        if counts_daily and self.daily_left is not None:
            if self.daily_left <= 0:
                return "daily_limit"
            self.daily_left -= 1
        return None

    def refusal(self, reason):
        params = {"limit": self.limit} if reason == "daily_limit" else {}
        return {"state": "refused", "reason": reason, "params": params}


class L10nDoEcfImportBatch(models.Model):
    _name = "l10n_do_ecf.import.batch"
    _description = "e-CF import"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(readonly=True, copy=False)
    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, index=True
    )
    channel = fields.Selection(BATCH_CHANNELS, required=True, readonly=True)
    journal_id = fields.Many2one("account.journal", readonly=True)
    user_id = fields.Many2one("res.users", string="Uploaded by", readonly=True)
    sender = fields.Char(string="Sender address", readonly=True)
    subject = fields.Char(readonly=True)
    message_ref = fields.Char(string="Message-Id", readonly=True)
    line_ids = fields.One2many("l10n_do_ecf.import.line", "batch_id", readonly=True)
    # R14: the draft Community's mail gateway made for the e-mail.
    email_move_id = fields.Many2one(
        "account.move", string="E-mail draft", readonly=True, ondelete="set null"
    )
    email_partner_id = fields.Many2one("res.partner", readonly=True)
    community_used = fields.Boolean(
        readonly=True, help="Some files of the e-mail went to the standard import."
    )
    finished = fields.Boolean(readonly=True, index=True)
    notify_pending = fields.Boolean(readonly=True)

    # R48: counts per state
    count_total = fields.Integer(string="Files", compute="_compute_counts")
    count_imported = fields.Integer(string="Files imported", compute="_compute_counts")
    count_refused = fields.Integer(string="Files refused", compute="_compute_counts")
    count_failed = fields.Integer(string="Failed", compute="_compute_counts")
    count_queued = fields.Integer(string="Files queued", compute="_compute_counts")
    count_waiting = fields.Integer(
        string="Waiting for a setting", compute="_compute_counts"
    )
    count_other = fields.Integer(string="Other results", compute="_compute_counts")
    has_refused = fields.Boolean(
        compute="_compute_counts", search="_search_has_refused"
    )
    has_waiting = fields.Boolean(
        compute="_compute_counts", search="_search_has_waiting"
    )
    summary = fields.Char(compute="_compute_counts")

    @api.depends("line_ids.state")
    def _compute_counts(self):
        for batch in self:
            states = batch.line_ids.mapped("state")
            batch.count_total = len(states)
            batch.count_imported = states.count("imported")
            batch.count_refused = states.count("refused")
            batch.count_failed = states.count("failed")
            batch.count_queued = states.count("queued")
            batch.count_waiting = states.count("waiting_setting")
            batch.count_other = (
                batch.count_total
                - batch.count_imported
                - batch.count_refused
                - batch.count_failed
                - batch.count_queued
                - batch.count_waiting
            )
            batch.has_refused = bool(batch.count_refused or batch.count_failed)
            batch.has_waiting = bool(batch.count_waiting)
            batch.summary = self.env._(
                "%(imported)s imported, %(refused)s refused",
                imported=batch.count_imported,
                refused=batch.count_refused + batch.count_failed,
            )

    def _search_has_refused(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            return NotImplemented
        domain = [("line_ids.state", "in", ("refused", "failed"))]
        return domain if (operator == "=") == value else ["!", *domain]

    def _search_has_waiting(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            return NotImplemented
        domain = [("line_ids.state", "=", "waiting_setting")]
        return domain if (operator == "=") == value else ["!", *domain]

    @api.model_create_multi
    def create(self, vals_list):
        batches = super().create(vals_list)
        for batch in batches:
            batch.name = self.env._("Import %s", batch.id)
        return batches

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        """R51: batches and lines are never deleted."""
        raise UserError(self.env._("e-CF imports are kept and cannot be deleted."))

    def _l10n_do_ecf_imp_lang(self):
        """The language of the texts written for this batch (chatter notes,
        notifications): the uploader's, else the company's."""
        self.ensure_one()
        return self.user_id.lang or self.company_id.partner_id.lang or "en_US"

    # ------------------------------------------------------------------
    # Entries (R6-R11, R41-R43)
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_ecf_imp_daily_left(self, company):
        """R43: files the company may still take from e-mails today, per
        calendar day in America/Santo_Domingo."""
        now = fields.Datetime.now().replace(tzinfo=timezone.utc).astimezone(DO_TZ)
        start = (
            datetime.combine(now.date(), time.min, tzinfo=DO_TZ)
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )
        used = (
            self.env["l10n_do_ecf.import.line"]
            .sudo()
            .search_count(
                [
                    ("company_id", "=", company.id),
                    ("batch_id.channel", "=", "email"),
                    ("counted", "=", True),
                    ("create_date", ">=", start),
                ]
            )
        )
        return max(company.l10n_do_ecf_imp_daily_limit - used, 0)

    @api.model
    def _l10n_do_ecf_imp_entries(self, company, channel, attachments):
        """R8, R9, R11, R41-R43: what each file of the entry is, before any
        check. Returns a list of dicts, one per future line."""
        slots = Slots(
            self._l10n_do_ecf_imp_daily_left(company) if channel == "email" else None,
            company.l10n_do_ecf_imp_daily_limit,
        )
        entries = []
        zips = self.env["ir.attachment"]
        for attachment in attachments:
            raw = attachment.raw or b""
            name = files.clean_name(attachment.name)
            if files.is_zip(raw):
                zips |= attachment
                members = self._l10n_do_ecf_imp_zip_entries(name, raw, slots)
                for member in members:
                    if member.get("whole_zip"):
                        member["attachment"] = attachment
                entries.extend(members)
                continue
            if files.is_pdf(name, raw):
                reason = slots.admit(False)
                entry = {
                    "name": name,
                    "size": len(raw),
                    "kind": "pdf",
                    "raw": raw,
                    "attachment": attachment,
                }
                if reason:
                    entry.update(slots.refusal(reason), raw=None)
                entries.append(entry)
                if not reason:
                    entries.extend(self._l10n_do_ecf_imp_embedded(entry, slots))
                continue
            if files.looks_like_xml(name, attachment.mimetype, raw):
                reason = slots.admit(True)
                entry = {"name": name, "size": len(raw), "attachment": attachment}
                if reason:
                    entry.update(slots.refusal(reason), kind="other")
                else:
                    entry.update(self._l10n_do_ecf_imp_xml_entry(raw), counted=True)
                    entry["raw"] = raw
                entries.append(entry)
                continue
            reason = slots.admit(False)
            entry = {
                "name": name,
                "size": len(raw),
                "kind": "other",
                "attachment": attachment,
                "state": "passed_on",
            }
            if reason:
                entry.update(slots.refusal(reason))
            entries.append(entry)
        self._l10n_do_ecf_imp_pair(entries)
        for entry in entries:
            entry.setdefault("state", "queued")
            if (
                entry["kind"] in ("other_xml", "other", "pdf")
                and entry["state"] == "queued"
                and not entry.get("paired")
            ):
                # R9.3, R11: given to Community import unchanged.
                entry["state"] = "passed_on"
        return entries, zips

    @api.model
    def _l10n_do_ecf_imp_xml_entry(self, raw):
        """R9, R17 steps 1-2"""
        result = files.classify_xml(raw)
        entry = {"kind": result["kind"]}
        if result.get("reason"):
            params = result.get("params") or {}
            if result["reason"] == "too_large":
                params = {"limit": files.MAX_XML_BYTES}
            entry.update(state="refused", reason=result["reason"], params=params)
        if result["kind"] == "ecf":
            entry["values"] = files.root_values(result["root"])
        return entry

    @api.model
    def _l10n_do_ecf_imp_zip_entries(self, name, raw, slots):
        """R8, R42: the members of an archive, or one line for an archive that
        is refused as a whole."""

        def admit(member_name):
            return slots.admit(True)

        reason, members = files.read_zip(raw, admit=admit)
        if reason:
            params = {"limit": files.MAX_ZIP_BYTES} if reason == "too_large" else {}
            return [
                {
                    "name": name,
                    "size": len(raw),
                    "kind": "other",
                    "state": "refused",
                    "reason": reason,
                    "params": params,
                    "whole_zip": True,
                }
            ]
        entries = []
        for member in members:
            entry = {
                "name": member["name"],
                "container": name,
                "size": member["size"],
                "bytes_read": member["bytes_read"],
                "counted": member.get("counted", False),
            }
            lower = member["name"].lower()
            if member["reason"]:
                kind = "pdf" if lower.endswith(".pdf") else "other"
                if lower.endswith(".xml"):
                    kind = "other_xml"
                params = (
                    {"limit": files.MAX_XML_BYTES}
                    if member["reason"] == "too_large"
                    else {}
                )
                if member["reason"] in ("daily_limit", "batch_limit"):
                    params = slots.refusal(member["reason"])["params"]
                entry.update(
                    kind=kind,
                    state="refused",
                    reason=member["reason"],
                    params=params,
                )
            elif member.get("kind") == "skip":
                entry.update(kind="other", state="ignored")
            elif lower.endswith(".pdf"):
                entry.update(kind="pdf", raw=member["raw"])
                entries.append(entry)
                entries.extend(self._l10n_do_ecf_imp_embedded(entry, slots))
                continue
            else:
                entry.update(self._l10n_do_ecf_imp_xml_entry(member["raw"]))
                entry["raw"] = member["raw"]
            entries.append(entry)
        return entries

    @api.model
    def _l10n_do_ecf_imp_embedded(self, pdf_entry, slots):
        """R11: an e-CF embedded in a PDF (Community's PDF unwrapping finds it)
        is paired with that PDF. Other embedded files stay with the PDF."""
        entries = []
        for filename, content in extract_pdf_embedded_files(
            pdf_entry["name"], pdf_entry["raw"]
        ):
            if not files.looks_like_xml(filename, "", content):
                continue
            result = self._l10n_do_ecf_imp_xml_entry(content)
            if result["kind"] != "ecf" or result.get("state"):
                continue
            reason = slots.admit(True)
            entry = {
                "name": files.clean_name(filename),
                "container": pdf_entry["name"],
                "size": len(content),
                "embedded_in": pdf_entry,
                "counted": not reason,
            }
            if reason:
                entry.update(slots.refusal(reason), kind="other_xml")
            else:
                entry.update(result, raw=content)
            entries.append(entry)
        return entries

    @api.model
    def _l10n_do_ecf_imp_pair(self, entries):
        """R11: each PDF with at most one e-CF file of the entry."""
        ecfs = [e for e in entries if e["kind"] == "ecf"]
        pdfs = [e for e in entries if e["kind"] == "pdf" and e.get("raw")]

        def link(pdf, ecf):
            pdf["paired"] = ecf
            ecf["pdf"] = pdf

        for ecf in ecfs:
            pdf = ecf.get("embedded_in")
            if pdf and not pdf.get("paired") and not ecf.get("pdf"):
                link(pdf, ecf)

        def stem(name):
            return name.rsplit(".", 1)[0].lower() if "." in name else name.lower()

        for pdf in pdfs:  # rule 1: the same name
            if pdf.get("paired"):
                continue
            for ecf in ecfs:
                if not ecf.get("pdf") and stem(ecf["name"]) == stem(pdf["name"]):
                    link(pdf, ecf)
                    break
        for pdf in pdfs:  # rule 2: the e-NCF of exactly one e-CF in its name
            if pdf.get("paired"):
                continue
            matching = [
                ecf
                for ecf in ecfs
                if ecf.get("values", {}).get("encf")
                and ecf["values"]["encf"].lower() in pdf["name"].lower()
            ]
            if len(matching) == 1 and not matching[0].get("pdf"):
                link(pdf, matching[0])
        if len(ecfs) == 1 and len(pdfs) == 1:  # rule 3
            if not pdfs[0].get("paired") and not ecfs[0].get("pdf"):
                link(pdfs[0], ecfs[0])

    @api.model
    def _l10n_do_ecf_imp_create(
        self,
        journal,
        channel,
        attachments,
        sender=None,
        subject=None,
        message_ref=None,
        email_move=None,
    ):
        """One batch for one entry, with a line per file (R47).

        :returns: (batch, attachments for Community import). The batch is empty
            when nothing of the entry is for this module: Community import then
            handles every file as without this module.
        """
        company = journal.company_id
        entries, zips = self._l10n_do_ecf_imp_entries(company, channel, attachments)
        ours = zips or any(e["state"] != "passed_on" for e in entries)
        if not ours:
            return self.browse(), attachments
        batch = self.sudo().create(
            {
                "company_id": company.id,
                "channel": channel,
                "journal_id": journal.id,
                "user_id": self.env.user.id if channel == "upload" else False,
                "sender": sender or False,
                "subject": subject or False,
                "message_ref": message_ref or False,
                "email_move_id": email_move.id if email_move else False,
                "email_partner_id": email_move.partner_id.id if email_move else False,
            }
        )
        zips.sudo().write({"res_model": batch._name, "res_id": batch.id})
        community = self.env["ir.attachment"]
        Line = self.env["l10n_do_ecf.import.line"].sudo()
        lines = {}
        for sequence, entry in enumerate(entries, start=1):
            attachment = batch._l10n_do_ecf_imp_store(entry)
            if entry["state"] == "passed_on" and attachment:
                community |= attachment
            values = entry.get("values") or {}
            line = Line.create(
                {
                    "batch_id": batch.id,
                    "sequence": sequence,
                    "name": entry["name"],
                    "container_name": entry.get("container") or False,
                    "size": entry.get("size") or 0,
                    "sha256": entry.get("sha256") or False,
                    "kind": entry["kind"],
                    "state": entry["state"],
                    "reason_code": entry.get("reason") or False,
                    "reason_params": entry.get("params") or {},
                    "supplier_rnc": values.get("supplier_rnc") or False,
                    "encf": values.get("encf") or False,
                    "ecf_type": values.get("ecf_type") or False,
                    "attachment_id": attachment.id,
                    "counted": bool(entry.get("counted")),
                }
            )
            lines[id(entry)] = line
        for entry in entries:
            pdf = entry.get("pdf")
            if pdf:
                lines[id(entry)].paired_line_id = lines[id(pdf)]
                lines[id(pdf)].paired_line_id = lines[id(entry)]
        return batch, community

    def _l10n_do_ecf_imp_store(self, entry):
        """R47: the stored file of a line. Files given to Community stay where
        Community puts them; the others are attached to the batch."""
        self.ensure_one()
        Attachment = self.env["ir.attachment"].sudo()
        attachment = (entry.get("attachment") or Attachment).sudo()
        raw = entry.get("raw")
        if raw is not None:
            entry["sha256"] = files.sha256(raw)
        elif attachment and not entry.get("whole_zip"):
            entry["sha256"] = files.sha256(attachment.raw or b"")
        if entry["state"] == "passed_on":
            if not attachment and raw is not None:
                attachment = Attachment.create({"name": entry["name"], "raw": raw})
            return attachment
        if entry.get("whole_zip"):
            # The archive itself is the batch's attachment (R8).
            return attachment
        if attachment:
            attachment.write({"res_model": self._name, "res_id": self.id})
            return attachment
        if raw is None:
            return Attachment
        return Attachment.create(
            {
                "name": entry["name"],
                "raw": raw,
                "res_model": self._name,
                "res_id": self.id,
                "company_id": self.company_id.id,
            }
        )

    def _l10n_do_ecf_imp_after_community(self):
        """R9.3: a passed-on line links the draft Community made with it."""
        for line in self.line_ids.filtered(lambda r: r.state == "passed_on"):
            attachment = line.attachment_id.sudo()
            if attachment.res_model == "account.move" and attachment.res_id:
                line.bill_id = attachment.res_id

    # ------------------------------------------------------------------
    # Processing (R13, R14, R30)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_imp_importer(self):
        self.ensure_one()
        return Importer(
            self.env(su=True),
            self.company_id,
            self.journal_id,
            self.channel,
            batch=self,
            user=self.user_id,
            sender=self.sender,
            subject=self.subject,
        )

    def _l10n_do_ecf_imp_run_upload(self):
        """R30: steps 1-13 inline for every file; sections D and E inline for
        the first lines that passed while the limits last; the rest queued."""
        self.ensure_one()
        params = self.env["ir.config_parameter"].sudo()
        run = Run(
            inline=True,
            files_left=int(params.get_param(PARAM_INLINE_FILES, INLINE_FILES_DEFAULT)),
            seconds=int(params.get_param(PARAM_INLINE_SECONDS, INLINE_SECONDS_DEFAULT)),
        )
        lines = self.line_ids.filtered(
            lambda r: r.kind == "ecf" and r.state == "queued"
        ).sorted("sequence")
        for line in lines:
            line._l10n_do_ecf_imp_check(run)
        for line in lines.filtered(lambda r: r.state == "queued" and r.received_id):
            if not run.may_finish():
                break
            line._l10n_do_ecf_imp_finish(run)
            run.consume()
        if self.line_ids.filtered(lambda r: r.state == "queued"):
            self.sudo().notify_pending = True
            self.env.ref("l10n_do_ecf_receiver_import.ir_cron_import")._trigger()
        else:
            self.sudo().finished = True

    def _l10n_do_ecf_imp_upload_ok(self):
        """R13: Community's answer when every e-CF line was imported and no line
        needs attention; otherwise the batch."""
        self.ensure_one()
        ecf = self.line_ids.filtered(lambda r: r.kind == "ecf")
        return (
            bool(ecf)
            and all(line.state == "imported" and line.bill_id for line in ecf)
            and not self.line_ids.filtered(
                lambda r: r.state in ("refused", "failed", "queued", "waiting_setting")
            )
        )

    def _l10n_do_ecf_imp_email_target(self):
        """R14.3: the e-mail draft, while it is still an empty draft of the
        alias's journal and no file of the e-mail went to Community."""
        self.ensure_one()
        move = self.email_move_id.exists()
        if (
            self.channel == "email"
            and not self.community_used
            and move
            and move.state == "draft"
            and not move.invoice_line_ids
            and move.journal_id == self.journal_id
            and not move.l10n_do_ecf_rcv_received_id
        ):
            return move
        return self.env["account.move"]

    def _l10n_do_ecf_imp_bills(self):
        return self.line_ids.filtered(lambda r: r.state != "passed_on").bill_id

    def action_open(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.display_name,
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "current",
        }

    # ------------------------------------------------------------------
    # Scheduled action (R14, R30, R36.4, R51)
    # ------------------------------------------------------------------

    @api.model
    def _cron_process(self):
        Line = self.env["l10n_do_ecf.import.line"].sudo()
        run = Run()
        queued = Line.search([("state", "=", "queued"), ("kind", "=", "ecf")])
        queued = queued.sorted(lambda r: (r.batch_id.id, r.sequence))
        queued._l10n_do_ecf_imp_each(run, "_l10n_do_ecf_imp_background")
        waiting = Line.search([("state", "=", "waiting_setting")]).filtered(
            lambda r: r._l10n_do_ecf_imp_setting_chosen()
        )
        waiting = waiting.sorted(lambda r: (r.batch_id.id, r.sequence))
        waiting._l10n_do_ecf_imp_each(run, "_l10n_do_ecf_imp_background")
        batches = self.sudo().search(
            [
                "|",
                ("finished", "=", False),
                ("notify_pending", "=", True),
            ]
        )
        for batch in batches:
            if batch.line_ids.filtered(lambda r: r.state == "queued"):
                continue
            batch._l10n_do_ecf_imp_finish_batch()
        self._l10n_do_ecf_imp_purge()

    def _l10n_do_ecf_imp_finish_batch(self):
        self.ensure_one()
        if self.channel == "email" and not self.finished:
            self._l10n_do_ecf_imp_finish_email()
        if self.notify_pending:
            self._l10n_do_ecf_imp_notify()
        self.finished = True

    def _l10n_do_ecf_imp_finish_email(self):
        """R14.4, R14.5"""
        imported = self.line_ids.filtered(
            lambda r: r.kind == "ecf" and r.state == "imported"
        )
        draft = self.email_move_id.exists()
        if (
            draft
            and not imported
            and not self.community_used
            and draft.state == "draft"
            and not draft.invoice_line_ids
            and not draft.l10n_do_ecf_rcv_received_id
            and draft.partner_id == self.email_partner_id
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
            messages.write({"model": self._name, "res_id": self.id})
            self.env["ir.attachment"].sudo().search(
                [("res_model", "=", "account.move"), ("res_id", "=", draft.id)]
            ).write({"res_model": self._name, "res_id": self.id})
            self.email_move_id = False
            draft.sudo().unlink()
        if self.line_ids.filtered(lambda r: r.state in ("refused", "failed")):
            user = self.company_id.l10n_do_ecf_rcv_responsible_id
            if user:
                lang = user.lang or self._l10n_do_ecf_imp_lang()
                self.sudo().activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=self.with_context(lang=lang).env._("Review e-CF import"),
                    user_id=user.id,
                )

    def _l10n_do_ecf_imp_notify(self):
        """R30: the uploader's inbox notification once nothing is queued."""
        self.ensure_one()
        self.notify_pending = False
        user = self.user_id
        if not user:
            return
        env = self.with_context(lang=user.lang or "en_US").env
        refused = len(
            self.line_ids.filtered(lambda r: r.state in ("refused", "failed"))
        )
        body = env._(
            "The e-CF import %(batch)s has finished: %(imported)s imported, "
            "%(refused)s refused.",
            batch=self.name,
            imported=self.count_imported,
            refused=refused,
        )
        self.sudo().message_notify(
            partner_ids=user.partner_id.ids,
            body=body,
            subject=self.name,
        )

    @api.model
    def _l10n_do_ecf_imp_purge(self):
        """R51: the stored content of refused, ignored and passed-on lines goes
        90 days after the batch; name, size, sha256 and reason stay."""
        limit = fields.Datetime.now() - timedelta(days=PURGE_DAYS)
        lines = (
            self.env["l10n_do_ecf.import.line"]
            .sudo()
            .search(
                [
                    ("state", "in", PURGED_STATES),
                    ("attachment_id", "!=", False),
                    ("batch_id.create_date", "<", limit),
                ]
            )
        )
        for line in lines:
            attachment = line.attachment_id
            line.write({"attachment_id": False, "content_purged": True})
            if attachment.res_model == self._name:
                attachment.unlink()

    # ------------------------------------------------------------------
    # R36.3: an activity for the accounting managers
    # ------------------------------------------------------------------

    def _l10n_do_ecf_imp_waiting_activity(self, setting):
        """At most once per company and setting per day."""
        self.ensure_one()
        company = self.company_id.sudo()
        today = (
            fields.Datetime.now()
            .replace(tzinfo=timezone.utc)
            .astimezone(DO_TZ)
            .date()
            .isoformat()
        )
        marker = f"{setting}:{today}"
        notified = (company.l10n_do_ecf_imp_waiting_notified or "").split(",")
        if marker in notified:
            return
        notified = [n for n in notified if n and not n.startswith(f"{setting}:")]
        company.l10n_do_ecf_imp_waiting_notified = ",".join([*notified, marker])
        group = self.env.ref("account.group_account_manager")
        managers = group.sudo().all_user_ids.filtered(
            lambda user: not user.share
            and user.active
            and self.company_id in user.company_ids
        )
        for user in managers:
            env = self.with_context(lang=user.lang or "en_US").env
            self.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                summary=env._("Choose the e-CF import settings"),
                note=texts.setting_name(env, setting),
                user_id=user.id,
            )

    # ------------------------------------------------------------------
    # Rights (R49)
    # ------------------------------------------------------------------

    @api.model
    def _l10n_do_ecf_imp_check_upload(self, journal):
        """R49: Community's rule, a user who can create vendor bills in the
        journal's company, checked before anything runs with elevated rights."""
        Move = self.env["account.move"]
        Move.check_access("create")
        if journal.company_id not in self.env.user.company_ids:
            raise AccessError(
                self.env._("You cannot create bills in %s.", journal.company_id.name)
            )

    def _l10n_do_ecf_imp_add_message_attachments(self, message, attachments):
        message.sudo().attachment_ids = [Command.link(a.id) for a in attachments]
