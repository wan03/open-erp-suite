# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Dated legal figures (section B of specs/l10n_do_payroll.md) on the parameters
of ``base_time_parameter``."""

import json
import logging

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .engine import check_scale, dec
from .figure_data import COMPANY_FIGURES, FIGURES

_logger = logging.getLogger(__name__)

STATES = [
    ("oficial", "Official"),
    ("provisional", "Provisional"),
    ("pendiente", "Pending"),
]
# Fields of a version that make its value: locked once a confirmed payslip used
# it (R15). Its review date and note may still change.
LOCKED_FIELDS = (
    "parameter_id",
    "date_from",
    "value",
    "value_reference",
    "l10n_do_date_to",
    "l10n_do_state",
    "l10n_do_source",
)
LOADING = "l10n_do_payroll_loading"


def format_day(day):
    """Dates in messages, as Dominicans write them (Appendix D)."""
    return day.strftime("%d/%m/%Y")


class BaseTimeParameter(models.Model):
    _inherit = "base.time.parameter"

    l10n_do_figure = fields.Boolean(
        string="Dominican legal figure",
        help="A legal figure of Dominican payroll: each version needs a source, "
        "and only payroll managers change it.",
    )
    l10n_do_scale = fields.Boolean(
        string="Tax scale",
        help="The value is an income tax scale, entered one row per bracket.",
    )

    # Lookup (R11, R104) ----------------------------------------------------------

    @api.model
    def _l10n_do_candidates(self, code, company):
        """The parameters with this code that a company may use: its own first,
        then the shared one (R9)."""
        parameters = (
            self.sudo()
            .with_context(active_test=False)
            .search(
                [("code", "=", code), ("company_id", "in", [company.id, False])],
                order="id",
            )
        )
        return parameters.sorted(lambda p: (not p.company_id, p.id))

    @api.model
    def l10n_do_lookup(self, code, date, company=None):
        """The figure ``code`` for ``company`` on ``date``, as R11 states it.

        Returns a dict with ``value`` (None when the figure cannot be used),
        ``version``, ``name``, ``errors`` (D-E2, D-E3) and ``warnings``
        ((code, message) of D-W1 and D-W2). Never falls back to zero, to an
        older version or to another figure."""
        company = company or self.env.company
        result = {
            "value": None,
            "version": self.env["base.time.parameter.version"],
            "name": code,
            "errors": [],
            "warnings": [],
        }
        version = self.env["base.time.parameter.version"]
        for parameter in self._l10n_do_candidates(code, company):
            version = parameter._get_version(date)
            if version:
                break
        candidates = self._l10n_do_candidates(code, company)
        name = (version.parameter_id or candidates[:1]).name or code
        result["name"] = name
        missing = self.env._(
            "The figure «%(name)s» (%(code)s) in force on %(date)s is missing. A "
            "payroll administrator can add it, with its source, in Payroll › "
            "Configuration › Legal figures.",
            name=name,
            code=code,
            date=format_day(date),
        )
        if not version or (
            version.l10n_do_date_to and version.l10n_do_date_to < date
        ):
            result["errors"].append(missing)
            return result
        result["version"] = version
        if version.l10n_do_state == "pendiente":
            result["errors"].append(
                self.env._(
                    "The figure «%(name)s» (%(code)s) from %(date)s is waiting to be "
                    "published (%(src)s). Enter the published value before "
                    "computing this payslip.",
                    name=name,
                    code=code,
                    date=format_day(version.date_from),
                    src=version.l10n_do_source or "",
                )
            )
            return result
        try:
            result["value"] = version.parameter_id._get(date)
        except ValueError:
            result["errors"].append(missing)
            return result
        if version.l10n_do_state == "provisional":
            result["warnings"].append(
                (
                    "D-W1",
                    self.env._(
                        "A provisional figure was used: «%(name)s» from %(date)s "
                        "(%(src)s). Check whether the final figure has been "
                        "published.",
                        name=name,
                        date=format_day(version.date_from),
                        src=version.l10n_do_source or "",
                    ),
                )
            )
        if version.l10n_do_review_date and date >= version.l10n_do_review_date:
            result["warnings"].append(
                (
                    "D-W2",
                    self.env._(
                        "The figure «%(name)s» has not been reviewed since "
                        "%(date)s. Check that it is still in force.",
                        name=name,
                        date=format_day(version.date_from),
                    ),
                )
            )
        return result

    @api.model
    def l10n_do_get_figure(self, code, date, company=None, collector=None):
        """The value of figure ``code`` on ``date`` (R11, R104).

        With a ``collector``, a missing figure is recorded in it and the result is
        None, so that the computation can name every missing item at once (R13);
        warnings go to the collector too. Without one, a missing figure raises."""
        result = self.l10n_do_lookup(code, date, company)
        if collector is None:
            if result["errors"]:
                raise UserError("\n".join(result["errors"]))
            return result["value"]
        for message in result["errors"]:
            collector.error(message)
        for warning_code, message in result["warnings"]:
            collector.warning(warning_code, message)
        if result["version"] and not result["errors"]:
            collector.figures[code] = result["version"]
        return result["value"]

    # Company figures (R9, R29-R31) -------------------------------------------------

    @api.model
    def l10n_do_company_figure(self, company, code):
        """The company's own parameter for ``code``, created when missing."""
        parameter = self.sudo().search(
            [("code", "=", code), ("company_id", "=", company.id)], limit=1
        )
        if not parameter:
            name, value_type = COMPANY_FIGURES.get(code, (code, "float"))
            shared = self.sudo().search(
                [("code", "=", code), ("company_id", "=", False)], limit=1
            )
            parameter = self.sudo().create(
                {
                    "name": shared.name or name,
                    "code": code,
                    "type": shared.type or value_type,
                    "company_id": company.id,
                    "country_id": self.env.ref("base.do").id,
                    "l10n_do_figure": True,
                }
            )
        return parameter

    @api.model
    def l10n_do_set_company_figure(self, company, code, value, start, source, **extra):
        """Add a version of a company figure from ``start`` (R29-R31)."""
        parameter = self.l10n_do_company_figure(company, code)
        values = {
            "parameter_id": parameter.id,
            "date_from": start,
            "value": parameter._l10n_do_format_value(value),
            "l10n_do_source": source,
        }
        values.update(extra)
        return self.env["base.time.parameter.version"].create(values)

    def _l10n_do_format_value(self, value):
        self.ensure_one()
        if value is False or value is None:
            return False
        if self.type == "float":
            return str(float(value))
        if self.type == "integer":
            return str(int(value))
        if self.type == "json" and not isinstance(value, str):
            return json.dumps(value)
        return str(value)

    # Shipped figures (R17) ----------------------------------------------------------

    @api.model
    def _l10n_do_load_figures(self):
        """Add the figures of Appendix A that are missing. A version that exists
        on a shipped start date is never changed; when a user made it, the log
        says so."""
        Version = self.env["base.time.parameter.version"].with_context(
            **{LOADING: True}
        )
        country = self.env.ref("base.do")
        for code, (name, value_type, versions) in FIGURES.items():
            parameter = self.with_context(active_test=False).search(
                [("code", "=", code), ("company_id", "=", False)], limit=1
            )
            if not parameter:
                parameter = self.create(
                    {
                        "name": name,
                        "code": code,
                        "type": value_type,
                        "company_id": False,
                        "country_id": country.id,
                        "l10n_do_figure": True,
                        "l10n_do_scale": code == "DO_ISR_ESCALA",
                    }
                )
            for data in versions:
                existing = parameter.version_ids.filtered(
                    lambda v, data=data: v.date_from
                    == fields.Date.to_date(data["date_from"])
                )
                if existing:
                    if not existing.l10n_do_shipped:
                        _logger.warning(
                            "Figure %s: a version from %s entered by a user is kept; "
                            "the shipped one was not loaded.",
                            code,
                            data["date_from"],
                        )
                    continue
                Version.create(
                    {
                        "parameter_id": parameter.id,
                        "date_from": data["date_from"],
                        "l10n_do_date_to": data.get("date_to") or False,
                        "value": parameter._l10n_do_format_value(data["value"]),
                        "l10n_do_state": data["state"],
                        "l10n_do_source": data["source"],
                        "l10n_do_review_date": data["review"],
                        "l10n_do_shipped": True,
                    }
                )


