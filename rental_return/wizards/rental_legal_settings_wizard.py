# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools.misc import format_datetime

SETTINGS = ("deposit", "late", "damage", "loss", "compensation_tax")


class RentalLegalSettingsWizard(models.TransientModel):
    """R30 to R33: an accounting administrator chooses the legal settings of
    rentals of a company."""

    _name = "rental.legal.settings.wizard"
    _description = "Legal settings of rentals"

    company_id = fields.Many2one("res.company", required=True, readonly=True)
    deposit = fields.Selection(
        lambda self: self._company_selection("rental_tax_treatment_deposit"),
        string="Security deposits when collected",
    )
    late = fields.Selection(
        lambda self: self._company_selection("rental_tax_treatment_late"),
        string="Late-return charges",
    )
    damage = fields.Selection(
        lambda self: self._company_selection("rental_tax_treatment_damage"),
        string="Damage charges",
    )
    loss = fields.Selection(
        lambda self: self._company_selection("rental_tax_treatment_loss"),
        string="Losses",
    )
    compensation_tax_mode = fields.Selection(
        [("tax", "A tax"), ("none", "None")],
        string="Tax for compensation",
    )
    compensation_tax_id = fields.Many2one(
        "account.tax",
        string="Compensation tax",
        domain="[('type_tax_use', '=', 'sale'), "
        "('company_id', 'parent_of', company_id)]",
    )
    deposit_help = fields.Text(compute="_compute_help")
    late_help = fields.Text(compute="_compute_help")
    damage_help = fields.Text(compute="_compute_help")
    loss_help = fields.Text(compute="_compute_help")
    compensation_tax_help = fields.Text(compute="_compute_help")
    deposit_chosen = fields.Char(compute="_compute_help")
    late_chosen = fields.Char(compute="_compute_help")
    damage_chosen = fields.Char(compute="_compute_help")
    loss_chosen = fields.Char(compute="_compute_help")
    compensation_tax_chosen = fields.Char(compute="_compute_help")
    choice_ids = fields.One2many(
        related="company_id.rental_legal_choice_ids", string="Decision history"
    )

    @api.model
    def _company_selection(self, fname):
        return self.env["res.company"]._fields[fname]._description_selection(self.env)

    @api.depends("company_id")
    def _compute_help(self):
        sources = self.env["res.company"]._rental_legal_sources()
        for wizard in self:
            choices = wizard.company_id.sudo().rental_legal_choice_ids
            for key in SETTINGS:
                wizard[f"{key}_help"] = sources[key]
                last = choices.filtered(lambda c, k=key: c.setting == k)[:1]
                wizard[f"{key}_chosen"] = (
                    self.env._(
                        "Chosen by %(user)s on %(date)s",
                        user=last.user_id.name,
                        date=format_datetime(self.env, last.chosen_at),
                    )
                    if last
                    else self.env._("Not chosen yet")
                )

    @api.model
    def _company_values(self, company):
        return {
            "company_id": company.id,
            "deposit": company.rental_tax_treatment_deposit,
            "late": company.rental_tax_treatment_late,
            "damage": company.rental_tax_treatment_damage,
            "loss": company.rental_tax_treatment_loss,
            "compensation_tax_mode": company._rental_legal_value("compensation_tax"),
            "compensation_tax_id": company.rental_compensation_tax_id.id,
        }

    @api.model
    def default_get(self, fields_list):
        self._check_rights()
        res = super().default_get(fields_list)
        company = self.env["res.company"].browse(res.get("company_id")) or (
            self.env.company
        )
        values = self._company_values(company)
        res.update({key: value for key, value in values.items() if key in fields_list})
        return res

    @api.model
    def action_open(self, company):
        self._check_rights()
        wizard = self.create(self._company_values(company))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Legal settings of rentals"),
            "res_model": self._name,
            "res_id": wizard.id,
            "view_mode": "form",
            "target": "new",
        }

    @api.model
    def _check_rights(self):
        if not self.env.su and not self.env.user.has_group(
            "account.group_account_manager"
        ):
            raise AccessError(
                self.env._(
                    "Only an accounting administrator can choose the legal "
                    "settings of rentals."
                )
            )

    def action_save(self):
        self.ensure_one()
        self._check_rights()
        vals = {
            "rental_tax_treatment_deposit": self.deposit or False,
            "rental_tax_treatment_late": self.late or False,
            "rental_tax_treatment_damage": self.damage or False,
            "rental_tax_treatment_loss": self.loss or False,
            "rental_compensation_tax_none": self.compensation_tax_mode == "none",
            "rental_compensation_tax_id": self.compensation_tax_id.id
            if self.compensation_tax_mode == "tax"
            else False,
        }
        # The log (R33) records the user who chose, not the superuser.
        self.company_id.with_user(self.env.user).sudo().write(vals)
        return {"type": "ir.actions.act_window_close"}
