# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.base.models.res_partner import _tz_get

# The legal settings of section C (R31): key -> company field.
LEGAL_FIELDS = {
    "deposit": "rental_tax_treatment_deposit",
    "late": "rental_tax_treatment_late",
    "damage": "rental_tax_treatment_damage",
    "loss": "rental_tax_treatment_loss",
}
COMPENSATION_FIELDS = ("rental_compensation_tax_id", "rental_compensation_tax_none")
ALL_LEGAL_FIELDS = tuple(LEGAL_FIELDS.values()) + COMPENSATION_FIELDS

# Which kind of charge needs which setting (R31, column "Needed by").
KIND_SETTING = {"late": "late", "damage": "damage", "loss": "loss"}


class ResCompany(models.Model):
    _inherit = "res.company"

    # R10: due moments
    rental_return_cutoff = fields.Float(
        string="Return cut-off time",
        default=18.0,
        help="Time of the end date by which rented items must be back, in the "
        "rental time zone.",
    )
    rental_tz = fields.Selection(
        _tz_get,
        string="Rental time zone",
        help="Time zone of due moments and of the days of the reminders. Empty "
        "means the company's time zone, else UTC.",
    )
    # R26: charge products
    rental_charge_product_late_id = fields.Many2one(
        "product.product",
        string="Product for late-return charges",
        check_company=True,
        domain="[('type', '=', 'service'), ('sale_ok', '=', True)]",
    )
    rental_charge_product_damage_id = fields.Many2one(
        "product.product",
        string="Product for damage charges",
        check_company=True,
        domain="[('type', '=', 'service'), ('sale_ok', '=', True)]",
    )
    rental_charge_product_loss_id = fields.Many2one(
        "product.product",
        string="Product for loss charges",
        check_company=True,
        domain="[('type', '=', 'service'), ('sale_ok', '=', True)]",
    )
    rental_charge_product_other_id = fields.Many2one(
        "product.product",
        string="Product for other charges",
        check_company=True,
        domain="[('type', '=', 'service'), ('sale_ok', '=', True)]",
    )
    # R23
    rental_late_fee_auto_confirm = fields.Boolean(
        string="Confirm late-return charges automatically",
    )
    # R31: legal settings, empty until an accountant chooses them (R30)
    rental_tax_treatment_deposit = fields.Selection(
        [
            ("guarantee", "Refundable guarantee"),
            ("fiscal_document", "Collection backed by a fiscal document"),
        ],
        string="Security deposits when collected",
    )
    rental_tax_treatment_late = fields.Selection(
        [("additional_rent", "Additional rent"), ("compensation", "Compensation")],
        string="Late-return charges",
    )
    rental_tax_treatment_damage = fields.Selection(
        [("service", "Service"), ("compensation", "Compensation")],
        string="Damage charges",
    )
    rental_tax_treatment_loss = fields.Selection(
        [("sale_of_goods", "Sale of the item"), ("compensation", "Compensation")],
        string="Losses",
    )
    rental_compensation_tax_id = fields.Many2one(
        "account.tax",
        string="Tax for compensation",
        check_company=True,
        domain="[('type_tax_use', '=', 'sale')]",
    )
    rental_compensation_tax_none = fields.Boolean(
        string="No tax for compensation",
        help="Chosen explicitly: compensation lines carry no tax.",
    )
    # R34
    rental_terms_text = fields.Text(
        string="Return, late-return and deposit terms",
        default=lambda self: self._rental_default_terms_text(),
        help="Printed on the quotations and orders of rental orders. "
        "Placeholders: {cutoff}, {late_fees}, {deposit}.",
    )
    rental_reminder_step_ids = fields.One2many(
        "rental.reminder.step", "company_id", string="Overdue reminder steps"
    )
    rental_legal_choice_ids = fields.One2many(
        "rental.legal.choice", "company_id", string="Decision history"
    )

    _rental_return_cutoff_range = models.Constraint(
        "CHECK(rental_return_cutoff >= 0 AND rental_return_cutoff < 24)",
        "The return cut-off time must be between 0:00 and 23:59.",
    )

    # ------------------------------------------------------------------
    # Defaults and set-up
    # ------------------------------------------------------------------

    @api.model
    def _rental_default_terms_text(self):
        """R34: our text, in Spanish when a Spanish language is active."""
        lang = self._rental_spanish_lang() or self.env.lang
        return self.with_context(lang=lang).env._(
            "Rented items must be returned by {cutoff} on the end date of the "
            "rental. Items returned later may be charged for the late return "
            "under the following terms: {late_fees}. Items returned damaged "
            "or not returned are charged for their repair or their "
            "replacement value. Security deposit: {deposit}."
        )

    @api.model
    def _rental_spanish_lang(self):
        langs = [code for code, _name in self.env["res.lang"].get_installed()]
        for code in ("es_DO", "es_419", "es_ES"):
            if code in langs:
                return code
        return next((code for code in langs if code.startswith("es")), False)

    def _rental_tz_name(self):
        self.ensure_one()
        return self.rental_tz or self.partner_id.tz or "UTC"

    def _rental_return_setup(self):
        """Give each company what R16 and R26 create on install: the reminder
        steps, the four charge products and the rental time zone."""
        template = self.env.ref(
            "rental_return.mail_template_rental_overdue", raise_if_not_found=False
        )
        for company in self.sudo():
            if not company.rental_tz:
                company.rental_tz = company.partner_id.tz or "UTC"
            if not company.with_context(active_test=False).rental_reminder_step_ids:
                self.env["rental.reminder.step"].sudo().create(
                    [
                        {
                            "company_id": company.id,
                            "days": days,
                            "mail_template_id": template.id if template else False,
                            "create_activity": days == 7,
                        }
                        for days in (1, 3, 7)
                    ]
                )
            company._rental_create_charge_products()

    def _rental_charge_product_names(self):
        """R26: the names of the four products, by kind, in English and in
        each active language."""
        names = {}
        langs = [code for code, _name in self.env["res.lang"].get_installed()]
        for lang in {"en_US", *langs}:
            env_lang = self.with_context(lang=lang).env
            names[lang] = {
                "late": env_lang._("Late return charge"),
                "damage": env_lang._("Rental damage charge"),
                "loss": env_lang._("Charge for a lost rented item"),
                "other": env_lang._("Other rental charge"),
            }
        return names

    def _rental_create_charge_products(self):
        self.ensure_one()
        names = self._rental_charge_product_names()
        Product = self.env["product.product"].sudo().with_context(lang="en_US")
        for kind in ("late", "damage", "loss", "other"):
            fname = f"rental_charge_product_{kind}_id"
            if self[fname]:
                continue
            product = Product.create(
                {
                    "name": names["en_US"][kind],
                    "type": "service",
                    "sale_ok": True,
                    "purchase_ok": False,
                    "list_price": 0.0,
                    "company_id": self.id,
                    "taxes_id": [Command.clear()],
                    "supplier_taxes_id": [Command.clear()],
                }
            )
            product.product_tmpl_id.update_field_translations(
                "name",
                {lang: values[kind] for lang, values in names.items()},
            )
            self[fname] = product

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._rental_return_setup()
        return companies

    # ------------------------------------------------------------------
    # Legal settings (section C)
    # ------------------------------------------------------------------

    @api.model
    def _rental_legal_setting_labels(self):
        """Spanish labels of R31, by key."""
        return {
            "deposit": self.env._("Security deposits when collected"),
            "late": self.env._("Late-return charges"),
            "damage": self.env._("Damage charges"),
            "loss": self.env._("Losses"),
            "compensation_tax": self.env._("Tax for compensation"),
        }

    @api.model
    def _rental_legal_sources(self):
        """R30, R31: for each setting, a neutral explanation of each option and
        its sources. The texts recommend nothing."""
        to_check = self.env._("to be checked")
        return {
            "deposit": self.env._(
                "Refundable guarantee: the deposit is a liability; no fiscal "
                "document is issued when it is received, and the customer gets "
                "a deposit receipt that is not a fiscal document. Sources: IAS "
                "32 (an obligation to deliver cash is a financial liability), "
                "IFRS 9 (recognised when the entity becomes party to the "
                "contract) and IFRS 15 (a refundable deposit is not "
                "consideration until it is kept).\n"
                "Collection backed by a fiscal document: with this option a "
                "fiscal document (an invoice whose line is on the deposit "
                "account) is issued when the deposit is requested. Source: "
                "Reglamento 293-11, art. 7, as cited by DGII: the ITBIS "
                "obligation arises at invoicing, at partial or full collection "
                "or at the service, whichever comes first."
            ),
            "late": self.env._(
                "Additional rent: the late-return charge is the price of the "
                "extra time and carries the taxes of the rental service of the "
                "late line. Sources: Código Tributario (Ley 11-92), title III, "
                "ITBIS on services; Reglamento 293-11, art. 7.\n"
                "Compensation: the charge is a penalty for the late return "
                "(compensation for the damage of non-performance), not the "
                "price of a service, and carries the tax for compensation. "
                "Sources: Código Civil, penalty clause, arts. 1226 and 1229 "
                "(%(check)s).",
                check=to_check,
            ),
            "damage": self.env._(
                "Service: the damage charge carries the taxes of the damage "
                "charge product. Source: Ley 11-92, title III (taxable "
                "services).\n"
                "Compensation: the charge is compensation for the damage and "
                "carries the tax for compensation. Source: Código Civil, "
                "liability for damage to a thing lent or rented (%(check)s).",
                check=to_check,
            ),
            "loss": self.env._(
                "Sale of the item: the customer keeps the item; the charge is a "
                "sale of the rented product with its own taxes, and the item "
                "leaves the stock to the customer. Source: Ley 11-92, title III "
                "(ITBIS on the transfer of goods); sale_rental already sells "
                "rented items this way.\n"
                "Compensation: the charge is compensation for the lost item, on "
                "the loss charge product with the tax for compensation, and the "
                "item is scrapped. Source: Código Civil (%(check)s).",
                check=to_check,
            ),
            "compensation_tax": self.env._(
                "A sale tax of the company, or none, chosen explicitly. It is "
                "the business's choice of the tax line for an amount outside "
                "the scope of the tax. In the Dominican Republic, a line "
                "without ITBIS is written as exempt in the e-CF."
            ),
        }

    def _rental_legal_value(self, key):
        """The current value of a setting, False while it is not chosen."""
        self.ensure_one()
        if key == "compensation_tax":
            if self.rental_compensation_tax_none:
                return "none"
            return self.rental_compensation_tax_id and "tax" or False
        return self[LEGAL_FIELDS[key]]

    def _rental_check_legal_setting(self, key):
        """R30: refuse an action that needs a setting that is not chosen."""
        self.ensure_one()
        if self._rental_legal_value(key):
            return
        raise UserError(
            self.env._(
                "«%(setting)s» has not been chosen yet in the rental settings of "
                "%(company)s. Only an accounting administrator can choose it.",
                setting=self._rental_legal_setting_labels()[key],
                company=self.name,
            )
        )

    def _rental_charge_treatment(self, kind):
        """R30, R32: the treatment a new charge of ``kind`` is created under,
        checking the settings it needs."""
        self.ensure_one()
        key = KIND_SETTING.get(kind)
        if not key:
            return False
        self._rental_check_legal_setting(key)
        treatment = self._rental_legal_value(key)
        if treatment == "compensation":
            self._rental_check_legal_setting("compensation_tax")
        return treatment

    def _rental_legal_snapshot(self):
        self.ensure_one()
        return {
            key: self._rental_legal_value(key)
            for key in ("deposit", "late", "damage", "loss", "compensation_tax")
        } | {"compensation_tax_id": self.rental_compensation_tax_id.id}

    def write(self, vals):
        legal_vals = set(vals) & set(ALL_LEGAL_FIELDS)
        if not legal_vals:
            return super().write(vals)
        if not self.env.su and not self.env.user.has_group(
            "account.group_account_manager"
        ):
            # A settings form saves every field: only a real change is refused.
            changed = any(
                self._fields[fname].convert_to_record(
                    self._fields[fname].convert_to_cache(vals[fname], company),
                    company,
                )
                != company[fname]
                for company in self
                for fname in legal_vals
            )
            if changed:
                raise AccessError(
                    self.env._(
                        "Only an accounting administrator can choose the legal "
                        "settings of rentals."
                    )
                )
        before = {company: company._rental_legal_snapshot() for company in self}
        res = super().write(vals)
        for company in self:
            company._rental_log_legal_choices(before[company])
        return res

    def _rental_log_legal_choices(self, before):
        """R33: one log entry for each setting that changed."""
        self.ensure_one()
        after = self._rental_legal_snapshot()
        sources = self._rental_legal_sources()
        Choice = self.env["rental.legal.choice"].sudo()
        for key in ("deposit", "late", "damage", "loss", "compensation_tax"):
            changed = before[key] != after[key]
            if key == "compensation_tax" and after[key] == "tax":
                changed = changed or (
                    before["compensation_tax_id"] != after["compensation_tax_id"]
                )
            if not changed:
                continue
            Choice.create(
                {
                    "company_id": self.id,
                    "setting": key,
                    "value": after[key] or False,
                    "tax_id": after["compensation_tax_id"]
                    if key == "compensation_tax" and after[key] == "tax"
                    else False,
                    "user_id": self.env.uid,
                    "sources_text": sources[key],
                }
            )

    @api.constrains("rental_compensation_tax_id", "rental_compensation_tax_none")
    def _check_rental_compensation_tax(self):
        for company in self:
            if company.rental_compensation_tax_id and (
                company.rental_compensation_tax_none
            ):
                raise ValidationError(
                    self.env._(
                        "Choose either a tax for compensation or no tax, not both."
                    )
                )