class BaseTimeParameterVersion(models.Model):
    _inherit = "base.time.parameter.version"

    l10n_do_figure = fields.Boolean(related="parameter_id.l10n_do_figure")
    l10n_do_scale = fields.Boolean(related="parameter_id.l10n_do_scale")
    parameter_name = fields.Char(related="parameter_id.name", string="Figure")
    l10n_do_date_to = fields.Date(
        string="Valid until",
        help="Leave empty when the figure stays until a new version replaces it. "
        "Yearly figures end on 31 December, so that a later payslip never takes "
        "them silently.",
    )
    l10n_do_state = fields.Selection(
        STATES,
        string="State",
        default="oficial",
        required=True,
        help="Official: published by the authority. Provisional: expected to "
        "change; used with a warning. Pending: a change is known but its value is "
        "not published; payslips that need it stop.",
    )
    l10n_do_source = fields.Char(
        string="Source", help="The publication the value comes from."
    )
    l10n_do_source_url = fields.Char(string="Source URL")
    l10n_do_review_date = fields.Date(
        string="Review from",
        help="Payslips from this date on warn that the figure should be checked.",
    )
    l10n_do_note = fields.Text(string="Note")
    l10n_do_shipped = fields.Boolean(string="Shipped", readonly=True, copy=False)
    l10n_do_bracket_ids = fields.One2many(
        "l10n_do.payroll.isr.bracket", "version_id", string="Brackets", copy=True
    )
    l10n_do_payslip_count = fields.Integer(
        string="Confirmed payslips",
        compute="_compute_l10n_do_payslip_count",
        help="Confirmed payslips that used this version.",
    )
    l10n_do_affected_payslip_count = fields.Integer(
        string="Confirmed payslips in later periods",
        compute="_compute_l10n_do_affected_payslip_count",
    )

    def _compute_l10n_do_payslip_count(self):
        counts = dict.fromkeys(self.ids, 0)
        if self.ids:
            groups = (
                self.env["l10n_do.payroll.payslip.figure"]
                .sudo()
                ._read_group(
                    [("version_id", "in", self.ids), ("payslip_id.state", "=", "done")],
                    ["version_id"],
                    ["payslip_id:count_distinct"],
                )
            )
            counts.update({version.id: count for version, count in groups})
        for version in self:
            version.l10n_do_payslip_count = counts.get(version.id, 0)

    def _l10n_do_affected_payslips(self):
        """Confirmed payslips of periods ending on or after this version's start
        that used a figure with this code (R16)."""
        self.ensure_one()
        if not self.code or not self.date_from:
            return self.env["hr.payslip"]
        domain = [
            ("state", "=", "done"),
            ("date_to", ">=", self.date_from),
            ("l10n_do_figure_ids.code", "=", self.code),
        ]
        if self.company_id:
            domain.append(("company_id", "=", self.company_id.id))
        return self.env["hr.payslip"].sudo().search(domain)

    @api.depends("date_from", "code")
    def _compute_l10n_do_affected_payslip_count(self):
        for version in self:
            version.l10n_do_affected_payslip_count = len(
                version._l10n_do_affected_payslips()
            )

    def action_l10n_do_affected_payslips(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Confirmed payslips"),
            "res_model": "hr.payslip",
            "view_mode": "list,form",
            "domain": [("id", "in", self._l10n_do_affected_payslips().ids)],
        }

    @api.onchange("date_from")
    def _onchange_l10n_do_date_from(self):
        if self.l10n_do_figure and self.l10n_do_affected_payslip_count:
            return {
                "warning": {
                    "title": self.env._("Confirmed payslips"),
                    "message": self.env._(
                        "%(count)s confirmed payslips of periods ending on or "
                        "after this date used this figure. They will not change; "
                        "correct them if needed.",
                        count=self.l10n_do_affected_payslip_count,
                    ),
                }
            }

    # Checks -----------------------------------------------------------------------

    @api.constrains("value", "l10n_do_state", "l10n_do_source", "parameter_id")
    def _check_l10n_do_figure(self):
        for version in self.filtered("l10n_do_figure"):
            if not version.l10n_do_source:
                raise ValidationError(
                    self.env._(
                        "Each version of a legal figure needs its source (%(code)s).",
                        code=version.code,
                    )
                )
            if version.l10n_do_state == "pendiente":
                if version.value:
                    raise ValidationError(
                        self.env._(
                            "A pending version has no value yet (%(code)s).",
                            code=version.code,
                        )
                    )
                continue
            if not version._l10n_do_value_ok():
                raise ValidationError(
                    self.env._(
                        "The value «%(value)s» is not valid for the figure "
                        "%(code)s.",
                        value=version.value or "",
                        code=version.code,
                    )
                )

    def _l10n_do_value_ok(self):
        self.ensure_one()
        value = self.value
        if not value:
            return False
        value_type = self.parameter_id.type
        try:
            if value_type in ("float", "integer"):
                float(value)
            elif value_type == "json":
                data = json.loads(value)
                if self.l10n_do_scale and check_scale(data):
                    return False
        except ValueError:
            return False
        return True

    def _l10n_do_check_manager(self):
        """Only payroll managers change legal figures (R14)."""
        if self.env.su or self.env.context.get(LOADING):
            return
        if self.filtered("l10n_do_figure") and not self.env.user.has_group(
            "payroll.group_payroll_manager"
        ):
            raise AccessError(
                self.env._("Only payroll managers can change legal figures.")
            )

    def _l10n_do_check_unused(self, values=None):
        """R15: a version a confirmed payslip used keeps its value."""
        for version in self:
            if values is not None and not version._l10n_do_changes(values):
                continue
            count = version.l10n_do_payslip_count
            if count:
                raise UserError(
                    self.env._(
                        "This version of «%(name)s» was used by %(count)s confirmed "
                        "payslips and cannot be changed or deleted. Add a new "
                        "version and correct the payslips instead.",
                        name=version.parameter_id.name,
                        count=count,
                    )
                )

    def _l10n_do_changes(self, values):
        """Whether ``values`` change a locked field of this version."""
        self.ensure_one()
        for name in LOCKED_FIELDS:
            if name not in values:
                continue
            field = self._fields[name]
            new = values[name]
            old = self[name]
            if field.type == "many2one":
                old = old.id
            elif field.type == "date":
                new = fields.Date.to_date(new)
            if (new or False) != (old or False):
                return True
        return False

    # CRUD -------------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        versions = super().create(vals_list)
        versions._l10n_do_check_manager()
        for version, vals in zip(versions, vals_list, strict=True):
            if version.l10n_do_scale:
                if vals.get("l10n_do_bracket_ids"):
                    version._l10n_do_brackets_to_value()
                elif version.value:
                    version._l10n_do_value_to_brackets()
        return versions

    def write(self, vals):
        self._l10n_do_check_manager()
        self._l10n_do_check_unused(vals)
        res = super().write(vals)
        if "value" in vals and not self.env.context.get("l10n_do_scale_sync"):
            for version in self.filtered("l10n_do_scale"):
                version._l10n_do_value_to_brackets()
        return res

    def unlink(self):
        self._l10n_do_check_manager()
        self._l10n_do_check_unused()
        return super().unlink()

    # ISR scale (R14, Appendix B) ----------------------------------------------------

    def _l10n_do_brackets_to_value(self):
        """Store the rows as the JSON value of Appendix B, after checking them."""
        for version in self:
            rows = version.l10n_do_bracket_ids.sorted(lambda b: (b.sequence, b.id))
            scale = [
                {
                    "desde": row.amount_from,
                    "hasta": row.amount_to or None,
                    "fijo": row.fixed_amount,
                    "tasa": float(dec(row.rate) / 100),
                    "sobre": row.amount_over,
                }
                for row in rows
            ]
            problems = check_scale(scale)
            if problems:
                raise ValidationError(
                    self.env._(
                        "The brackets of the scale must be ascending, each one "
                        "starting where the previous one ends, and only the last "
                        "one without a top."
                    )
                )
            for bracket in scale:
                del bracket["desde"]
                for key in ("hasta", "fijo", "sobre"):
                    if bracket[key] is not None:
                        bracket[key] = float(bracket[key])
            version.with_context(l10n_do_scale_sync=True).write(
                {"value": json.dumps(scale)}
            )

    def _l10n_do_value_to_brackets(self):
        """Rows from the JSON value, when the value was set directly."""
        for version in self:
            try:
                scale = json.loads(version.value or "[]")
            except ValueError:
                continue
            rows = []
            previous = 0.0
            for sequence, bracket in enumerate(scale, start=1):
                rows.append(
                    (
                        0,
                        0,
                        {
                            "sequence": sequence,
                            "amount_from": previous,
                            "amount_to": bracket.get("hasta") or 0.0,
                            "fixed_amount": bracket.get("fijo") or 0.0,
                            "rate": float(dec(bracket.get("tasa") or 0) * 100),
                            "amount_over": bracket.get("sobre") or 0.0,
                        },
                    )
                )
                previous = bracket.get("hasta") or 0.0
            version.with_context(l10n_do_scale_sync=True).write(
                {"l10n_do_bracket_ids": [(5, 0, 0)] + rows}
            )

    def _l10n_do_snapshot_values(self):
        """What a payslip keeps of the version it used (R18)."""
        self.ensure_one()
        return {
            "version_id": self.id,
            "code": self.code,
            "name": self.parameter_id.name,
            "value": self.value or "",
            "date_from": self.date_from,
            "state": self.l10n_do_state,
            "source": self.l10n_do_source or "",
        }


