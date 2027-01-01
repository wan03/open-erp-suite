"""R2-R4, R43, R50-R54: the settings of vendor bill reading. Invoicing users
read them; only accounting managers save them."""

from markupsafe import Markup

from odoo import api, fields, models

from ..const import P1_VALUES, P2_VALUES, P3_VALUES, PURCHASE_KINDS, SETTING_FIELDS

FIELDS = {
    "enabled": "l10n_do_bill_enabled",
    "purchase_kind": "l10n_do_bill_purchase_kind",
    "non_expiring_types": "l10n_do_bill_non_expiring_types",
    "p1_printout": "l10n_do_bill_p1_printout",
    "p2_expired": "l10n_do_bill_p2_expired",
    "p3_check_record": "l10n_do_bill_p3_check_record",
}


class L10nDoBillSettings(models.TransientModel):
    _name = "l10n_do_bill.settings"
    _description = "Vendor bill reading settings"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self._default_company()
    )
    enabled = fields.Boolean(string="Read vendor bills from PDF files")
    purchase_kind = fields.Selection(
        PURCHASE_KINDS, string="Default kind of purchase for read bills"
    )
    non_expiring_types = fields.Char(
        string="Fiscal types whose sequences do not expire"
    )
    p1_printout = fields.Selection(
        P1_VALUES, string="e-CF printouts whose XML has not arrived"
    )
    p2_expired = fields.Selection(
        P2_VALUES, string="NCF issued after its sequence expired"
    )
    p3_check_record = fields.Selection(
        P3_VALUES,
        string="Record of the DGII validity check (series B and older NCF)",
    )
    p1_printout_info = fields.Char(compute="_compute_info", string="P1 choice")
    p2_expired_info = fields.Char(compute="_compute_info", string="P2 choice")
    p3_check_record_info = fields.Char(compute="_compute_info", string="P3 choice")
    p1_help_html = fields.Html(compute="_compute_info", sanitize=False)
    p2_help_html = fields.Html(compute="_compute_info", sanitize=False)
    p3_help_html = fields.Html(compute="_compute_info", sanitize=False)
    rules_html = fields.Html(
        string="Published rules used in the checks",
        compute="_compute_info",
        sanitize=False,
    )
    can_edit = fields.Boolean(compute="_compute_info")
    rate_ids = fields.Many2many(
        "l10n_do_bill.itbis_rate", string="ITBIS rates", compute="_compute_rate_ids"
    )
    # R50.2: accounting managers read the history.
    history_ids = fields.Many2many(
        "l10n_do_bill.setting_log",
        compute="_compute_history_ids",
        groups="account.group_account_manager",
    )

    @api.model
    def _l10n_do_bill_fields(self):
        """{form field: company field} of the values the form saves; the QR
        module adds its switch (R2.2)."""
        return dict(FIELDS)

    @api.model
    def _default_company(self):
        return self.env.company

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        company = self.env["res.company"].browse(
            values.get("company_id") or self.env.company.id
        )
        for name, field in self._l10n_do_bill_fields().items():
            if name in fields_list:
                values[name] = company[field]
        return values

    @api.onchange("company_id")
    def _onchange_company_id(self):
        for name, field in self._l10n_do_bill_fields().items():
            self[name] = self.company_id[field]

    def _l10n_do_bill_options(self):
        """Texts table "Legal settings and rule values on the settings form":
        per option, a description and its source line."""
        return {
            "p1": [
                (
                    self.env._(
                        "The bill is not posted until the e-CF XML arrives and DGII "
                        "accepts it."
                    ),
                    self.env._(
                        "Ley 32-23, art. 14: an e-CF supports expenses and credits "
                        "once sent and validated by the e-invoicing system. Art. 8, "
                        "paragraph II: the printed representation is given, as an "
                        "exception, to receivers that are not electronic or in "
                        "contingency."
                    ),
                ),
                (
                    self.env._(
                        "The bill is posted with the printed representation after a "
                        "valid DGII check is recorded."
                    ),
                    self.env._(
                        "Ley 32-23, art. 8, paragraph II: the printed representation "
                        "lets the receiver prove and report the purchase and support "
                        "tax credit or consumption; art. 20, paragraph II: it carries "
                        "graphic elements to verify it with DGII. Decreto 254-06, art. "
                        "27: the buyer must check the validity with DGII."
                    ),
                ),
            ],
            "p2": [
                (
                    self.env._(
                        "A document issued after its sequence expired is not posted."
                    ),
                    self.env._(
                        "Norma General 06-2018, art. 6: sequences may only be issued "
                        "within their validity; art. 12: these duties are formal "
                        "duties that can be sanctioned."
                    ),
                ),
                (
                    self.env._(
                        "A warning is shown and the person who confirms decides; it "
                        "can be posted."
                    ),
                    self.env._(
                        "Norma General 06-2018, arts. 6 and 12: they regulate the "
                        "issuer's duty and do not say what happens to the buyer's "
                        "credit or cost. Decreto 254-06, art. 27, paragraph I: a "
                        "buyer who does not check bears the risk of DGII's "
                        "objection."
                    ),
                ),
            ],
            "p3": [
                (
                    self.env._("A valid DGII check is recorded before posting."),
                    self.env._(
                        "Decreto 254-06, art. 27: whoever uses fiscal documents to "
                        "support ITBIS credit, costs or expenses must check their "
                        "validity through DGII's means."
                    ),
                ),
                (
                    self.env._(
                        "The company checks by its own means; nothing is recorded in "
                        "the system."
                    ),
                    self.env._(
                        "Decreto 254-06, art. 27: sets the duty to check, not how to "
                        "keep evidence of it; paragraph I: a buyer who does not check "
                        "does so at its own risk."
                    ),
                ),
            ],
        }

    def _l10n_do_bill_rules(self):
        """R43: the rule values with their sources."""
        return [
            (
                self.env._("General ITBIS rate: 18 %, billing indicator 1."),
                self.env._(
                    "Ley 11-92 (Código Tributario), art. 345, as modified by Ley "
                    "253-12, art. 23; DGII's ITBIS page."
                ),
            ),
            (
                self.env._("Reduced ITBIS rate: 16 %, billing indicator 2."),
                self.env._(
                    "Ley 11-92, art. 345, as modified by Ley 253-12, art. 23; DGII "
                    "answer CA1836."
                ),
            ),
            (
                self.env._(
                    "Types 02, 04, 12, 32 and 34: their sequences do not expire."
                ),
                self.env._(
                    "Norma General 06-2018, art. 6 (validity of up to two calendar "
                    "years) and art. 7(c) (the expiry date is printed only on "
                    "documents with fiscal value); DGII answer CA222. Applying it to "
                    "types 32 and 34 is our reading."
                ),
            ),
            (
                self.env._("ITBIS is stated separately on every fiscal document."),
                self.env._("Decreto 254-06, art. 8, item 3."),
            ),
        ]

    @staticmethod
    def _l10n_do_bill_list(rows):
        return Markup("<ul>%s</ul>") % Markup("").join(
            Markup("<li><strong>%s</strong><br/><small>%s</small></li>")
            % (description, source)
            for description, source in rows
        )

    @api.depends("company_id")
    @api.depends_context("lang", "uid")
    def _compute_info(self):
        manager = self.env.user.has_group("account.group_account_manager")
        options = self._l10n_do_bill_options()
        rules = self._l10n_do_bill_rules()
        for wizard in self:
            company = wizard.company_id.sudo()
            for key, field in SETTING_FIELDS.items():
                wizard[f"{key}_info"] = wizard._l10n_do_bill_choice(company, field)
            wizard.p1_help_html = self._l10n_do_bill_list(options["p1"])
            wizard.p2_help_html = self._l10n_do_bill_list(options["p2"])
            wizard.p3_help_html = self._l10n_do_bill_list(options["p3"])
            wizard.rules_html = self._l10n_do_bill_list(rules)
            wizard.can_edit = manager

    @api.depends("company_id")
    def _compute_rate_ids(self):
        for wizard in self:
            wizard.rate_ids = wizard.company_id.l10n_do_bill_itbis_rate_ids

    @api.depends("company_id")
    def _compute_history_ids(self):
        Log = self.env["l10n_do_bill.setting_log"]
        for wizard in self:
            wizard.history_ids = Log.search([("company_id", "=", wizard.company_id.id)])

    def _l10n_do_bill_choice(self, company, field):
        """R50.1: who chose the value and when."""
        if not company[field]:
            return self.env._("Not chosen yet")
        moment = company[f"{field}_at"]
        date = (
            fields.Datetime.context_timestamp(self, moment).strftime("%d/%m/%Y %H:%M")
            if moment
            else ""
        )
        return self.env._(
            "Chosen by %(user)s on %(date)s",
            user=company[f"{field}_by_id"].name or "",
            date=date,
        )

    def action_save(self):
        """R4: accounting managers only (an access error otherwise)."""
        self.ensure_one()
        company = self.company_id
        values = {
            field: self[name]
            for name, field in self._l10n_do_bill_fields().items()
            if self[name] != company[field]
        }
        if values:
            company._l10n_do_bill_set(values)
        return {"type": "ir.actions.act_window_close"}

    def action_open_rates(self):
        """R43.1: the ITBIS rates of the company (managers edit them)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("ITBIS rates"),
            "res_model": "l10n_do_bill.itbis_rate",
            "view_mode": "list",
            "domain": [("company_id", "=", self.company_id.id)],
            "context": {"default_company_id": self.company_id.id},
        }
