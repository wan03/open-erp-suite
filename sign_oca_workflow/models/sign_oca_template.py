# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Templates: the signing order and the defaults of their requests
(specs/sign_oca_workflow.md R14, R20, R23)."""

from odoo import api, fields, models


class SignOcaTemplate(models.Model):
    _inherit = "sign.oca.template"

    step_ids = fields.One2many(
        "sign.oca.template.step", "template_id", string="Signing order"
    )
    validity_days = fields.Integer(
        string="Validity (days)",
        default=lambda self: self.env.company.sign_workflow_validity_days,
        help="Days from creation to the expiry date of requests made from this "
        "template; 0 means no expiry.",
    )
    reminder_interval_days = fields.Integer(
        string="Remind every (days)",
        default=lambda self: self.env.company.sign_workflow_reminder_interval,
    )
    reminder_limit = fields.Integer(
        string="Maximum number of reminders",
        default=lambda self: self.env.company.sign_workflow_reminder_limit,
    )

    _sign_workflow_positive = models.Constraint(
        "CHECK(validity_days >= 0 AND reminder_interval_days >= 0 "
        "AND reminder_limit >= 0)",
        "Days and reminders cannot be negative.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        templates = super().create(vals_list)
        templates._sign_workflow_sync_steps()
        return templates

    def write(self, vals):
        result = super().write(vals)
        if "item_ids" in vals:
            self._sign_workflow_sync_steps()
        return result

    def _sign_workflow_sync_steps(self):
        """R14: one line per role used in the items; new roles start at step 1."""
        for template in self:
            roles = template.item_ids.role_id
            template.step_ids.filtered(lambda s, r=roles: s.role_id not in r).unlink()
            missing = roles - template.step_ids.role_id
            if missing:
                self.env["sign.oca.template.step"].create(
                    [{"template_id": template.id, "role_id": r.id} for r in missing]
                )

    def _sign_workflow_step_of(self, role):
        """R14: the step of `role` in this template, 1 when it has none."""
        self.ensure_one()
        line = self.step_ids.filtered(lambda s: s.role_id == role)[:1]
        return line.step if line else 1


class SignOcaTemplateStep(models.Model):
    _name = "sign.oca.template.step"
    _description = "Step of a role in a signing template"
    _order = "template_id, step, id"

    template_id = fields.Many2one(
        "sign.oca.template", required=True, ondelete="cascade", index=True
    )
    role_id = fields.Many2one("sign.oca.role", required=True, ondelete="cascade")
    step = fields.Integer(required=True, default=1)

    _sign_workflow_unique_role = models.Constraint(
        "UNIQUE(template_id, role_id)", "Each role appears once in the signing order."
    )
    _sign_workflow_step_positive = models.Constraint(
        "CHECK(step >= 1)", "The step is a number from 1."
    )


class SignOcaTemplateItem(models.Model):
    _inherit = "sign.oca.template.item"

    @api.model_create_multi
    def create(self, vals_list):
        items = super().create(vals_list)
        items.template_id._sign_workflow_sync_steps()
        return items

    def write(self, vals):
        result = super().write(vals)
        if "role_id" in vals:
            self.template_id._sign_workflow_sync_steps()
        return result

    def unlink(self):
        templates = self.template_id
        result = super().unlink()
        templates.exists()._sign_workflow_sync_steps()
        return result
