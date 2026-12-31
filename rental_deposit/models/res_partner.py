# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

MANAGER_GROUP = "rental_return.group_rental_charge_manager"


class ResPartner(models.Model):
    _inherit = "res.partner"

    # R87: company-dependent (R4)
    rental_no_deposit = fields.Boolean(
        string="No deposit",
        company_dependent=True,
        help="Rental orders of this customer have no security deposit by "
        "default.",
    )
    rental_no_deposit_reason = fields.Char(
        string="Reason for no deposit", company_dependent=True
    )
    user_is_rental_manager = fields.Boolean(compute="_compute_user_is_rental_manager")

    @api.depends_context("uid")
    def _compute_user_is_rental_manager(self):
        is_manager = self.env.user.has_group(MANAGER_GROUP)
        for partner in self:
            partner.user_is_rental_manager = is_manager

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("rental_no_deposit") for vals in vals_list) and not (
            self.env.su or self.env.user.has_group(MANAGER_GROUP)
        ):
            raise AccessError(
                self.env._(
                    "Only a charges and deposits manager of rentals can exempt "
                    "a customer from deposits."
                )
            )
        return super().create(vals_list)

    @api.constrains("rental_no_deposit", "rental_no_deposit_reason")
    def _check_rental_no_deposit_reason(self):
        for partner in self:
            if partner.rental_no_deposit and not (
                partner.rental_no_deposit_reason or ""
            ).strip():
                raise ValidationError(
                    self.env._("Give the reason why this customer pays no deposit.")
                )

    def write(self, vals):
        """R87, R5: only a charges and deposits manager exempts a customer
        from deposits; the change is logged."""
        if not {"rental_no_deposit", "rental_no_deposit_reason"} & set(vals):
            return super().write(vals)
        changed = self.filtered(
            lambda p: (
                "rental_no_deposit" in vals
                and p.rental_no_deposit != bool(vals["rental_no_deposit"])
            )
            or (
                "rental_no_deposit_reason" in vals
                and (p.rental_no_deposit_reason or False)
                != (vals["rental_no_deposit_reason"] or False)
            )
        )
        if (
            changed
            and not self.env.su
            and not self.env.user.has_group(MANAGER_GROUP)
        ):
            raise AccessError(
                self.env._(
                    "Only a charges and deposits manager of rentals can exempt "
                    "a customer from deposits."
                )
            )
        if (
            changed
            and not self.env.su
            and set(vals) <= {"rental_no_deposit", "rental_no_deposit_reason"}
        ):
            # R5: the manager's right; a manager need not edit contacts.
            res = super(ResPartner, self.sudo()).write(vals)
        else:
            res = super().write(vals)
        for partner in changed:
            if partner.rental_no_deposit:
                body = self.env._(
                    "No security deposit for rentals of %(partner)s in "
                    "%(company)s, set by %(user)s. Reason: %(reason)s",
                    partner=partner.display_name,
                    company=self.env.company.name,
                    user=self.env.user.name,
                    reason=partner.rental_no_deposit_reason,
                )
            else:
                body = self.env._(
                    "Rentals of %(partner)s in %(company)s ask for a security "
                    "deposit again (%(user)s).",
                    partner=partner.display_name,
                    company=self.env.company.name,
                    user=self.env.user.name,
                )
            partner.sudo().message_post(body=body)
        return res
