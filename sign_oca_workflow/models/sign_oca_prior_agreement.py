# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

from . import legal


class SignOcaPriorAgreement(models.Model):
    """R108: a prior agreement with a contact to sign electronically."""

    _name = "sign.oca.prior.agreement"
    _description = "Prior agreement to sign electronically"
    _order = "date desc, id desc"

    partner_id = fields.Many2one(
        "res.partner",
        string="Contact",
        required=True,
        ondelete="cascade",
        index=True,
        domain=[("parent_id", "=", False)],
    )
    date = fields.Date(required=True, default=fields.Date.context_today)
    attachment_id = fields.Many2one(
        "ir.attachment", string="Document", ondelete="restrict"
    )
    note = fields.Text()
    recorded_by = fields.Many2one(
        "res.users", readonly=True, default=lambda self: self.env.user
    )
    recorded_on = fields.Datetime(readonly=True, default=fields.Datetime.now)

    @api.model_create_multi
    def create(self, vals_list):
        Partner = self.env["res.partner"]
        for vals in vals_list:
            # Kept on the commercial partner (R108).
            if vals.get("partner_id"):
                partner = Partner.browse(vals["partner_id"])
                vals["partner_id"] = partner.commercial_partner_id.id
        return super().create(vals_list)


class ResPartner(models.Model):
    _inherit = "res.partner"

    sign_agreement_ids = fields.One2many(
        "sign.oca.prior.agreement",
        "partner_id",
        string="Agreements to sign electronically",
    )
    sign_workflow_agreement_basis = fields.Selection(
        selection=legal.AGREEMENT_BASIS,
        compute="_compute_sign_workflow_agreement_basis",
    )

    @api.depends_context("company")
    def _compute_sign_workflow_agreement_basis(self):
        basis = self.env.company.sign_workflow_agreement_basis
        for partner in self:
            partner.sign_workflow_agreement_basis = basis
