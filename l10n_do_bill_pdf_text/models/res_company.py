from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..const import (
    DEFAULT_NON_EXPIRING,
    DEFAULT_RATES,
    P1_VALUES,
    P2_VALUES,
    P3_VALUES,
    PURCHASE_KINDS,
    SETTING_FIELDS,
)

SETTING_VALUE_FIELDS = tuple(SETTING_FIELDS.values())
# R4: what an accounting manager may change through the settings form.
MANAGER_FIELDS = (
    "l10n_do_bill_enabled",
    "l10n_do_bill_purchase_kind",
    "l10n_do_bill_non_expiring_types",
    *SETTING_VALUE_FIELDS,
)


class ResCompany(models.Model):
    _inherit = "res.company"

    # R2.1 (our design)
    l10n_do_bill_enabled = fields.Boolean(
        string="Read vendor bills from PDF files",
        help="Files uploaded on the vendor bills, e-mailed to a purchase journal or "
        "posted on an empty draft bill are read on this server, and the values "
        "found are proposed for a person to confirm.",
    )
    # R3.1
    l10n_do_bill_purchase_kind = fields.Selection(
        PURCHASE_KINDS,
        string="Default kind of purchase for read bills",
        default="services",
    )
    # R43.2
    l10n_do_bill_non_expiring_types = fields.Char(
        string="Fiscal types whose sequences do not expire",
        default=DEFAULT_NON_EXPIRING,
    )
    # R52-R54: the legal settings, with who chose each value and when. No
    # default (R50.1).
    l10n_do_bill_p1_printout = fields.Selection(
        P1_VALUES, string="e-CF printouts whose XML has not arrived"
    )
    l10n_do_bill_p1_printout_by_id = fields.Many2one(
        "res.users", string="Printouts setting chosen by"
    )
    l10n_do_bill_p1_printout_at = fields.Datetime(string="Printouts setting chosen at")
    l10n_do_bill_p2_expired = fields.Selection(
        P2_VALUES, string="NCF issued after its sequence expired"
    )
    l10n_do_bill_p2_expired_by_id = fields.Many2one(
        "res.users", string="Expired NCF setting chosen by"
    )
    l10n_do_bill_p2_expired_at = fields.Datetime(string="Expired NCF setting chosen at")
    l10n_do_bill_p3_check_record = fields.Selection(
        P3_VALUES, string="Record of the DGII validity check"
    )
    l10n_do_bill_p3_check_record_by_id = fields.Many2one(
        "res.users", string="DGII check setting chosen by"
    )
    l10n_do_bill_p3_check_record_at = fields.Datetime(
        string="DGII check setting chosen at"
    )
    # R50.3: the settings whose activity went out today ("p2_expired:2027-01-20").
    l10n_do_bill_setting_notified = fields.Char(readonly=True, copy=False)
    # R43.1
    l10n_do_bill_itbis_rate_ids = fields.One2many(
        "l10n_do_bill.itbis_rate", "company_id", string="ITBIS rates"
    )

    def _l10n_do_bill_active(self):
        """R5: switch 1 of the entry company."""
        self.ensure_one()
        return bool(self.l10n_do_bill_enabled)

    def _l10n_do_bill_rnc(self):
        self.ensure_one()
        return "".join(ch for ch in self.vat or "" if ch.isdigit())

    def _l10n_do_bill_rates(self):
        """R43.1: {rate: billing indicator}, the company's rows."""
        self.ensure_one()
        rows = (
            self.env["l10n_do_bill.itbis_rate"]
            .sudo()
            .search([("company_id", "=", self.id)])
        )
        return {row.rate: row.indicator for row in rows}

    def _l10n_do_bill_non_expiring(self):
        self.ensure_one()
        return {
            part.strip()
            for part in (self.l10n_do_bill_non_expiring_types or "").split(",")
            if part.strip()
        }

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._l10n_do_bill_preset_rates()
        return companies

    def _l10n_do_bill_preset_rates(self):
        """R43.1: the preset rows, for companies that have none."""
        Rate = self.env["l10n_do_bill.itbis_rate"].sudo()
        for company in self:
            if Rate.search_count([("company_id", "=", company.id)], limit=1):
                continue
            Rate.with_context(l10n_do_bill_preset=True).create(
                [
                    {"company_id": company.id, "rate": rate, "indicator": indicator}
                    for rate, indicator in DEFAULT_RATES
                ]
            )

    def write(self, vals):
        changes = []
        for key, field in SETTING_FIELDS.items():
            if field not in vals:
                continue
            if not vals[field]:
                raise UserError(
                    self.env._(
                        "A legal setting of the bill reading cannot be left unchosen "
                        "once it has a value."
                    )
                )
            for company in self:
                if company[field] != vals[field]:
                    changes.append((company, key, company[field], vals[field]))
        if "l10n_do_bill_non_expiring_types" in vals:
            for company in self:
                old = company.l10n_do_bill_non_expiring_types or ""
                if old != (vals["l10n_do_bill_non_expiring_types"] or ""):
                    changes.append(
                        (
                            company,
                            "non_expiring_types",
                            old,
                            vals["l10n_do_bill_non_expiring_types"] or "",
                        )
                    )
        if changes:
            vals = dict(vals)
            now = fields.Datetime.now()
            for key in {change[1] for change in changes}:
                field = SETTING_FIELDS.get(key)
                if field:
                    vals.setdefault(f"{field}_by_id", self.env.user.id)
                    vals.setdefault(f"{field}_at", now)
        s1_before = (
            {company: company.l10n_do_ecf_imp_type32 for company in self}
            if "l10n_do_ecf_imp_type32" in vals
            else {}
        )
        res = super().write(vals)
        if changes:
            self.env["l10n_do_bill.setting_log"]._l10n_do_bill_log(changes)
            self._l10n_do_bill_settings_changed({change[1] for change in changes})
        if s1_before and any(
            company.l10n_do_ecf_imp_type32 != old for company, old in s1_before.items()
        ):
            self._l10n_do_bill_settings_changed({"type32"})
        return res

    def _l10n_do_bill_settings_changed(self, keys):
        """R50.4: draft read bills that waited for one of these settings."""
        readings = (
            self.env["l10n_do_bill.reading"]
            .sudo()
            .search(
                [
                    ("company_id", "in", self.ids),
                    ("state", "in", ("to_review", "confirmed")),
                    ("bill_id.state", "=", "draft"),
                ]
            )
        )
        for reading in readings:
            reading._l10n_do_bill_setting_chosen(keys)

    def _l10n_do_bill_manager_fields(self):
        """R4: the fields accounting managers change; the QR module adds its
        switch (R2.2)."""
        return MANAGER_FIELDS

    def _l10n_do_bill_set(self, vals):
        """R4: accounting managers change the switch and the settings (the
        company form needs Settings rights, which they may lack)."""
        self.ensure_one()
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only an accounting manager can change these settings.")
            )
        if self not in self.env.user.company_ids:
            raise AccessError(self.env._("You have no access to this company."))
        unknown = set(vals) - set(self._l10n_do_bill_manager_fields())
        if unknown:
            raise AccessError(
                self.env._("These fields cannot be changed here: %s", sorted(unknown))
            )
        return self.sudo().write(vals)
