import re
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..const import (
    AMOUNT_COLUMNS,
    FILE_NAMES,
    FORMAT_FIELDS,
    FORMATS,
    ROW_LIMITS,
)
from .report_builder import ReportBuilder

PERIOD_RE = re.compile(r"^\d{4}(0[1-9]|1[0-2])$")
STATES = [("draft", "Draft"), ("generated", "Generated"), ("sent", "Sent")]
# Fields a sent report still accepts (R51): none from users.
SENT_FIELDS = {"state", "sent_at", "sent_by_id"}


def _default_period():
    previous = date.today().replace(day=1) - relativedelta(months=1)
    return previous.strftime("%Y%m")


class L10nDoDgiiReport(models.Model):
    """R45-R53: one DGII format for one company and period."""

    _name = "l10n_do_dgii.report"
    _description = "DGII period report"
    _inherit = ["mail.thread"]
    _order = "period desc, format, version desc"
    _rec_names_search = ["name", "period"]

    _unique_version = models.Constraint(
        "UNIQUE(company_id, format, period, version)",
        "This company already has this version of the report for this period.",
    )

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        domain=[("partner_id.country_id.code", "=", "DO")],
        index=True,
    )
    company_vat = fields.Char(
        string="Company RNC", compute="_compute_company_vat", store=True
    )
    currency_id = fields.Many2one(related="company_id.currency_id", string="Currency")
    format = fields.Selection(FORMATS, required=True, default="606")
    period = fields.Char(
        required=True,
        size=6,
        default=lambda self: _default_period(),
        help="Year and month, AAAAMM, for example 202603.",
    )
    version = fields.Integer(default=1, required=True, readonly=True)
    state = fields.Selection(
        STATES, default="draft", required=True, readonly=True, tracking=True
    )
    generated_at = fields.Datetime(readonly=True)
    sent_at = fields.Datetime(readonly=True)
    sent_by_id = fields.Many2one("res.users", string="Sent by", readonly=True)
    previous_version_id = fields.Many2one(
        "l10n_do_dgii.report", string="Previous version", readonly=True
    )
    line_ids = fields.One2many("l10n_do_dgii.report.line", "report_id", string="Rows")
    manual_line_ids = fields.One2many(
        "l10n_do_dgii.report.line",
        "report_id",
        string="Manual entries",
        domain=[("kind", "=", "manual")],
    )
    finding_ids = fields.One2many(
        "l10n_do_dgii.report.finding", "report_id", string="All findings"
    )
    report_finding_ids = fields.One2many(
        "l10n_do_dgii.report.finding",
        "report_id",
        string="Report messages",
        domain=[("line_id", "=", False)],
    )
    total_ids = fields.One2many("l10n_do_dgii.report.total", "report_id", "Totals")
    ledger_ids = fields.One2many(
        "l10n_do_dgii.report.ledger", "report_id", "Ledger comparison"
    )
    ecf_ids = fields.One2many(
        "l10n_do_dgii.report.ecf", "report_id", "e-CF sales not in 607"
    )
    difference_ids = fields.One2many(
        "l10n_do_dgii.report.difference", "report_id", "Differences"
    )
    row_count = fields.Integer(string="Rows in the file", readonly=True)
    error_count = fields.Integer(string="Errors", compute="_compute_counts", store=True)
    warning_count = fields.Integer(
        string="Warnings", compute="_compute_counts", store=True
    )
    attachment_id = fields.Many2one("ir.attachment", string="File", readonly=True)
    file_name = fields.Char(readonly=True)
    file_data = fields.Binary(
        related="attachment_id.datas", string="Generated file", readonly=True
    )
    zero_filing = fields.Boolean(
        string="No rows",
        readonly=True,
        help="The period has no rows: DGII expects a zero filing through its "
        "Oficina Virtual instead of a file.",
    )
    # R49: consumer summary (607)
    consumer_below_count = fields.Integer(string="Consumer invoices below threshold")
    consumer_below_invoiced = fields.Monetary(string="Invoiced (below threshold)")
    consumer_below_itbis = fields.Monetary(string="ITBIS (below threshold)")
    consumer_below_other = fields.Monetary(string="Other taxes (below threshold)")
    consumer_below_tip = fields.Monetary(string="Legal tip (below threshold)")
    consumer_below_total = fields.Monetary(string="Total (below threshold)")
    consumer_all_count = fields.Integer(string="All consumer invoices")
    consumer_all_invoiced = fields.Monetary(string="Invoiced (all consumer)")
    consumer_all_itbis = fields.Monetary(string="ITBIS (all consumer)")
    consumer_all_other = fields.Monetary(string="Other taxes (all consumer)")
    consumer_all_tip = fields.Monetary(string="Legal tip (all consumer)")
    consumer_all_total = fields.Monetary(string="Total (all consumer)")

    # ------------------------------------------------------------------
    # Computes and constraints
    # ------------------------------------------------------------------

    @api.depends("format", "period", "version")
    def _compute_name(self):
        for report in self:
            name = f"{report.format or ''} {report.period or ''}".strip()
            if report.version and report.version > 1:
                name = f"{name} v{report.version}"
            report.name = name

    @api.depends("company_id.vat")
    def _compute_company_vat(self):
        for report in self:
            report.company_vat = report.company_id._l10n_do_dgii_vat()

    @api.depends("finding_ids.severity")
    def _compute_counts(self):
        for report in self:
            severities = report.finding_ids.mapped("severity")
            report.error_count = severities.count("error")
            report.warning_count = severities.count("warning")

    @api.constrains("period")
    def _check_period(self):
        for report in self:
            if not PERIOD_RE.match(report.period or ""):
                raise ValidationError(
                    self.env._(
                        "The period must be written AAAAMM (year and month), for "
                        "example 202603."
                    )
                )

    @api.model
    def _check_new_report(self, vals):
        """R1, R2: company conditions; R45: one open report per company, format
        and period. Checked before the row is inserted."""
        company = self.env["res.company"].browse(vals.get("company_id")) or (
            self.env.company
        )
        missing = company._l10n_do_dgii_missing_conditions()
        if missing:
            raise UserError(
                self.env._(
                    "DGII reports cannot be created for %(company)s: %(missing)s.",
                    company=company.name,
                    missing="; ".join(missing),
                )
            )
        fmt = vals.get("format") or "606"
        period = vals.get("period") or _default_period()
        if self.search_count(
            [
                ("company_id", "=", company.id),
                ("format", "=", fmt),
                ("period", "=", period),
                ("state", "!=", "sent"),
            ]
        ):
            raise UserError(
                self.env._(
                    "A %(format)s report for %(period)s that is not yet sent already "
                    "exists.",
                    format=fmt,
                    period=period,
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_new_report(vals)
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("l10n_do_dgii_generating"):
            if set(vals) - SENT_FIELDS and any(r.state == "sent" for r in self):
                raise UserError(self.env._("A sent DGII report cannot be changed."))
            for name in ("company_id", "format", "period", "version"):
                if name in vals and any(
                    (r[name].id if name == "company_id" else r[name]) != vals[name]
                    for r in self
                ):
                    raise UserError(
                        self.env._(
                            "Company, format, period and version cannot be "
                            "changed; create a new report instead."
                        )
                    )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_sent(self):
        """R52"""
        if any(report.state == "sent" for report in self):
            raise UserError(self.env._("A sent DGII report cannot be deleted."))

    # ------------------------------------------------------------------
    # Generate (R46)
    # ------------------------------------------------------------------

    def action_generate(self):
        for report in self:
            if report.state == "sent":
                raise UserError(
                    self.env._("A sent DGII report cannot be generated again.")
                )
            report.with_context(l10n_do_dgii_generating=True)._generate()
        return True

    def _generate(self):
        self.ensure_one()
        builder = ReportBuilder(self)
        missing = self.company_id._l10n_do_dgii_missing_conditions()
        ledger = []
        if not missing:
            ledger = builder.build()
        for message in missing:
            builder.finding(builder.findings, "error", message, None, self.company_id)

        # Replace rows (manual 608 entries are kept) and everything derived.
        self.finding_ids.unlink()
        (self.line_ids - self.manual_line_ids).unlink()
        self.total_ids.unlink()
        self.ledger_ids.unlink()
        self.ecf_ids.unlink()
        self.difference_ids.unlink()

        rows = builder.rows
        field_names = [name for name, _es, _en in FORMAT_FIELDS[self.format]]
        Line = self.env["l10n_do_dgii.report.line"]
        new_rows, new_values = [], []
        for sequence, row in enumerate(rows, start=1):
            texts = row["texts"]
            values = {
                "sequence": sequence,
                "ncf": row["ncf"] or False,
                "identification": row["identification"] or False,
                "line_text": "|".join(texts.get(name, "") for name in field_names),
                **{name: texts.get(name) or False for name in field_names},
                **row["amounts"],
            }
            if row["line"]:
                row["line"].write(values)
                row["record"] = row["line"]
            else:
                values.update(
                    {
                        "report_id": self.id,
                        "kind": row["kind"],
                        "move_id": row["move"].id if row["move"] else False,
                    }
                )
                new_rows.append(row)
                new_values.append(values)
        # R94: one batch for all new rows.
        for row, line in zip(new_rows, Line.create(new_values), strict=True):
            row["record"] = line
        lines = Line.browse([row["record"].id for row in rows])

        # Report-level checks (R56, R80).
        limit = ROW_LIMITS[self.format]
        if len(rows) > limit:
            builder.finding(
                builder.findings,
                "error",
                self.env._(
                    "%(count)s rows: DGII accepts at most %(limit)s in format "
                    "%(format)s",
                    count=len(rows),
                    limit=limit,
                    format=self.format,
                ),
            )
        for row in rows:
            try:
                row["record"].line_text.encode("cp1252")
            except UnicodeEncodeError:
                builder.finding(
                    builder.findings,
                    "error",
                    self.env._(
                        "row %s has characters that Windows-1252 cannot encode",
                        row["record"].sequence,
                    ),
                    None,
                    row["move"],
                )

        finding_vals = []
        for row in rows:
            finding_vals += [
                self._finding_vals(finding, row["record"])
                for finding in row["findings"]
            ]
        finding_vals += [self._finding_vals(f) for f in builder.findings]
        self.env["l10n_do_dgii.report.finding"].create(finding_vals)

        self._store_totals(lines)
        self.env["l10n_do_dgii.report.ledger"].create(
            [
                {
                    "report_id": self.id,
                    "category": item["category"],
                    "reported_amount": item["reported"],
                    "ledger_amount": item["ledger"],
                    "difference": item["difference"],
                    "move_ids": [fields.Command.set(item["moves"].ids)],
                }
                for item in ledger
            ]
        )
        self._store_607_summaries(builder)
        self._store_differences(lines)

        values = {
            "state": "generated",
            "generated_at": fields.Datetime.now(),
            "row_count": len(rows),
            "zero_filing": not rows,
        }
        has_errors = any(f["severity"] == "error" for f in finding_vals)
        old_attachment = self.attachment_id
        if rows and not has_errors:
            content = self._file_content(lines)
            name = FILE_NAMES[self.format].format(
                rnc=self.company_id._l10n_do_dgii_vat(), period=self.period
            )
            attachment = self.env["ir.attachment"].create(
                {
                    "name": name,
                    "raw": content,
                    "mimetype": "text/plain",
                    "res_model": self._name,
                    "res_id": self.id,
                }
            )
            values.update({"attachment_id": attachment.id, "file_name": name})
        else:
            values.update({"attachment_id": False, "file_name": False})
        self.write(values)
        old_attachment.unlink()
        self.invalidate_recordset()

    def _finding_vals(self, finding, line=None):
        record = finding.get("record")
        return {
            "report_id": self.id,
            "line_id": line.id if line else False,
            "severity": finding["severity"],
            "field_name": finding.get("field_name") or False,
            "message": finding["message"],
            "record_ref": f"{record._name},{record.id}" if record else False,
        }

    def _file_content(self, lines):
        """R71-R73: header and rows, CR LF between lines, none at the end."""
        header = "|".join(
            [
                self.format,
                self.company_id._l10n_do_dgii_vat(),
                self.period,
                str(len(lines)),
            ]
        )
        text = "\r\n".join([header] + lines.mapped("line_text"))
        return text.encode("cp1252")

    def _store_totals(self, lines):
        """R48: sum of every amount column, credit notes subtracted."""
        labels = {name: es for name, es, _en in FORMAT_FIELDS[self.format]}
        values = []
        for sequence, (name, amount_field) in enumerate(
            AMOUNT_COLUMNS[self.format].items()
        ):
            total = 0.0
            for line in lines:
                sign = (
                    -1 if line.move_id.move_type in ("in_refund", "out_refund") else 1
                )
                total += sign * line[amount_field]
            values.append(
                {
                    "report_id": self.id,
                    "sequence": sequence,
                    "field_name": name,
                    "name": labels[name],
                    "amount": total,
                }
            )
        self.env["l10n_do_dgii.report.total"].create(values)

    def _store_607_summaries(self, builder):
        """R49, R50"""
        values = dict.fromkeys(
            [
                f"consumer_{scope}_{key}"
                for scope in ("below", "all")
                for key in ("count", "invoiced", "itbis", "other", "tip", "total")
            ],
            0,
        )
        if self.format == "607" and hasattr(builder, "consumer"):
            for scope, summary in builder.consumer.items():
                for key, amount in summary.items():
                    values[f"consumer_{scope}_{key}"] = amount
            self.env["l10n_do_dgii.report.ecf"].create(
                [
                    {
                        "report_id": self.id,
                        "ecf_type": ecf_type,
                        "document_count": int(summary["count"]),
                        "amount_invoiced": summary["invoiced"],
                        "amount_itbis": summary["itbis"],
                    }
                    for ecf_type, summary in sorted(builder.ecf_summary.items())
                ]
            )
        values["consumer_below_count"] = int(values["consumer_below_count"])
        values["consumer_all_count"] = int(values["consumer_all_count"])
        self.write(values)

    def _row_key(self, line):
        if line.move_id:
            return (line.kind, line.move_id.id)
        return (line.kind, line.ncf)

    def _store_differences(self, lines):
        """R53: rows added, removed or changed since the previous sent version."""
        previous = self.previous_version_id
        if not previous:
            return
        old = {self._row_key(line): line for line in previous.line_ids}
        new = {self._row_key(line): line for line in lines}
        values = []
        for key, line in new.items():
            before = old.get(key)
            if not before:
                values.append(
                    {
                        "change": "added",
                        "new_text": line.line_text,
                        "move_id": line.move_id.id,
                        "ncf": line.ncf,
                    }
                )
            elif before.line_text != line.line_text:
                values.append(
                    {
                        "change": "changed",
                        "previous_text": before.line_text,
                        "new_text": line.line_text,
                        "move_id": line.move_id.id,
                        "ncf": line.ncf,
                    }
                )
        for key, line in old.items():
            if key not in new:
                values.append(
                    {
                        "change": "removed",
                        "previous_text": line.line_text,
                        "move_id": line.move_id.id,
                        "ncf": line.ncf,
                    }
                )
        for value in values:
            value["report_id"] = self.id
        self.env["l10n_do_dgii.report.difference"].create(values)

    # ------------------------------------------------------------------
    # Sent and versions (R51-R53)
    # ------------------------------------------------------------------

    def _check_manager(self):
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only accounting managers may do this with DGII reports.")
            )

    def action_mark_sent(self):
        self._check_manager()
        for report in self:
            if report.state != "generated":
                raise UserError(
                    self.env._("Generate the report before marking it as sent.")
                )
            if report.error_count:
                raise UserError(
                    self.env._("A report with errors cannot be marked as sent.")
                )
            report.write(
                {
                    "state": "sent",
                    "sent_at": fields.Datetime.now(),
                    "sent_by_id": self.env.user.id,
                }
            )
        return True

    def action_new_version(self):
        self._check_manager()
        self.ensure_one()
        if self.state != "sent":
            raise UserError(self.env._("Only a sent report can get a new version."))
        latest = self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("format", "=", self.format),
                ("period", "=", self.period),
            ],
            order="version desc",
            limit=1,
        )
        report = self.create(
            {
                "company_id": self.company_id.id,
                "format": self.format,
                "period": self.period,
                "version": latest.version + 1,
                "previous_version_id": self.id,
            }
        )
        for line in self.manual_line_ids:
            line.copy({"report_id": report.id})
        return report._get_records_action()

    # ------------------------------------------------------------------
    # Navigation (R47, R79)
    # ------------------------------------------------------------------

    def action_download(self):
        """R79: always the stored file."""
        self.ensure_one()
        if not self.attachment_id:
            raise UserError(self.env._("This report has no file."))
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self.attachment_id.id}?download=true",
            "target": "self",
        }

    def action_open_rows(self):
        self.ensure_one()
        view = self.env.ref(f"l10n_do_dgii_formats.report_line_list_{self.format}")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Rows of %s", self.display_name),
            "res_model": "l10n_do_dgii.report.line",
            "views": [(view.id, "list"), (False, "form")],
            "domain": [("report_id", "=", self.id)],
            "context": {"default_report_id": self.id},
        }
