# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    rental_return_cutoff = fields.Float(
        related="company_id.rental_return_cutoff", readonly=False
    )
    rental_tz = fields.Selection(related="company_id.rental_tz", readonly=False)
    rental_charge_product_late_id = fields.Many2one(
        related="company_id.rental_charge_product_late_id", readonly=False
    )
    rental_charge_product_damage_id = fields.Many2one(
        related="company_id.rental_charge_product_damage_id", readonly=False
    )
    rental_charge_product_loss_id = fields.Many2one(
        related="company_id.rental_charge_product_loss_id", readonly=False
    )
    rental_charge_product_other_id = fields.Many2one(
        related="company_id.rental_charge_product_other_id", readonly=False
    )
    rental_late_fee_auto_confirm = fields.Boolean(
        related="company_id.rental_late_fee_auto_confirm", readonly=False
    )
    rental_terms_text = fields.Text(
        related="company_id.rental_terms_text", readonly=False
    )
    # Section C: shown here, chosen in their own form (R30, R33)
    rental_tax_treatment_deposit = fields.Selection(
        related="company_id.rental_tax_treatment_deposit"
    )
    rental_tax_treatment_late = fields.Selection(
        related="company_id.rental_tax_treatment_late"
    )
    rental_tax_treatment_damage = fields.Selection(
        related="company_id.rental_tax_treatment_damage"
    )
    rental_tax_treatment_loss = fields.Selection(
        related="company_id.rental_tax_treatment_loss"
    )
    rental_compensation_tax_id = fields.Many2one(
        related="company_id.rental_compensation_tax_id"
    )
    rental_compensation_tax_none = fields.Boolean(
        related="company_id.rental_compensation_tax_none"
    )

    def action_rental_legal_settings(self):
        return self.env["rental.legal.settings.wizard"].action_open(self.company_id)

    def action_rental_reminder_steps(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "rental_return.rental_reminder_step_action"
        )
