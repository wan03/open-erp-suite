# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The page "Dominican payroll settings" of R3: one company's payroll data."""

from odoo import api, fields, models
from odoo.exceptions import AccessError

from .figure_data import COMPANY_FIGURES
from .res_company import POSTING_MODES, SECTORS, SIZES

TSS_NAME = "Tesorería de la Seguridad Social"
DGII_NAME = "Dirección General de Impuestos Internos"


class PayrollSetup(models.TransientModel):  # pylint: disable=no-wizard-in-models
    _name = "l10n_do.payroll.setup"
    _description = "Dominican payroll settings"

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, default=lambda s: s.env.company
    )
    date_from = fields.Date(
        string="Applies from",
        required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1),
        help="The date from which a new size tier, SRL rate or sector minimum wage "
        "applies.",
    )
    size = fields.Selection(
        SIZES,
        string="Company size (CNS)",
        help="Resolution CNS-01-2025 classifies companies by number of workers or "
        "by gross yearly sales; when the two give different tiers, the higher one "
        "applies. Choose the tier: the module does not compute it.",
    )
    size_source = fields.Char(
        string="Source of the size tier",
        default="Clasificación según la Resolución CNS-01-2025",
    )
    srl_rate = fields.Float(
        string="SRL rate (%)",
        digits=(16, 2),
        help="The company's total occupational risk rate: 1 % plus the 0.10 to "
        "0.30 % assigned to its risk class.",
    )
    srl_source = fields.Char(
        string="Source of the SRL rate", default="Tasa asignada por la TSS"
    )
    sector = fields.Selection(SECTORS, string="Salary sector", required=True)
    min_wage_company = fields.Float(string="Sector minimum wage", digits=(16, 2))
    min_wage_source = fields.Char(string="Source of the sector minimum wage")
    tss_partner_id = fields.Many2one("res.partner", string="TSS partner")
    dgii_partner_id = fields.Many2one("res.partner", string="DGII partner")
    journal_id = fields.Many2one(
        "account.journal",
        string="Payroll journal",
        domain="[('type', '=', 'general'), ('company_id', '=', company_id)]",
    )
    posting_mode = fields.Selection(POSTING_MODES, string="Posting mode", required=True)
    fortnight_answer_id = fields.Many2one(
        "l10n_do.payroll.decision.answer",
        string="Fortnightly method (D10)",
        compute="_compute_fortnight_answer",
    )
    missing_items = fields.Text(string="Still empty", compute="_compute_missing_items")
    accounts_to_review = fields.Text(
        string="Accounts to review", compute="_compute_accounts_to_review"
    )

    def _check_manager(self):
        if not self.env.su and not self.env.user.has_group(
            "payroll.group_payroll_manager"
        ):
            raise AccessError(
                self.env._("Only payroll managers can change the payroll settings.")
            )

    @api.model
    def _latest_company_value(self, company, code):
        parameter = (
            self.env["base.time.parameter"]
            .sudo()
            .search([("code", "=", code), ("company_id", "=", company.id)], limit=1)
        )
        version = parameter.version_ids.sorted("date_from")[-1:]
        if not version or not version.value:
            return False
        return parameter._get(version.date_from)

    @api.model
    def _ensure_partners(self, company):
        """R88: the TSS and DGII partners, created when missing, with no tax ID."""
        Partner = self.env["res.partner"].sudo()
        values = {}
        for field, name in (
            ("l10n_do_tss_partner_id", TSS_NAME),
            ("l10n_do_dgii_partner_id", DGII_NAME),
        ):
            if company[field]:
                continue
            partner = Partner.search(
                [
                    ("name", "=", name),
                    ("company_id", "in", [company.id, False]),
                    ("is_company", "=", True),
                ],
                limit=1,
            ) or Partner.create({"name": name, "is_company": True})
            values[field] = partner.id
        if values:
            company.sudo().write(values)

    @api.model
    def action_open(self):
        """Open the page for the current company (menu Payroll > Configuration)."""
        self._check_manager()
        company = self.env.company
        company._l10n_do_payroll_prepare()
        setup = self.create(
            {
                "company_id": company.id,
                "size": self._latest_company_value(company, "DO_COMPANY_SIZE"),
                "srl_rate": self._latest_company_value(company, "DO_SRL_RATE"),
                "min_wage_company": self._latest_company_value(
                    company, "DO_MIN_WAGE_COMPANY"
                ),
                "sector": company.l10n_do_payroll_sector,
                "tss_partner_id": company.l10n_do_tss_partner_id.id,
                "dgii_partner_id": company.l10n_do_dgii_partner_id.id,
                "journal_id": company.l10n_do_payroll_journal_id.id,
                "posting_mode": company.l10n_do_payroll_posting,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Dominican payroll settings"),
            "res_model": self._name,
            "res_id": setup.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    def _compute_fortnight_answer(self):
        for setup in self:
            decision = self.env["l10n_do.payroll.decision"].search(
                [("code", "=", "D10")], limit=1
            )
            setup.fortnight_answer_id = decision._answer_in_force(
                fields.Date.context_today(self), setup.company_id
            )

    @api.depends(
        "size",
        "srl_rate",
        "sector",
        "min_wage_company",
        "tss_partner_id",
        "dgii_partner_id",
        "journal_id",
    )
    def _compute_missing_items(self):
        parameter_names = {
            code: self.env["base.time.parameter"]
            .sudo()
            .search([("code", "=", code)], limit=1)
            .name
            or name
            for code, (name, _type) in COMPANY_FIGURES.items()
        }
        for setup in self:
            missing = []
            for code, value in (
                ("DO_COMPANY_SIZE", setup.size),
                ("DO_SRL_RATE", setup.srl_rate),
            ):
                if not value:
                    missing.append(f"{parameter_names[code]} ({code})")
            if setup.sector == "otro_sector" and not setup.min_wage_company:
                code = "DO_MIN_WAGE_COMPANY"
                missing.append(f"{parameter_names[code]} ({code})")
            for field in ("tss_partner_id", "dgii_partner_id", "journal_id"):
                if not setup[field]:
                    missing.append(
                        self._fields[field].get_description(self.env)["string"]
                    )
            if not setup.fortnight_answer_id:
                missing.append(self.env._("Fortnightly method (decision D10)"))
            setup.missing_items = "\n".join(f"- {item}" for item in missing)

    def _compute_accounts_to_review(self):
        """Appendix C: the shipped accounts the company should check."""
        for setup in self:
            items = setup.company_id._l10n_do_payroll_accounts_to_review()
            setup.accounts_to_review = "\n".join(f"- {item}" for item in items)

    def _set_figure(self, code, value, source):
        """Add a company version from the page's date when the value changes."""
        self.ensure_one()
        Parameter = self.env["base.time.parameter"].sudo()
        company = self.company_id
        current = Parameter.l10n_do_lookup(code, self.date_from, company)
        if current["value"] == value and current["version"].company_id == company:
            return
        parameter = Parameter.l10n_do_company_figure(company, code)
        existing = parameter.version_ids.filtered(
            lambda v: v.date_from == self.date_from
        )
        values = {
            "value": parameter._l10n_do_format_value(value),
            "l10n_do_source": source or self.env._("Payroll settings"),
            "l10n_do_state": "oficial",
        }
        if existing:
            existing.write(values)
        else:
            self.env["base.time.parameter.version"].sudo().create(
                dict(values, parameter_id=parameter.id, date_from=self.date_from)
            )

    def action_apply(self):
        self.ensure_one()
        self._check_manager()
        if self.size:
            self._set_figure("DO_COMPANY_SIZE", self.size, self.size_source)
        if self.srl_rate:
            self._set_figure("DO_SRL_RATE", self.srl_rate, self.srl_source)
        if self.sector == "otro_sector" and self.min_wage_company:
            self._set_figure(
                "DO_MIN_WAGE_COMPANY", self.min_wage_company, self.min_wage_source
            )
        self.company_id.sudo().write(
            {
                "l10n_do_payroll_sector": self.sector,
                "l10n_do_tss_partner_id": self.tss_partner_id.id,
                "l10n_do_dgii_partner_id": self.dgii_partner_id.id,
                "l10n_do_payroll_journal_id": self.journal_id.id,
                "l10n_do_payroll_posting": self.posting_mode,
            }
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("Payroll settings saved."),
                "next": self.action_open(),
            },
        }

    def action_decisions(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_do_payroll.action_decisions"
        )
