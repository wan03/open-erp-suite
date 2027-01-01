# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R82-R85 of specs/l10n_do_payroll_filings.md: a row of a Ministry of Labour
list, with the columns of Appendix E. Calcular proposes the rows; while the list
is a draft a payroll officer leaves rows out, adds and edits them, and each
change by hand records who made it (as R39)."""

from odoo import api, fields, models

from odoo.addons.l10n_do_payroll_tss.models.filing import is_internal

from . import dgt_format as dfmt

CHANGE_TYPES = [
    ("ingreso", "Hire"),
    ("modificacion", "Change"),
    ("salida", "Exit"),
]
CHANGED_ITEMS = [
    ("salario", "Salary"),
    ("ocupacion", "Occupation and position"),
    ("turno", "Shift"),
    ("traslado", "Transfer"),
]
ID_TYPES = [("C", "Cédula"), ("N", "NSS"), ("P", "Passport")]
# The columns a person may change by hand (R85, as R39).
EDITABLE = {
    "excluded",
    "employee_id",
    "change_type",
    "date_move",
    "changed_item",
    "old_value",
    "new_value",
    "id_type",
    "id_number",
    "worker_name",
    "nationality",
    "sex",
    "education",
    "disability",
    "wage",
    "service_start",
    "occupation_code",
    "occupation_name",
    "vacation_from",
    "vacation_to",
    "shift_code",
    "establishment_code",
    "date_from",
    "date_to",
}
DATE_FIELDS = {
    "date_move",
    "service_start",
    "vacation_from",
    "vacation_to",
    "date_from",
    "date_to",
}


class PayrollDgtLine(models.Model):
    _name = "l10n_do.payroll.dgt.line"
    _inherit = ["l10n_do.payroll.filing.part"]
    _description = "Row of a Ministry of Labour list"
    _order = "filing_id, sequence, id"

    filing_id = fields.Many2one(
        "l10n_do.payroll.filing", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="filing_id.company_id", store=True)
    kind = fields.Selection(related="filing_id.kind")
    sequence = fields.Integer(default=100)
    excluded = fields.Boolean(
        string="Left out", help="A row left out is in neither the PDF nor the XLSX."
    )
    employee_id = fields.Many2one("hr.employee", required=True, index=True)
    version_id = fields.Many2one("hr.version", readonly=True)
    job_id = fields.Many2one("hr.job", string="Job position", readonly=True)
    calendar_id = fields.Many2one(
        "resource.calendar", string="Working schedule", readonly=True
    )
    work_location_id = fields.Many2one("hr.work.location", readonly=True)
    change_type = fields.Selection(CHANGE_TYPES, string="Type of change")
    date_move = fields.Date(string="Date of the change")
    changed_item = fields.Selection(CHANGED_ITEMS, string="Item that changes")
    old_value = fields.Char()
    new_value = fields.Char()
    id_type = fields.Selection(ID_TYPES, string="Document type")
    id_number = fields.Char(string="Document number")
    worker_name = fields.Char(string="Name")
    nationality = fields.Char()
    sex = fields.Char()
    education = fields.Char(string="Education level")
    disability = fields.Char()
    wage = fields.Float(string="Salary", digits=(16, 2))
    service_start = fields.Date(string="Start date")
    occupation_code = fields.Char()
    occupation_name = fields.Char(string="Occupation description")
    vacation_from = fields.Date()
    vacation_to = fields.Date()
    vacation_count = fields.Integer(
        string="Vacation periods in the year", readonly=True
    )
    shift_code = fields.Char(string="Shift ID")
    establishment_code = fields.Char(string="Establishment ID")
    date_from = fields.Date(string="From")
    date_to = fields.Date(string="To")
    proposed_values = fields.Json(readonly=True)
    changed_by_id = fields.Many2one("res.users", string="Changed by", readonly=True)
    changed_at = fields.Datetime(string="Changed on", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """R85: a row a person adds takes the employee's values on the list's
        date for every column not typed, and records who added it."""
        if not is_internal(self.env):
            Filing = self.env["l10n_do.payroll.filing"]
            for vals in vals_list:
                filing = Filing.browse(vals.get("filing_id"))
                employee = self.env["hr.employee"].browse(vals.get("employee_id"))
                if filing and employee:
                    proposed = filing.sudo()._l10n_do_dgt_person_values(employee)
                    typed = {key: value for key, value in vals.items() if value}
                    vals.update(dict(proposed, **typed))
                vals.update(
                    changed_by_id=self.env.user.id, changed_at=fields.Datetime.now()
                )
        return super().create(vals_list)

    def write(self, vals):
        """R85: a change by hand records who made it and when."""
        if not is_internal(self.env) and set(vals) & EDITABLE:
            vals = dict(
                vals, changed_by_id=self.env.user.id, changed_at=fields.Datetime.now()
            )
        return super().write(vals)

    # What the list shows (Appendix E) -----------------------------------------

    def _l10n_do_value(self, key):
        """The text of a column, as the list writes it."""
        self.ensure_one()
        env = self.env
        if key == "novelty":
            if self.kind == "DGT3":
                return dict(self._fields["change_type"]._description_selection(env))[
                    "ingreso"
                ]
            key = "change_type"
        value = self[key]
        if key in ("change_type", "changed_item"):
            labels = dict(self._fields[key]._description_selection(env))
            return labels.get(value, "") if value else ""
        if key == "disability":
            return value or env._("None")
        if key == "wage":
            return dfmt.salary(value)
        if key in DATE_FIELDS:
            return dfmt.day(value)
        return value or ""

    def _l10n_do_columns(self):
        """(header, text) of each column of the row's list."""
        self.ensure_one()
        return [
            (header, self._l10n_do_value(key))
            for key, header in dfmt.columns(self.env, self.kind)
        ]
