"""Import lines: one per file of an entry (spec R11, R17-R22, R46-R48)."""

import logging

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL

from ..const import LINE_KINDS, LINE_STATES, REASON_CODES, SETTING_FIELDS, SETTING_NAMES
from ..tools import texts
from .importer import Item, Run

_logger = logging.getLogger(__name__)


class L10nDoEcfImportLine(models.Model):
    _name = "l10n_do_ecf.import.line"
    _description = "File of an e-CF import"
    _order = "batch_id desc, sequence, id"
    _check_company_auto = True

    batch_id = fields.Many2one(
        "l10n_do_ecf.import.batch",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    company_id = fields.Many2one(
        related="batch_id.company_id", store=True, index=True
    )
    channel = fields.Selection(related="batch_id.channel")
    sequence = fields.Integer(readonly=True)
    name = fields.Char(string="File", readonly=True)
    container_name = fields.Char(string="From", readonly=True)
    size = fields.Integer(readonly=True)
    sha256 = fields.Char(string="SHA-256", readonly=True, index=True)
    kind = fields.Selection(LINE_KINDS, readonly=True)
    state = fields.Selection(LINE_STATES, readonly=True, index=True)
    reason_code = fields.Selection(REASON_CODES, readonly=True)
    reason_params = fields.Json(readonly=True)
    reason_message = fields.Text(string="Result", compute="_compute_reason_message")
    supplier_rnc = fields.Char(string="Supplier RNC", readonly=True)
    encf = fields.Char(string="e-NCF", readonly=True)
    ecf_type = fields.Char(string="Type", readonly=True)
    received_id = fields.Many2one(
        "l10n_do_ecf.received", string="Received e-CF", readonly=True
    )
    bill_id = fields.Many2one("account.move", string="Bill", readonly=True)
    existing_bill_ids = fields.Many2many(
        "account.move",
        "l10n_do_ecf_import_line_existing_bill_rel",
        "line_id",
        "move_id",
        string="Existing bills",
        readonly=True,
    )
    paired_line_id = fields.Many2one(
        "l10n_do_ecf.import.line", string="Paired file", readonly=True
    )
    first_line_id = fields.Many2one(
        "l10n_do_ecf.import.line", string="First line with this file", readonly=True
    )
    attachment_id = fields.Many2one(
        "ir.attachment", string="Stored file", readonly=True
    )
    content_purged = fields.Boolean(readonly=True)
    # R46, test 26: the error text is for accountants: accounting managers and
    # users of the full accounting features (Luis, an invoicing user, does not
    # see it).
    error_text = fields.Text(
        readonly=True,
        groups="account.group_account_manager,account.group_account_user",
    )
    waiting_setting = fields.Selection(SETTING_NAMES, readonly=True)
    # R43: the file counts against the company's daily e-mail limit.
    counted = fields.Boolean(readonly=True)
    can_retry = fields.Boolean(compute="_compute_actions")
    can_link = fields.Boolean(compute="_compute_actions")
    can_create_bill = fields.Boolean(compute="_compute_actions")

    @api.depends("state", "reason_code", "reason_params")
    @api.depends_context("lang", "uid")
    def _compute_reason_message(self):
        for line in self:
            code = line.reason_code or line.state
            if code == "already_received" and line.state == "already_received":
                code = "already_received"
            line.reason_message = texts.reason_text(
                self.env, code, line.reason_params or {}
            )

    @api.depends("state", "reason_code", "existing_bill_ids", "attachment_id")
    def _compute_actions(self):
        for line in self:
            line.can_retry = line.state in ("failed", "queued")
            line.can_link = bool(
                line.state == "refused"
                and line.reason_code == "duplicate_manual_bill"
                and len(line.existing_bill_ids) == 1
                and line.attachment_id
            )
            line.can_create_bill = bool(
                line.state == "already_received"
                and line.received_id
                and not line.received_id.bill_id
                and line.received_id.bill_state != "not_applicable"
            )

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        """R51"""
        raise UserError(self.env._("e-CF imports are kept and cannot be deleted."))

    # ------------------------------------------------------------------
    # Processing
    # ------------------------------------------------------------------

    def _l10n_do_ecf_imp_item(self):
        self.ensure_one()
        item = Item(self.attachment_id.sudo().raw, self.name, line=self)
        item.record = self.received_id or None
        pdf = self.paired_line_id
        if pdf and pdf.attachment_id:
            item.pdf = (pdf.name, pdf.attachment_id.sudo().raw)
        return item

    def _l10n_do_ecf_imp_write(self, item):
        """Store what the checks or sections D and E found."""
        self.ensure_one()
        state = "queued" if item.state == "checked" else item.state
        values = {
            "state": state,
            "reason_code": item.reason if state != "queued" else False,
            "reason_params": item.params if state != "queued" else {},
            "waiting_setting": (item.params or {}).get("setting")
            if state == "waiting_setting"
            else False,
            "first_line_id": item.first_line.id if item.first_line else False,
        }
        if item.values:
            values.update(
                supplier_rnc=item.values.get("supplier_rnc") or False,
                encf=item.values.get("encf") or False,
                ecf_type=item.values.get("ecf_type") or False,
            )
        if not self.sha256:
            values["sha256"] = item.sha256
        if item.record:
            values["received_id"] = item.record.id
        if item.bill:
            values["bill_id"] = item.bill.id
        elif item.record and item.record.bill_id:
            values["bill_id"] = item.record.bill_id.id
        if item.existing_bills is not None:
            values["existing_bill_ids"] = [fields.Command.set(item.existing_bills.ids)]
        if item.error:
            values["error_text"] = item.error
        self.sudo().write(values)
        if state == "waiting_setting":
            self.batch_id._l10n_do_ecf_imp_waiting_activity(values["waiting_setting"])
        if state == "already_received" and item.pdf and item.bill:
            # R19.1: the paired PDF goes to the existing bill, once.
            self.batch_id._l10n_do_ecf_imp_importer().attach_pdf(
                item.bill.sudo(), *item.pdf
            )
        self._l10n_do_ecf_imp_sync_pdf()

    def _l10n_do_ecf_imp_sync_pdf(self):
        """R11: a paired PDF follows its e-CF."""
        self.ensure_one()
        pdf = self.paired_line_id
        if not pdf or pdf.kind != "pdf":
            return
        pdf.sudo().write(
            {
                "state": self.state,
                "reason_code": self.reason_code,
                "reason_params": self.reason_params,
                "waiting_setting": self.waiting_setting,
                "received_id": self.received_id.id,
                "bill_id": self.bill_id.id,
            }
        )

    def _l10n_do_ecf_imp_guarded(self, method, *args):
        """R46: each line in a savepoint of its own; an unexpected error makes
        that line failed and the others continue."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                return method(*args)
        except Exception as error:
            _logger.info("e-CF import line %s failed", self.id, exc_info=True)
            self.sudo().write(
                {
                    "state": "failed",
                    "reason_code": False,
                    "reason_params": {},
                    "error_text": f"{type(error).__name__}: {error}",
                }
            )
            self._l10n_do_ecf_imp_sync_pdf()
        return None

    def _l10n_do_ecf_imp_check(self, run):
        """R17 steps 1-13 and R22."""
        self.ensure_one()

        def check():
            importer = self.batch_id._l10n_do_ecf_imp_importer()
            item = importer.check(self._l10n_do_ecf_imp_item())
            self._l10n_do_ecf_imp_write(item)

        self._l10n_do_ecf_imp_guarded(check)

    def _l10n_do_ecf_imp_finish(self, run):
        """Sections D and E."""
        self.ensure_one()

        def finish():
            batch = self.batch_id
            importer = batch._l10n_do_ecf_imp_importer()
            item = self._l10n_do_ecf_imp_item()
            item.target = batch._l10n_do_ecf_imp_email_target()
            item = importer.finish(item, run)
            self._l10n_do_ecf_imp_write(item)

        self._l10n_do_ecf_imp_guarded(finish)

    def _l10n_do_ecf_imp_background(self, run):
        """R14.1, R30, R36.4: queued lines, and waiting lines from step 1."""
        self.ensure_one()
        if self.state == "waiting_setting" or not self.received_id:
            self._l10n_do_ecf_imp_check(run)
        if self.state == "queued" and self.received_id:
            self._l10n_do_ecf_imp_finish(run)

    def _l10n_do_ecf_imp_try_lock(self):
        self.ensure_one()
        self.flush_recordset()
        self.env.cr.execute(
            SQL(
                "SELECT id FROM l10n_do_ecf_import_line WHERE id = %s"
                " FOR UPDATE SKIP LOCKED",
                self.id,
            )
        )
        if not self.env.cr.fetchone():
            return False
        self.invalidate_recordset()
        return True

    def _l10n_do_ecf_imp_each(self, run, method):
        """One line per transaction in the scheduled action (receiver's
        _each_isolated pattern)."""
        in_cron = bool(self.env.context.get("ir_cron_progress_id"))
        for line in self:
            if not line._l10n_do_ecf_imp_try_lock():
                continue
            getattr(line, method)(run)
            if in_cron:
                self.env["ir.cron"]._commit_progress(1)

    def _l10n_do_ecf_imp_setting_chosen(self):
        self.ensure_one()
        field = SETTING_FIELDS.get(self.waiting_setting)
        return bool(field and self.company_id[field])

    def _l10n_do_ecf_imp_after_bill(self):
        """After "Create bill" on the record (R19.1)."""
        for line in self:
            record = line.received_id
            if record.bill_id:
                values = {"bill_id": record.bill_id.id}
                if line.state == "failed":
                    values.update(state="imported", reason_code=False)
                line.sudo().write(values)
                line._l10n_do_ecf_imp_sync_pdf()

    # ------------------------------------------------------------------
    # Actions (R48)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_imp_check_user(self):
        if not self.env.user.has_group("account.group_account_invoice"):
            raise AccessError(
                self.env._("Only invoicing users can act on e-CF imports.")
            )
        self.check_access("read")

    def action_retry(self):
        """R28.2, R46: Retry on failed and queued lines."""
        self._l10n_do_ecf_imp_check_user()
        run = Run()
        for line in self.sudo().filtered("can_retry"):
            record = line.received_id
            if record and record.bill_state == "failed":
                line.state = "queued"
                line._l10n_do_ecf_imp_finish_retry(run)
            elif record and line.state == "queued":
                line._l10n_do_ecf_imp_finish(run)
            else:
                line._l10n_do_ecf_imp_check(run)
                if line.state == "queued" and line.received_id:
                    line._l10n_do_ecf_imp_finish(run)
        return True

    def _l10n_do_ecf_imp_finish_retry(self, run):
        """Retry of a failed bill: the record exists and DGII was asked; only
        the bill is built again."""
        self.ensure_one()

        def build():
            batch = self.batch_id
            importer = batch._l10n_do_ecf_imp_importer()
            item = self._l10n_do_ecf_imp_item()
            record = item.record.sudo()
            record.with_context(
                l10n_do_ecf_imp_journal_id=batch.journal_id.id
            )._create_bill()
            if record.bill_state == "failed":
                item.state = "failed"
                item.error = record.bill_error
            else:
                item.state = "imported"
                item.bill = record.bill_id
                if item.bill:
                    importer.after_bill(item)
            self._l10n_do_ecf_imp_write(item)

        self._l10n_do_ecf_imp_guarded(build)

    def action_create_bill(self):
        """R19.1: "Create bill" for an already received e-CF without bill."""
        self._l10n_do_ecf_imp_check_user()
        for line in self.sudo().filtered("can_create_bill"):
            record = line.received_id
            record.action_create_bill()
            if record.bill_id:
                line.bill_id = record.bill_id
                importer = line.batch_id._l10n_do_ecf_imp_importer()
                item = line._l10n_do_ecf_imp_item()
                item.bill = record.bill_id
                if item.pdf:
                    importer.attach_pdf(item.bill.sudo(), *item.pdf)
        return True

    def action_link_existing_bill(self):
        """R21: link the file to the one bill entered by hand."""
        self._l10n_do_ecf_imp_check_user()
        self.ensure_one()
        line = self.sudo()
        if not line.can_link:
            raise UserError(self.env._("This file cannot be linked to a bill."))
        bill = line.existing_bill_ids
        importer = line.batch_id._l10n_do_ecf_imp_importer()
        item = importer.link_existing(line._l10n_do_ecf_imp_item(), bill)
        line._l10n_do_ecf_imp_write(item)
        return True

    def action_open_bill(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.bill_id.id,
            "view_mode": "form",
            "views": [[False, "form"]],
        }
