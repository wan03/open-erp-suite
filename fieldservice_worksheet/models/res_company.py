# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

RETENTION_CHOICES = [
    ("10", "10 years"),
    ("custom", "Another period, under the rule your adviser names"),
]
RETENTION_FIELDS = (
    "fsm_worksheet_retention",
    "fsm_worksheet_retention_years",
    "fsm_worksheet_retention_norm",
)


class ResCompany(models.Model):
    _inherit = "res.company"

    # Legal choice L1 (R33). No default: the business chooses (R32).
    fsm_worksheet_retention = fields.Selection(
        RETENTION_CHOICES,
        string="Minimum retention of worksheets",
    )
    fsm_worksheet_retention_years = fields.Integer(string="Retention Years")
    fsm_worksheet_retention_norm = fields.Char(
        string="Rule setting the retention period", size=200
    )
    fsm_photo_notice = fields.Text(
        string="Photo notice",
        translate=True,
        help="Shown above each photo question on the technician's phone. "
        "Empty: the standard notice.",
    )

    def _fsm_photo_notice_text(self):
        """Section 2.2: the company's photo notice, or the standard one in
        the current language."""
        self.ensure_one()
        return self.fsm_photo_notice or self.env._(
            "Photograph only the equipment and the work done. Keep people and "
            "personal documents out of the picture."
        )

    @api.constrains(*RETENTION_FIELDS)
    def _check_fsm_worksheet_retention(self):
        """R33: «custom» needs the years (1-50) and the rule."""
        for company in self:
            if company.fsm_worksheet_retention != "custom":
                continue
            if not (
                company.fsm_worksheet_retention_years
                and (company.fsm_worksheet_retention_norm or "").strip()
            ):
                raise ValidationError(
                    self.env._("Give the years and the rule that sets the period.")
                )
            if not 1 <= company.fsm_worksheet_retention_years <= 50:
                raise ValidationError(
                    self.env._("The retention years must be between 1 and 50.")
                )

    def _fsm_worksheet_retention_years(self):
        """R29: the years of L1, or 0 while it is empty."""
        self.ensure_one()
        if self.fsm_worksheet_retention == "10":
            return 10
        if self.fsm_worksheet_retention == "custom":
            return self.fsm_worksheet_retention_years
        return 0

    # Legal decisions (R34) --------------------------------------------------

    def _fsm_legal_settings(self):
        """The legal choices whose changes are kept as decisions (R34):
        ``{setting: {"fields": [...], "sources": {value: text}}}``. The
        first field is the choice itself; the others are its details.
        ``fieldservice_worker_day`` adds L2 and L3."""
        return {
            "fsm_worksheet_retention": {
                "fields": list(RETENTION_FIELDS),
                "sources": {
                    "10": self.env._(
                        "Law 11-92, art. 50, item h (as amended by Law 495-06): "
                        "documents about the taxpayer's operations."
                    ),
                    "custom": self.env._(
                        "Law 172-13, art. 5, items 2 and 8: data adequate, "
                        "relevant and not excessive for their purpose."
                    ),
                },
            },
        }

    def _fsm_legal_display(self, setting, spec):
        """The current choice as text, with its details."""
        self.ensure_one()
        value = self[setting]
        if not value:
            return ""
        label = dict(self._fields[setting]._description_selection(self.env))[value]
        if setting == "fsm_worksheet_retention" and value == "custom":
            return self.env._(
                "%(choice)s: %(years)s years, rule: %(rule)s",
                choice=label,
                years=self.fsm_worksheet_retention_years,
                rule=self.fsm_worksheet_retention_norm or "",
            )
        return label

    def write(self, vals):
        settings = {
            setting: spec
            for setting, spec in self._fsm_legal_settings().items()
            if set(spec["fields"]) & set(vals)
        }
        if not settings:
            return super().write(vals)
        before = {
            (company.id, setting): (
                tuple(company[name] for name in spec["fields"]),
                company[setting],
                company._fsm_legal_display(setting, spec),
            )
            for company in self
            for setting, spec in settings.items()
        }
        result = super().write(vals)
        decisions = []
        now = fields.Datetime.now()
        note = self.env.context.get("fsm_legal_decision_note") or False
        for company in self:
            for setting, spec in settings.items():
                old_values, old_value, old_display = before[(company.id, setting)]
                if tuple(company[name] for name in spec["fields"]) == old_values:
                    continue
                new_value = company[setting]
                decisions.append(
                    {
                        "company_id": company.id,
                        "setting": setting,
                        "old_value": old_value or False,
                        "new_value": new_value or False,
                        "old_display": old_display,
                        "new_display": company._fsm_legal_display(setting, spec),
                        "sources_text": spec["sources"].get(new_value, ""),
                        "user_id": self.env.uid,
                        "date": now,
                        "note": note,
                    }
                )
        if decisions:
            self.env["fsm.legal.decision"].sudo().create(decisions)
        return result
