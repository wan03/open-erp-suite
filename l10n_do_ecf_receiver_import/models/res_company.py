from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..const import (
    COST_TAX_GOODS,
    COST_TAX_SERVICES,
    CURRENCY_RATE_VALUES,
    DAILY_LIMIT_DEFAULT,
    DGII_REJECTED_VALUES,
    SETTING_FIELDS,
    TYPE32_VALUES,
)

SETTING_VALUE_FIELDS = tuple(SETTING_FIELDS.values())
MANAGER_FIELDS = (
    "l10n_do_ecf_imp_enabled",
    "l10n_do_ecf_imp_daily_limit",
    *SETTING_VALUE_FIELDS,
)


class ResCompany(models.Model):
    _inherit = "res.company"

    # R2 (our design)
    l10n_do_ecf_imp_enabled = fields.Boolean(
        string="Import suppliers' e-CF from files and e-mail",
        help="Turn suppliers' e-CF XML files uploaded on the bills screen or "
        "e-mailed to a purchase journal into draft bills, after the receiver's "
        "checks.",
    )
    # R3, R43 (our design)
    l10n_do_ecf_imp_daily_limit = fields.Integer(
        string="Files per day from e-mail", default=DAILY_LIMIT_DEFAULT
    )
    # R36-R39: the legal settings, with who chose each value and when.
    l10n_do_ecf_imp_type32 = fields.Selection(
        TYPE32_VALUES, string="Consumer invoices (type 32) from suppliers"
    )
    l10n_do_ecf_imp_type32_by_id = fields.Many2one(
        "res.users", string="Type 32 chosen by"
    )
    l10n_do_ecf_imp_type32_at = fields.Datetime(string="Type 32 chosen at")
    l10n_do_ecf_imp_currency_rate = fields.Selection(
        CURRENCY_RATE_VALUES, string="Exchange rate of e-CF in another currency"
    )
    l10n_do_ecf_imp_currency_rate_by_id = fields.Many2one(
        "res.users", string="Exchange rate chosen by"
    )
    l10n_do_ecf_imp_currency_rate_at = fields.Datetime(
        string="Exchange rate chosen at"
    )
    # R39: preset to no_bill at installation (and for new companies), shown as
    # the module's default until a manager changes it.
    l10n_do_ecf_imp_dgii_rejected = fields.Selection(
        DGII_REJECTED_VALUES, string="e-CF rejected by DGII", default="no_bill"
    )
    l10n_do_ecf_imp_dgii_rejected_by_id = fields.Many2one(
        "res.users", string="Rejected e-CF setting chosen by"
    )
    # R39: the preset counts as chosen by the module when the company is
    # created (the install hook covers companies that already exist).
    l10n_do_ecf_imp_dgii_rejected_at = fields.Datetime(
        string="Rejected e-CF setting chosen at",
        default=lambda self: fields.Datetime.now(),
    )

    # R36.3: the settings whose activity went out today ("type32:2026-11-12").
    l10n_do_ecf_imp_waiting_notified = fields.Char(readonly=True, copy=False)

    @api.constrains("l10n_do_ecf_imp_daily_limit")
    def _check_l10n_do_ecf_imp_daily_limit(self):
        for company in self:
            if company.l10n_do_ecf_imp_daily_limit < 0:
                raise ValidationError(
                    self.env._("The daily limit of e-mailed files cannot be negative.")
                )

    def _l10n_do_ecf_imp_missing(self):
        """R2: what the import still needs, as texts. Reception itself (receiver
        R1) is not required (Q5)."""
        self.ensure_one()
        missing = []
        if not self.l10n_do_ecf_enabled:
            missing.append(self.env._("e-CF issuing switched on"))
        problems = self._l10n_do_ecf_certificate_problems()
        if problems:
            missing.append(
                self.env._("a usable signing certificate (%s)", " ".join(problems))
            )
        return missing

    @api.constrains(
        "l10n_do_ecf_imp_enabled", "l10n_do_ecf_enabled", "l10n_do_ecf_certificate_id"
    )
    def _check_l10n_do_ecf_imp_requirements(self):
        for company in self.filtered("l10n_do_ecf_imp_enabled"):
            missing = company._l10n_do_ecf_imp_missing()
            if missing:
                raise ValidationError(
                    self.env._(
                        "The import of suppliers' e-CF cannot be switched on. "
                        "Missing: %s",
                        "; ".join(missing),
                    )
                )

    def _l10n_do_ecf_imp_active(self):
        self.ensure_one()
        return bool(self.l10n_do_ecf_imp_enabled and self.l10n_do_ecf_enabled)

    def write(self, vals):
        changes = []
        for key, field in SETTING_FIELDS.items():
            if field not in vals:
                continue
            if not vals[field]:
                raise UserError(
                    self.env._(
                        "A legal setting of the e-CF import cannot be left unchosen "
                        "once it has a value."
                    )
                )
            for company in self:
                if company[field] != vals[field]:
                    changes.append((company, key, company[field], vals[field]))
        if changes:
            vals = dict(vals)
            now = fields.Datetime.now()
            for key in {change[1] for change in changes}:
                field = SETTING_FIELDS[key]
                vals.setdefault(f"{field}_by_id", self.env.user.id)
                vals.setdefault(f"{field}_at", now)
        res = super().write(vals)
        if changes:
            self._l10n_do_ecf_imp_log_changes(changes)
        if vals.get("l10n_do_ecf_imp_enabled"):
            # R3: the tax mapping is the receiver's; fill its defaults now, as
            # switching reception on would.
            self.env["l10n_do_ecf.received.tax_map"]._fill_defaults(self)
        if vals.get("l10n_do_ecf_imp_type32") == "cost":
            self._l10n_do_ecf_imp_cost_indicators()
        return res

    def _l10n_do_ecf_imp_log_changes(self, changes):
        """R36.2: one history line per change, and R36.4: run the waiting lines
        again."""
        Log = self.env["l10n_do_ecf.import.setting_log"].sudo()
        for company, key, old, new in changes:
            Log.create(
                {
                    "company_id": company.id,
                    "setting": key,
                    "old_value": old or False,
                    "new_value": new,
                    "user_id": self.env.user.id,
                }
            )
        waiting = (
            self.env["l10n_do_ecf.import.line"]
            .sudo()
            .search(
                [
                    ("state", "=", "waiting_setting"),
                    ("company_id", "in", [change[0].id for change in changes]),
                ],
                limit=1,
            )
        )
        if waiting:
            self.env.ref("l10n_do_ecf_receiver_import.ir_cron_import")._trigger()

    def _l10n_do_ecf_imp_cost_indicators(self):
        """R37: the two "carried at cost" purchase taxes get billing indicator 1
        when they have none."""
        for company in self:
            template = self.env["account.chart.template"].with_company(company)
            for xmlid in (COST_TAX_GOODS, COST_TAX_SERVICES):
                tax = template.ref(xmlid, raise_if_not_found=False)
                if tax and not tax.l10n_do_ecf_billing_indicator:
                    tax.sudo().l10n_do_ecf_billing_indicator = "1"

    def _l10n_do_ecf_imp_set(self, vals):
        """R4: accounting managers change the import settings (the company form
        needs Settings rights, which they may lack)."""
        self.ensure_one()
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only an accounting manager can change these settings.")
            )
        if self not in self.env.user.company_ids:
            raise AccessError(self.env._("You have no access to this company."))
        unknown = set(vals) - set(MANAGER_FIELDS)
        if unknown:
            raise AccessError(
                self.env._("These fields cannot be changed here: %s", sorted(unknown))
            )
        return self.sudo().write(vals)