class IsrBracket(models.Model):
    _name = "l10n_do.payroll.isr.bracket"
    _description = "ISR scale bracket"
    _order = "version_id, sequence, id"

    version_id = fields.Many2one(
        "base.time.parameter.version", required=True, ondelete="cascade", index=True
    )
    sequence = fields.Integer(default=10)
    amount_from = fields.Float(string="From", digits="Payroll")
    amount_to = fields.Float(
        string="To", digits="Payroll", help="Leave at zero for the last bracket."
    )
    fixed_amount = fields.Float(string="Fixed amount", digits="Payroll")
    rate = fields.Float(string="Rate (%)", digits=(16, 4))
    amount_over = fields.Float(
        string="Over",
        digits="Payroll",
        help="The rate applies to the income above this amount.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        brackets = super().create(vals_list)
        if not self.env.context.get("l10n_do_scale_sync"):
            brackets.version_id._l10n_do_brackets_to_value()
        return brackets

    def write(self, vals):
        res = super().write(vals)
        if not self.env.context.get("l10n_do_scale_sync"):
            self.version_id._l10n_do_brackets_to_value()
        return res

    def unlink(self):
        versions = self.version_id
        res = super().unlink()
        if not self.env.context.get("l10n_do_scale_sync"):
            versions.exists()._l10n_do_brackets_to_value()
        return res
