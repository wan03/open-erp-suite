# Author Copyright (C) 2022 Nimarosa (Nicolas Rodriguez) (<nicolasrsande@gmail.com>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import json
from datetime import datetime

from odoo import api, fields, models
from odoo.exceptions import UserError


class TimeParameter(models.Model):
    _name = "base.time.parameter"
    _description = "Time Parameter"

    name = fields.Char(string="Parameter Name")
    code = fields.Char()
    description = fields.Text()
    company_id = fields.Many2one(
        "res.company",
        default=lambda self: self.env.company,
    )
    country_id = fields.Many2one(
        "res.country",
        default=lambda self: self.env.company.country_id,
    )
    model_id = fields.Many2one(
        "ir.model",
        help="Filter by model (e.g. hr.payslip)",
    )
    type = fields.Selection(
        [
            ("boolean", "Boolean (True/False)"),
            ("date", "Date"),
            ("float", "Floating point number"),
            ("integer", "Integer number"),
            ("json", "JSON"),
            ("record", "Record"),
            ("string", "Text"),
        ],
        required=True,
        default="float",
        index=True,
    )
    record_model = fields.Selection([])
    version_ids = fields.One2many(
        "base.time.parameter.version", "parameter_id", string=("Versions")
    )

    @api.model
    def _get_from_model_code_date(
        self,
        model_name,
        code,
        date=None,
        raise_if_not_found=True,
        get="value",
        company=None,
    ):
        """Return the value of parameter ``code`` in force on ``date``.

        The parameters of ``company`` (default: the current company) come before
        the shared ones (no company), and those of ``model_name`` before those of
        every model. The first one with a version in force on the date gives the
        value. A value of zero or false is a value: when no version is in force,
        the result is None or, by default, an error.
        """
        company = company or self.env.company
        if not date:
            date = fields.Date.today()
        model = self.env["ir.model"]._get(model_name)
        domain = [
            ("company_id", "in", (company.id, False)),
            ("model_id", "in", (model.id, False)),
            "|",
            ("code", "=", code),
            "&",
            ("code", "=", False),
            ("name", "=", code),
        ]
        parameters = self.search(domain).sorted(
            lambda p: (not p.company_id, not p.model_id, not p.code, p.id)
        )
        for parameter in parameters:
            if parameter._get_version(date):
                return parameter._get(date, get=get)
        if not raise_if_not_found:
            return None
        raise UserError(
            self.env._(
                "The parameter '%(code)s' has no value on %(date)s for the company "
                "%(company)s. Add a version that starts on or before that date.",
                code=code,
                date=date,
                company=company.display_name,
            )
        )

    def _get_version(self, date):
        """The version of this parameter in force on ``date``, if any."""
        self.ensure_one()
        return self.version_ids.filtered(lambda v: v.date_from <= date).sorted(
            key=lambda v: v.date_from, reverse=True
        )[:1]

    def _get(self, date=None, get="value"):
        self.ensure_one()
        if not date:
            date = fields.Date.today()
        version = self._get_version(date)
        if not version:
            return False
        if get == "value":
            if self.type == "boolean":
                return version.value == "True" and True or False
            elif self.type == "date":
                return datetime.strptime(version.value, "%Y-%m-%d").date()
            elif self.type == "float":
                return float(version.value)
            elif self.type == "integer":
                return int(version.value)
            elif self.type == "json":
                return json.loads(version.value)
            elif self.type == "reference":
                return version.value_reference
            elif self.type == "reference_id":
                return version.value_reference and version.value_reference.id or 0
            elif self.type == "string":
                return version.value
        elif get == "date":
            return version.date_from

    _unique = models.Constraint(
        "unique (code, company_id)",
        "Two time parameters cannot have the same code.",
    )
