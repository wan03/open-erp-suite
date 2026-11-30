import base64
import csv
import io
import re
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..const import (
    DUE_DAY,
    FIRST_PERIOD,
    KINDS,
    STATES,
    box_definitions,
    layout_for,
)
from .return_closing import ClosingBuilder
from .return_compute import ReturnBuilder, derive

PERIOD_RE = re.compile(r"^\d{4}(0[1-9]|1[0-2])$")
# Fields a filed or closed return still accepts, from the module only (R9, R12).
INTERNAL = "l10n_do_dgii_returns_internal"


def _default_period():
    previous = date.today().replace(day=1) - relativedelta(months=1)
    return previous.strftime("%Y%m")


def period_last_day(period):
    first = date(int(period[:4]), int(period[4:]), 1)
    return first + relativedelta(months=1, days=-1)


class L10nDoDgiiReturn(models.Model):
    """R5-R14: one IT-1 or IR-17 of one company for one period and version."""

    _name = "l10n_do_dgii.return"
    _description = "DGII return"
    _inherit = ["mail.thread"]
    _order = "period desc, kind, version desc"
    _rec_names_search = ["name", "period"]

    _unique_version = models.Constraint(
        "UNIQUE(company_id, kind, period, version)",
        "This company already has this version of the return for this period.",
    )

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    company_vat = fields.Char(string="Company RNC", compute="_compute_company_vat")
    currency_id = fields.Many2one(related="company_id.currency_id", string="Currency")
    kind = fields.Selection(KINDS, required=True, default="it1")
    period = fields.Char(
        required=True,
        size=6,
        default=lambda self: _default_period(),
        help="Year and month, AAAAMM, for example 202608.",
    )
    layout = fields.Char(compute="_compute_layout", store=True)
    version = fields.Integer(default=1, required=True, readonly=True)
    declaration_type = fields.Selection(
        [("normal", "Normal"), ("rectification", "Rectificativa")],
        compute="_compute_declaration_type",
    )
    due_date = fields.Date(compute="_compute_due_date")
    state = fields.Selection(
        STATES, default="draft", required=True, readonly=True, tracking=True
    )
    computed_at = fields.Datetime(readonly=True)
    needs_compute = fields.Boolean(
        readonly=True,
        help="A manual box or entry changed since the last Compute: compute again "
        "to refresh the findings.",
    )
    filed_at = fields.Datetime(readonly=True)
    filed_by_id = fields.Many2one("res.users", string="Filed by", readonly=True)
    ofv_receipt_number = fields.Char(
        string="OFV receipt number",
        help="Number of the receipt DGII's Oficina Virtual gives for the filing.",
    )
    previous_version_id = fields.Many2one(
        "l10n_do_dgii.return", string="Previous version", readonly=True
    )
    box_ids = fields.One2many("l10n_do_dgii.return.box", "return_id", string="Boxes")
    # R7: the boxes of each form, for the view.
    anexo_box_ids = fields.One2many(
        "l10n_do_dgii.return.box",
        "return_id",
        string="Anexo A",
        domain=[("form", "=", "anexo")],
    )
    it1_box_ids = fields.One2many(
        "l10n_do_dgii.return.box",
        "return_id",
        string="IT-1 boxes",
        domain=[("form", "=", "it1")],
    )
    ir17_box_ids = fields.One2many(
        "l10n_do_dgii.return.box",
        "return_id",
        string="IR-17 boxes",
        domain=[("form", "=", "ir17")],
    )
    r9c_box_ids = fields.One2many(
        "l10n_do_dgii.return.box",
        "return_id",
        string="R9C boxes",
        domain=[("form", "=", "r9c")],
    )
    changed_box_ids = fields.One2many(
        "l10n_do_dgii.return.box",
        "return_id",
        string="Changes from the previous version",
        domain=[("differs", "=", True)],
    )
    entry_ids = fields.One2many(
        "l10n_do_dgii.return.entry", "return_id", string="Manual other operations"
    )
    finding_ids = fields.One2many(
        "l10n_do_dgii.return.finding", "return_id", string="Findings"
    )
    closing_move_id = fields.Many2one(
        "account.move", string="Closing entry", readonly=True, copy=False
    )
    reversed_closing_move_id = fields.Many2one(
        "account.move",
        string="Reversal of the previous closing entry",
        readonly=True,
        copy=False,
    )
    error_count = fields.Integer(string="Errors", compute="_compute_counts", store=True)
    warning_count = fields.Integer(
        string="Warnings", compute="_compute_counts", store=True
    )
    difference_count = fields.Integer(
        string="Changed boxes", compute="_compute_difference_count"
    )
    zero_message = fields.Char(compute="_compute_zero_message")
    itbis_explanation = fields.Char(
        string="ITBIS charged: explanation",
        readonly=True,
        help="Why the ITBIS charged of the ledger differs from IT-1 21 (R56); "
        "label of the closing entry's difference line.",
    )

    # ------------------------------------------------------------------
    # Computes and constraints
    # ------------------------------------------------------------------

    @api.depends("kind", "period", "version")
    def _compute_name(self):
        labels = {"it1": "IT-1", "ir17": "IR-17"}
        for ret in self:
            name = f"{labels.get(ret.kind, '')} {ret.period or ''}".strip()
            if ret.version and ret.version > 1:
                name = f"{name} v{ret.version}"
            ret.name = name

    @api.depends("company_id.vat")
    def _compute_company_vat(self):
        for ret in self:
            ret.company_vat = ret.company_id._l10n_do_dgii_vat()

    @api.depends("kind", "period")
    def _compute_layout(self):
        for ret in self:
            ret.layout = (
                layout_for(ret.kind, ret.period or "")
                if PERIOD_RE.match(ret.period or "")
                else False
            ) or False

    @api.depends("version")
    def _compute_declaration_type(self):
        for ret in self:
            ret.declaration_type = "rectification" if ret.version > 1 else "normal"

    @api.depends("kind", "period")
    def _compute_due_date(self):
        """R7: the 20th (IT-1) or the 10th (IR-17) of the month after P."""
        for ret in self:
            if not PERIOD_RE.match(ret.period or "") or not ret.kind:
                ret.due_date = False
                continue
            ret.due_date = period_last_day(ret.period) + relativedelta(
                days=DUE_DAY[ret.kind]
            )

    @api.depends("finding_ids.severity")
    def _compute_counts(self):
        for ret in self:
            severities = ret.finding_ids.mapped("severity")
            ret.error_count = severities.count("error")
            ret.warning_count = severities.count("warning")

    @api.depends("box_ids.differs")
    def _compute_difference_count(self):
        for ret in self:
            ret.difference_count = len(ret.box_ids.filtered("differs"))

    @api.depends("state", "box_ids.amount", "box_ids.quantity", "kind")
    def _compute_zero_message(self):
        """R13"""
        for ret in self:
            message = False
            if ret.state != "draft" and all(
                not box.amount and not box.quantity and not box.second_amount
                for box in ret.box_ids
            ):
                if ret.kind == "it1":
                    message = self.env._(
                        "Every box is zero. DGII takes an IT-1 without operations "
                        "through the Oficina Virtual's option for zero returns "
                        "(Declaraciones en Cero)."
                    )
                else:
                    message = self.env._(
                        "Every box is zero. DGII states that the IR-17 applies only "
                        "to companies that withheld income tax or owe the "
                        "complementary-benefits tax in the period."
                    )
            ret.zero_message = message

    @api.constrains("period")
    def _check_period(self):
        for ret in self:
            if not PERIOD_RE.match(ret.period or ""):
                raise ValidationError(
                    self.env._(
                        "The period must be written AAAAMM (year and month), for "
                        "example 202608."
                    )
                )

    @api.model
    def _check_new_return(self, vals):
        """R1, R3, R5: checked before the return is created."""
        company = self.env["res.company"].browse(vals.get("company_id")) or (
            self.env.company
        )
        missing = company._l10n_do_dgii_missing_conditions()
        if missing:
            raise UserError(
                self.env._(
                    "DGII returns cannot be created for %(company)s: %(missing)s.",
                    company=company.name,
                    missing="; ".join(missing),
                )
            )
        kind = vals.get("kind") or "it1"
        period = vals.get("period") or _default_period()
        if PERIOD_RE.match(period) and not layout_for(kind, period):
            raise UserError(
                self.env._(
                    "This module supports %(kind)s returns from period %(first)s.",
                    kind="IT-1" if kind == "it1" else "IR-17",
                    first=FIRST_PERIOD[kind],
                )
            )
        if self.search_count(
            [
                ("company_id", "=", company.id),
                ("kind", "=", kind),
                ("period", "=", period),
                ("state", "in", ("draft", "computed")),
            ]
        ):
            raise UserError(
                self.env._(
                    "A return of this kind for %(period)s that is not yet filed "
                    "already exists.",
                    period=period,
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_new_return(vals)
        returns = super().create(vals_list)
        returns._create_boxes()
        return returns

    def _create_boxes(self):
        values = []
        for ret in self:
            for sequence, definition in enumerate(
                box_definitions(ret.kind, ret.layout), start=1
            ):
                values.append(
                    {
                        "return_id": ret.id,
                        "sequence": sequence,
                        **{
                            key: value
                            for key, value in definition.items()
                            if key != "label_en"
                        },
                    }
                )
        self.env["l10n_do_dgii.return.box"].create(values)

    def write(self, vals):
        if not self.env.context.get(INTERNAL):
            if any(r.state in ("filed", "closed") for r in self):
                raise UserError(
                    self.env._("A filed DGII return cannot be changed.")
                )
            for name in ("company_id", "kind", "period", "version"):
                if name in vals and any(
                    (r[name].id if name == "company_id" else r[name]) != vals[name]
                    for r in self
                ):
                    raise UserError(
                        self.env._(
                            "Company, kind, period and version cannot be changed; "
                            "create a new return instead."
                        )
                    )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_filed(self):
        """R12"""
        if any(ret.state in ("filed", "closed") for ret in self):
            raise UserError(self.env._("A filed DGII return cannot be deleted."))

    def _check_editable(self):
        """R8, R12: manual boxes and entries change only while draft or
        computed."""
        if self.env.context.get(INTERNAL):
            return
        if any(ret.state not in ("draft", "computed") for ret in self):
            raise UserError(self.env._("A filed DGII return cannot be changed."))

    def _check_manager(self):
        """R68"""
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only accounting managers may do this with DGII returns.")
            )

    # ------------------------------------------------------------------
    # Compute (R6)
    # ------------------------------------------------------------------

    def action_compute(self):
        for ret in self:
            if ret.state not in ("draft", "computed"):
                raise UserError(
                    self.env._("A filed DGII return cannot be computed again.")
                )
            ret.with_context(**{INTERNAL: True})._compute_return()
        return True

    def _box_inputs(self):
        """The stored inputs of the formulas: computed parts and manual values."""
        return {
            box.code: {
                "cq": box.computed_quantity,
                "ca": box.computed_amount,
                "cs": box.computed_second,
                "ma": box.manual_amount,
                "ms": box.manual_second,
                "ov": box.overridden,
            }
            for box in self.box_ids
        }

    def _entry_inputs(self):
        return [
            {
                "sign": entry.sign,
                "class": int(entry.it1_class),
                "amount": entry.amount,
                "quantity": entry.quantity,
            }
            for entry in self.entry_ids
        ]

    def _apply_formulas(self):
        """R8, R17, Appendices A, B, D: every box value from the computed parts,
        the manual values and the manual entries."""
        self.ensure_one()
        derived = derive(
            self.kind, self.layout, self._box_inputs(), self._entry_inputs()
        )
        Box = self.env["l10n_do_dgii.return.box"].with_context(**{INTERNAL: True})
        for box in self.box_ids:
            value = derived["boxes"].get(box.code)
            if not value:
                continue
            new = {
                "quantity": value["quantity"],
                "amount": float(value["amount"]),
                "second_amount": float(value["second"]),
                "rate": float(value["rate"]),
                "value_hidden": value["hidden"],
            }
            if any(
                (box[key] != new[key])
                if not isinstance(new[key], float)
                else round(box[key] - new[key], 6) != 0
                for key in new
            ):
                Box.browse(box.id).write(new)
        return derived

    def _compute_return(self):
        self.ensure_one()
        builder = ReturnBuilder(self)
        builder.collect()
        Box = self.env["l10n_do_dgii.return.box"]
        self.box_ids.source_ids.unlink()
        sources = []
        by_code = {box.code: box for box in self.box_ids}
        for box in self.box_ids:
            value = builder.values.get(box.code) or {}
            box.write(
                {
                    "computed_quantity": value.get("cq", 0),
                    "computed_amount": float(value.get("ca", 0)),
                    "computed_second": float(value.get("cs", 0)),
                }
            )
        for code, items in builder.sources.items():
            box = by_code.get(code)
            if not box:
                continue
            for item in items.values():
                sources.append(
                    {
                        "box_id": box.id,
                        "move_id": item["move"].id,
                        "line_id": item["line"].id if item["line"] else False,
                        "amount": float(item["amount"]),
                        "base": float(item["base"]),
                        "tax_amount": float(item["tax_amount"]),
                    }
                )
        self.env["l10n_do_dgii.return.source"].create(sources)
        derived = self._apply_formulas()
        builder.check(derived)
        self.finding_ids.unlink()
        findings = []
        for finding in builder.findings:
            box = by_code.get(finding["box"]) if finding["box"] else Box
            record = finding["record"]
            findings.append(
                {
                    "return_id": self.id,
                    "box_id": box.id if box else False,
                    "severity": finding["severity"],
                    "message": finding["message"],
                    "record_ref": f"{record._name},{record.id}" if record else False,
                }
            )
        self.env["l10n_do_dgii.return.finding"].create(findings)
        self._store_differences()
        self.write(
            {
                "state": "computed",
                "computed_at": fields.Datetime.now(),
                "needs_compute": False,
                "itbis_explanation": builder.itbis_explanation or False,
            }
        )

    def _store_differences(self):
        """R11: boxes whose amount or quantity differs from the previous
        version."""
        previous = {
            box.code: box for box in self.previous_version_id.box_ids
        }
        for box in self.box_ids:
            before = previous.get(box.code)
            values = {
                "previous_amount": before.amount if before else 0.0,
                "previous_quantity": before.quantity if before else 0,
                "differs": bool(
                    before
                    and (
                        round(before.amount - box.amount, 2) != 0
                        or before.quantity != box.quantity
                        or round(before.second_amount - box.second_amount, 2) != 0
                    )
                ),
            }
            box.write(values)

    def _mark_needs_compute(self):
        """R8: a manual change refreshes the formulas at once; findings wait for
        Compute."""
        for ret in self:
            ret._apply_formulas()
            if ret.state == "computed" and not ret.needs_compute:
                ret.with_context(**{INTERNAL: True}).needs_compute = True

    # ------------------------------------------------------------------
    # Filing, closing and versions (R9-R11)
    # ------------------------------------------------------------------

    def action_mark_filed(self):
        self._check_manager()
        for ret in self:
            if ret.state != "computed":
                raise UserError(
                    self.env._("Compute the return before marking it as filed.")
                )
            if ret.needs_compute:
                raise UserError(
                    self.env._(
                        "A manual value changed since the last Compute: compute "
                        "the return again before filing it."
                    )
                )
            if ret.error_count:
                raise UserError(
                    self.env._("A return with errors cannot be marked as filed.")
                )
            ret.with_context(**{INTERNAL: True}).write(
                {
                    "state": "filed",
                    "filed_at": fields.Datetime.now(),
                    "filed_by_id": self.env.user.id,
                }
            )
        return True

    def action_post_closing(self):
        self._check_manager()
        for ret in self:
            if ret.state != "filed":
                raise UserError(
                    self.env._("Only a filed return gets a closing entry.")
                )
            if ret.closing_move_id:
                raise UserError(self.env._("This return already has a closing entry."))
            ClosingBuilder(ret).post()
        return True

    def action_new_version(self):
        self._check_manager()
        self.ensure_one()
        if self.state not in ("filed", "closed"):
            raise UserError(
                self.env._("Only a filed return can get a new version.")
            )
        latest = self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("kind", "=", self.kind),
                ("period", "=", self.period),
            ],
            order="version desc",
            limit=1,
        )
        ret = self.create(
            {
                "company_id": self.company_id.id,
                "kind": self.kind,
                "period": self.period,
                "version": latest.version + 1,
                "previous_version_id": self.id,
            }
        )
        previous = {box.code: box for box in self.box_ids}
        for box in ret.box_ids:
            before = previous.get(box.code)
            if before and (
                before.manual_amount
                or before.manual_second
                or before.overridden
                or before.counterpart_account_id
            ):
                box.write(
                    {
                        "manual_amount": before.manual_amount,
                        "manual_second": before.manual_second,
                        "overridden": before.overridden,
                        "counterpart_account_id": before.counterpart_account_id.id,
                    }
                )
        for entry in self.entry_ids:
            entry.copy({"return_id": ret.id})
        return ret._get_records_action()

    # ------------------------------------------------------------------
    # Output (R14)
    # ------------------------------------------------------------------

    def _csv_rows(self):
        self.ensure_one()
        header = [
            "section",
            "box",
            "column",
            "label_es",
            "label_en",
            "quantity",
            "amount",
            "second_amount",
            "rate",
        ]
        rows = [header]
        for box in self.box_ids.sorted("sequence"):
            rows.append(
                [
                    box.section,
                    str(box.number),
                    box.column or "",
                    box.label_es,
                    box.label_en,
                    str(box.quantity) if box.has_quantity else "",
                    "" if box.value_hidden else f"{box.amount:.2f}",
                    f"{box.second_amount:.2f}" if box.has_second else "",
                    f"{box.rate:.2f}" if box.has_rate else "",
                ]
            )
        return rows

    def action_export_csv(self):
        """R14: UTF-8, comma-separated, with a header row."""
        self.ensure_one()
        stream = io.StringIO()
        writer = csv.writer(stream, lineterminator="\r\n")
        writer.writerows(self._csv_rows())
        name = f"{self.name.replace(' ', '_')}.csv"
        attachment = self.env["ir.attachment"].create(
            {
                "name": name,
                "datas": base64.b64encode(stream.getvalue().encode("utf-8")),
                "mimetype": "text/csv",
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{attachment.id}?download=true",
            "target": "self",
        }

    def action_print(self):
        self.ensure_one()
        return self.env.ref("l10n_do_dgii_returns.action_report_return").report_action(
            self
        )

    def action_open_findings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Findings of %s", self.display_name),
            "res_model": "l10n_do_dgii.return.finding",
            "views": [(False, "list")],
            "domain": [("return_id", "=", self.id)],
        }

    def action_open_closing(self):
        self.ensure_one()
        return self.closing_move_id._get_records_action()

    def _period_last_day(self):
        self.ensure_one()
        return period_last_day(self.period)

    def _report_sections(self):
        """Boxes grouped by section, in the layout's order (R7, R14)."""
        self.ensure_one()
        groups = []
        for box in self.box_ids.sorted("sequence"):
            if not groups or groups[-1][0] != box.section:
                groups.append((box.section, []))
            groups[-1][1].append(box)
        return groups
